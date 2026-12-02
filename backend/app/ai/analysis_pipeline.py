"""
Combined Analysis Pipeline for CodeSentinel AI.

Orchestrates the combined static + AI analysis flow:
1. Build structured code diffs from PR file contents
2. Generate prompts via PromptEngineer
3. Call the LLM (with retry)
4. Parse, validate, normalize the response
5. Deduplicate AI findings against static analysis findings
6. Emit findings in the unified Finding dict format
"""

import hashlib
import logging
from typing import Dict, List, Optional, Any
from uuid import uuid4

from app.ai.llm_client import LLMClientFactory, LLMRequest, LLMResponse
from app.ai.prompts import (
    PromptEngineer,
    CodeDiff,
    ReviewContext,
    CodeLanguage,
)
from app.ai.response_parser import ResponseParser


logger = logging.getLogger(__name__)

# Extension to language mapping
LANGUAGE_BY_EXTENSION = {
    ".py": CodeLanguage.PYTHON,
    ".js": CodeLanguage.JAVASCRIPT,
    ".jsx": CodeLanguage.JAVASCRIPT,
    ".mjs": CodeLanguage.JAVASCRIPT,
    ".cjs": CodeLanguage.JAVASCRIPT,
    ".ts": CodeLanguage.TYPESCRIPT,
    ".tsx": CodeLanguage.TYPESCRIPT,
    ".java": CodeLanguage.JAVA,
    ".go": CodeLanguage.GO,
    ".rs": CodeLanguage.RUST,
    ".rb": CodeLanguage.RUBY,
    ".php": CodeLanguage.PHP,
    ".cs": CodeLanguage.CSHARP,
    ".swift": CodeLanguage.SWIFT,
    ".kt": CodeLanguage.KOTLIN,
    ".scala": CodeLanguage.SCALA,
    ".html": CodeLanguage.HTML,
    ".htm": CodeLanguage.HTML,
    ".css": CodeLanguage.CSS,
    ".scss": CodeLanguage.CSS,
    ".sql": CodeLanguage.SQL,
    ".sh": CodeLanguage.SHELL,
    ".bash": CodeLanguage.SHELL,
    ".yml": CodeLanguage.YAML,
    ".yaml": CodeLanguage.YAML,
    ".json": CodeLanguage.JSON,
}

# AI severity -> Finding severity scale
SEVERITY_MAP = {
    "critical": "critical",
    "high": "high",
    "medium": "medium",
    "low": "low",
    "info": "informational",
}

# Limits to keep LLM costs predictable
MAX_FILES_PER_AI_REVIEW = 15
MAX_CONTENT_CHARS = 12000
SKIP_EXTENSIONS = {".lock", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf"}


def detect_language(filename: str) -> Optional[CodeLanguage]:
    """Detect language from a filename."""
    lower = filename.lower()
    
    if lower.endswith("dockerfile"):
        return CodeLanguage.DOCKERFILE
    
    # Find the extension (longest match wins, e.g. .tsx before .x)
    for ext in sorted(LANGUAGE_BY_EXTENSION, key=len, reverse=True):
        if lower.endswith(ext):
            return LANGUAGE_BY_EXTENSION[ext]
    
    return None


class AIAnalysisPipeline:
    """Pipeline combining static analysis results with AI review."""
    
    def __init__(self, llm_provider: Optional[str] = None):
        from app.ai.llm_client import LocalLLMClient, LLMError
        from app.config import settings
        
        provider = llm_provider or settings.LLM_PROVIDER
        
        try:
            self.llm_client = LLMClientFactory.create_client(provider)
        except Exception as e:
            # No API key configured (or provider unavailable) - fall back to
            # the local mock client so development environments still work.
            logger.warning(
                f"Could not initialize LLM provider {provider!r} ({e}); "
                "falling back to local mock client"
            )
            self.llm_client = LocalLLMClient()
        self.prompt_engineer = PromptEngineer()
        self.response_parser = ResponseParser()
    
    async def analyze(
        self,
        repository_name: str,
        pull_request: Any,  # PullRequest model instance
        file_contents: List[Dict[str, Any]],
        static_findings: List[Dict[str, Any]],
        review_type: str = "comprehensive",
    ) -> Dict[str, Any]:
        """
        Run AI analysis on the PR files, aware of existing static findings.
        
        Returns:
            {
                "findings": [...],   # unified Finding dict format, source=ai_analysis
                "summary": {...},    # overall AI summary
                "metrics": {...},    # metrics over the AI findings
                "meta": {...},       # token usage / model info
            }
        """
        # Build review context
        context = ReviewContext(
            repository_name=repository_name,
            pull_request_title=pull_request.title,
            pull_request_description=pull_request.description,
            author=pull_request.author,
            base_branch=pull_request.base_branch,
            head_branch=pull_request.head_branch,
            diff_summary=self._summarize_files(file_contents),
            existing_issues=self._compact_static_findings(static_findings),
        )
        
        # Build diffs for reviewable files
        diffs = self._build_code_diffs(file_contents)
        
        if not diffs:
            return {
                "findings": [],
                "summary": {"overall_assessment": "No reviewable code files found for AI analysis."},
                "metrics": self.response_parser.calculate_review_metrics([], {}),
                "meta": {"files_reviewed": 0},
            }
        
        # Review each file
        file_reviews = []
        for diff in diffs:
            review = await self._review_diff(diff, context, review_type)
            file_reviews.append(review)
        
        # Merge per-file reviews
        merged = self.response_parser.merge_reviews(file_reviews)
        
        # Deduplicate AI findings against static findings
        ai_issues = self._dedupe_against_static(merged.get("issues", []), static_findings)
        
        # Convert to unified Finding dict format
        findings = [self._to_finding_dict(issue) for issue in ai_issues]
        
        # Compute metrics over the final AI findings
        metrics = self.response_parser.calculate_review_metrics(
            ai_issues, merged.get("summary", {})
        )
        
        # Aggregate token usage across file reviews
        total_input = sum(r.get("meta", {}).get("input_tokens", 0) for r in file_reviews)
        total_output = sum(r.get("meta", {}).get("output_tokens", 0) for r in file_reviews)
        total_cost = sum(r.get("meta", {}).get("cost_estimate", 0) for r in file_reviews)
        model = next(
            (r.get("meta", {}).get("llm_model") for r in file_reviews if r.get("meta", {}).get("llm_model")),
            self.llm_client.default_model if hasattr(self.llm_client, "default_model") else "unknown",
        )
        
        return {
            "findings": findings,
            "summary": merged.get("summary", {}),
            "metrics": metrics,
            "meta": {
                "files_reviewed": len(diffs),
                "model": model,
                "input_tokens": total_input,
                "output_tokens": total_output,
                "total_tokens": total_input + total_output,
                "cost_estimate": round(total_cost, 6),
            },
        }
    
    def _build_code_diffs(self, file_contents: List[Dict[str, Any]]) -> List[CodeDiff]:
        """Build CodeDiff objects from fetched file contents."""
        diffs = []
        
        for file_data in file_contents[:MAX_FILES_PER_AI_REVIEW]:
            filename = file_data.get("filename", "")
            content = file_data.get("content", "") or ""
            
            # Skip binaries, vendored assets, and unsupported languages
            if not filename or any(filename.lower().endswith(ext) for ext in SKIP_EXTENSIONS):
                continue
            
            language = detect_language(filename)
            if language is None:
                logger.debug(f"Skipping AI review for unsupported file: {filename}")
                continue
            
            # Truncate very large files to control prompt size
            truncated = False
            if len(content) > MAX_CONTENT_CHARS:
                content = content[:MAX_CONTENT_CHARS]
                truncated = True
            
            diffs.append(CodeDiff(
                file_path=filename,
                old_content=None,
                new_content=content,
                language=language,
                changes=[{
                    "type": "modified",
                    "truncated": truncated,
                    "patch": (file_data.get("patch") or "")[:4000],
                    "additions": file_data.get("additions", 0),
                    "deletions": file_data.get("deletions", 0),
                }],
            ))
        
        return diffs
    
    def _summarize_files(self, file_contents: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Summarize the changed files for the prompt context."""
        return {
            "files_changed": len(file_contents),
            "total_additions": sum(f.get("additions", 0) for f in file_contents),
            "total_deletions": sum(f.get("deletions", 0) for f in file_contents),
        }
    
    def _compact_static_findings(
        self,
        static_findings: List[Dict[str, Any]],
        limit: int = 40,
    ) -> List[Dict[str, Any]]:
        """Compact static findings for inclusion in the AI prompt."""
        compact = []
        for f in static_findings[:limit]:
            compact.append({
                "file_path": f.get("file_path", ""),
                "line_number": f.get("line_number", 0),
                "severity": f.get("severity", "medium"),
                "category": f.get("category", ""),
                "title": f.get("title", ""),
            })
        return compact
    
    async def _review_diff(
        self,
        diff: CodeDiff,
        context: ReviewContext,
        review_type: str,
    ) -> Dict[str, Any]:
        """Run a single-file AI review, returning a normalized review dict."""
        # Select the prompt for the review type
        if review_type == "security":
            prompt = self.prompt_engineer.get_security_review_prompt(diff, context)
        elif review_type == "architecture":
            prompt = self.prompt_engineer.get_architecture_review_prompt(diff, context)
        else:
            prompt = self.prompt_engineer.get_code_review_prompt(diff, context)
        
        request = LLMRequest(
            prompt=prompt,
            system_prompt=self.prompt_engineer.get_system_prompt(),
            temperature=0.1,
            max_tokens=4000,
        )
        
        try:
            llm_response: LLMResponse = await self.llm_client.generate_with_retry(request)
        except Exception as e:
            logger.error(f"LLM call failed for {diff.file_path}: {e}")
            return {
                "issues": [],
                "summary": {"overall_assessment": f"AI review unavailable: {str(e)}"},
                "positive_feedback": [],
                "meta": {"error": str(e), "file_path": diff.file_path, "success": False},
            }
        
        # Parse the response (has fallback for non-JSON output)
        try:
            parsed = self.response_parser.extract_json_from_response(llm_response.content)
        except Exception as e:
            logger.error(f"Failed to parse LLM response for {diff.file_path}: {e}")
            return {
                "issues": [],
                "summary": {"overall_assessment": "AI response could not be parsed."},
                "positive_feedback": [],
                "meta": {"file_path": diff.file_path, "success": False},
            }
        
        # Tag issues with the file under review when the LLM omits it
        for issue in parsed.get("issues", []):
            if not issue.get("file_path"):
                issue["file_path"] = diff.file_path
        
        # Normalize with LLM usage metadata
        normalized = self.response_parser.normalize_response(parsed, llm_response)
        normalized["meta"].update({
            "review_type": review_type,
            "file_path": diff.file_path,
            "language": diff.language.value,
            "prompt_version": "1.0",
            "llm_model": llm_response.model,
        })
        
        return normalized
    
    def _dedupe_against_static(
        self,
        ai_issues: List[Dict[str, Any]],
        static_findings: List[Dict[str, Any]],
        line_tolerance: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Drop AI issues that duplicate an existing static finding.
        A duplicate is the same category on the same file within a few lines.
        """
        if not static_findings:
            return ai_issues
        
        static_index = [
            (
                f.get("file_path", ""),
                int(f.get("line_number", 0) or 0),
                f.get("category", ""),
            )
            for f in static_findings
        ]
        
        kept = []
        for issue in ai_issues:
            file_path = issue.get("file_path", "")
            line = int(issue.get("line_start", 0) or 0)
            category = issue.get("category", "")
            
            duplicate = any(
                s_file == file_path
                and s_cat == category
                and abs(s_line - line) <= line_tolerance
                for s_file, s_line, s_cat in static_index
            )
            
            if not duplicate:
                kept.append(issue)
            else:
                logger.debug(
                    f"Dropped duplicate AI issue {issue.get('title', '')!r} "
                    f"(matches static finding at {file_path}:{line})"
                )
        
        return kept
    
    def _to_finding_dict(self, issue: Dict[str, Any]) -> Dict[str, Any]:
        """Convert an AI issue into the unified Finding dict format."""
        file_path = issue.get("file_path", "") or "unknown"
        line_number = max(1, int(issue.get("line_start", 0) or 1))
        line_end = int(issue.get("line_end", 0) or line_number)
        
        # Stable-ish fingerprint from issue content
        fingerprint_source = (
            f"{file_path}:{line_number}:{issue.get('title', '')}:{issue.get('category', '')}"
        )
        fingerprint = "ai_" + hashlib.sha256(fingerprint_source.encode()).hexdigest()[:20]
        
        return {
            "file_path": file_path,
            "line_number": line_number,
            "end_line": line_end if line_end >= line_number else line_number,
            "severity": SEVERITY_MAP.get(issue.get("severity", "medium"), "medium"),
            "category": issue.get("category", "code_smell"),
            "title": issue.get("title", "Untitled issue")[:500],
            "description": issue.get("description", ""),
            "suggested_fix": issue.get("suggestion", "") or None,
            "code_snippet": issue.get("code_snippet", "") or None,
            "source": "ai_analysis",
            "confidence": float(issue.get("confidence", 0.8)),
            "fingerprint": fingerprint,
            "references": issue.get("references", []),
        }