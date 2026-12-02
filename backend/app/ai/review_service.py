"""
AI Review Service for CodeSentinel AI.

This service integrates AI-powered code review with the existing static analysis pipeline.
It orchestrates LLM calls, prompt engineering, response parsing, and result aggregation.
"""

import asyncio
import json
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    CodeSentinelException,
    ValidationError,
    NotFoundError,
    LLMError,
)
from app.ai.llm_client import LLMClientFactory, BaseLLMClient, LLMRequest, LLMResponse
from app.ai.prompts import (
    PromptEngineer,
    CodeDiff,
    ReviewContext,
    CodeLanguage,
    SecuritySeverity,
    CodeIssueCategory,
)
from app.ai.response_parser import ResponseParser
from app.models.code_review import CodeReview
from app.models.finding import Finding
from app.models.repository import Repository
from app.models.pull_request import PullRequest
from app.models.review_job import ReviewJob


logger = logging.getLogger(__name__)


class AIReviewService:
    """Service for AI-powered code review."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.llm_client: Optional[BaseLLMClient] = None
        self.prompt_engineer = PromptEngineer()
        self.response_parser = ResponseParser()
    
    async def initialize_llm_client(self, provider: Optional[str] = None) -> None:
        """Initialize LLM client with fallback to configuration."""
        try:
            self.llm_client = LLMClientFactory.create_client(provider)
            logger.info(f"Initialized LLM client: {provider or 'default'}")
        except Exception as e:
            logger.error(f"Failed to initialize LLM client: {e}")
            raise CodeSentinelException(f"Failed to initialize LLM client: {str(e)}")
    
    async def review_pull_request(
        self,
        pull_request_id: str,
        review_type: str = "comprehensive",
        language: Optional[str] = None,
        llm_provider: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Perform AI review on a pull request.
        
        Args:
            pull_request_id: ID of the pull request to review
            review_type: Type of review (comprehensive, security, architecture, performance)
            language: Programming language (for language-specific guidelines)
            llm_provider: LLM provider to use (openai, anthropic, local, etc.)
            
        Returns:
            Dictionary with review results
        """
        try:
            # Initialize LLM client if not already initialized
            if not self.llm_client:
                await self.initialize_llm_client(llm_provider)
            
            # Get pull request and repository data
            pull_request, repository = await self._get_pull_request_context(pull_request_id)
            
            # Get code changes (simplified - in real implementation, fetch from GitHub)
            code_diffs = await self._get_code_diffs(pull_request, repository)
            
            # Get existing static analysis issues
            existing_issues = await self._get_existing_static_issues(pull_request_id)
            
            # Perform AI review for each file
            ai_reviews = []
            for diff in code_diffs:
                review_result = await self._review_code_diff(
                    diff=diff,
                    pull_request=pull_request,
                    repository=repository,
                    existing_issues=existing_issues,
                    review_type=review_type,
                    language=language,
                )
                ai_reviews.append(review_result)
            
            # Merge all file reviews
            merged_review = self.response_parser.merge_reviews(ai_reviews)
            
            # Calculate overall metrics
            metrics = self.response_parser.calculate_review_metrics(
                merged_review["issues"],
                merged_review["summary"],
            )
            merged_review["metrics"] = metrics
            
            # Save AI review to database (creates ReviewJob + CodeReview + Findings)
            code_review = await self._save_ai_review(
                pull_request_id=pull_request_id,
                review_type=review_type,
                llm_provider=llm_provider or "default",
                review_data=merged_review,
            )
            
            # Save AI findings to database
            await self._save_ai_findings(
                code_review_id=code_review.id,
                issues=merged_review["issues"],
            )
            
            logger.info(f"AI review completed for PR {pull_request_id}: {len(merged_review['issues'])} issues found")
            
            return {
                "code_review_id": str(code_review.id),
                "pull_request_id": pull_request_id,
                "review_type": review_type,
                "metrics": metrics,
                "issues_count": len(merged_review["issues"]),
                "positive_feedback_count": len(merged_review["positive_feedback"]),
                "summary": merged_review["summary"],
                "issues": merged_review["issues"][:10],  # Return first 10 issues for preview
            }
            
        except Exception as e:
            logger.error(f"AI review failed for PR {pull_request_id}: {e}")
            raise CodeSentinelException(f"AI review failed: {str(e)}")
    
    async def _get_pull_request_context(
        self,
        pull_request_id: str,
    ) -> Tuple[PullRequest, Repository]:
        """Get pull request and repository context."""
        from sqlalchemy import select
        
        # Get pull request
        stmt = select(PullRequest).where(PullRequest.id == pull_request_id)
        result = await self.db.execute(stmt)
        pull_request = result.scalar_one_or_none()
        
        if not pull_request:
            raise NotFoundError(f"Pull request {pull_request_id} not found")
        
        # Get repository
        stmt = select(Repository).where(Repository.id == pull_request.repository_id)
        result = await self.db.execute(stmt)
        repository = result.scalar_one_or_none()
        
        if not repository:
            raise NotFoundError(f"Repository for pull request {pull_request_id} not found")
        
        return pull_request, repository
    
    async def _get_code_diffs(
        self,
        pull_request: PullRequest,
        repository: Repository,
    ) -> List[CodeDiff]:
        """
        Get code diffs for review.
        
        Note: This is a simplified version. In production, this would:
        1. Fetch actual diff from GitHub API
        2. Parse diffs into structured format
        3. Handle binary files, large diffs, etc.
        """
        # For now, return mock data
        # In real implementation, integrate with GitHubService to get actual diffs
        
        # Mock example - replace with actual GitHub API integration
        return [
            CodeDiff(
                file_path="app/api/auth.py",
                old_content="def login(username, password):\n    return {'token': 'abc'}",
                new_content="""def login(username: str, password: str) -> Dict[str, Any]:
    \"\"\"Authenticate user and return JWT token.\"\"\"
    user = await UserService.authenticate(username, password)
    if not user:
        raise AuthenticationError("Invalid credentials")
    
    token = create_jwt_token(user.id)
    return {'token': token, 'user_id': str(user.id)}""",
                language=CodeLanguage.PYTHON,
                changes=[
                    {"type": "modified", "line_start": 1, "line_end": 1},
                    {"type": "added", "line_start": 2, "line_end": 8},
                ],
            )
        ]
    
    async def _get_existing_static_issues(
        self,
        pull_request_id: str,
    ) -> List[Dict[str, Any]]:
        """Get existing static analysis issues for this pull request."""
        from sqlalchemy import select
        
        # Get static analysis findings from CodeReview
        stmt = select(Finding).join(CodeReview).where(
            CodeReview.pull_request_id == pull_request_id,
            Finding.source == "static_analysis",
        )
        
        result = await self.db.execute(stmt)
        findings = result.scalars().all()
        
        # Convert to dictionary format (severity normalized to AI scale)
        severity_map = {"informational": "info"}
        return [
            {
                "title": f.title,
                "description": f.description,
                "severity": severity_map.get(f.severity, f.severity),
                "file_path": f.file_path,
                "line_start": f.line_number,
                "line_end": f.line_end or f.line_number,
                "category": f.category,
                "rule_id": f.fingerprint,
            }
            for f in findings
        ]
    
    async def _review_code_diff(
        self,
        diff: CodeDiff,
        pull_request: PullRequest,
        repository: Repository,
        existing_issues: List[Dict[str, Any]],
        review_type: str = "comprehensive",
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Review a single code diff using AI."""
        
        # Create review context
        context = ReviewContext(
            repository_name=repository.name,
            pull_request_title=pull_request.title,
            pull_request_description=pull_request.description,
            author=pull_request.author,
            base_branch=pull_request.base_branch,
            head_branch=pull_request.head_branch,
            diff_summary={"files_changed": 1, "lines_added": 7, "lines_removed": 1},
            existing_issues=existing_issues,
        )
        
        # Select appropriate prompt based on review type
        if review_type == "security":
            prompt = self.prompt_engineer.get_security_review_prompt(diff, context)
        elif review_type == "architecture":
            prompt = self.prompt_engineer.get_architecture_review_prompt(diff, context)
        elif review_type == "comprehensive":
            prompt = self.prompt_engineer.get_code_review_prompt(
                diff, context, language_specific_guidelines=language
            )
        else:
            prompt = self.prompt_engineer.get_code_review_prompt(diff, context)
        
        # Create LLM request
        llm_request = LLMRequest(
            prompt=prompt,
            system_prompt=self.prompt_engineer.get_system_prompt(),
            temperature=0.1,  # Low temperature for consistent, deterministic reviews
            max_tokens=4000,
            top_p=0.95,
            frequency_penalty=0.0,
            presence_penalty=0.0,
        )
        
        try:
            # Call LLM with retry logic
            llm_response = await self.llm_client.generate_with_retry(llm_request)
            
            # Parse and validate response
            parsed_response = self.response_parser.extract_json_from_response(
                llm_response.content
            )
            
            # Validate structure
            validation_errors = self.response_parser.validate_response_structure(
                parsed_response
            )
            
            if validation_errors:
                logger.warning(f"Response validation errors: {validation_errors}")
                # Continue with normalized response despite warnings
            
            # Normalize response
            normalized_response = self.response_parser.normalize_response(
                parsed_response,
                llm_response,
            )
            
            # Add metadata
            normalized_response["meta"].update({
                "review_type": review_type,
                "file_path": diff.file_path,
                "language": diff.language.value,
                "prompt_version": "1.0",
                "llm_model": llm_response.model,
            })
            
            return normalized_response
            
        except Exception as e:
            logger.error(f"LLM review failed for {diff.file_path}: {e}")
            
            # Return error response
            return {
                "issues": [],
                "summary": {
                    "overall_assessment": f"AI review failed: {str(e)}",
                    "security_risks": "",
                    "performance_impact": "",
                    "maintainability": "",
                    "suggested_actions": ["Retry AI review", "Check LLM configuration"],
                    "estimated_time_to_fix": 0,
                },
                "positive_feedback": [],
                "meta": {
                    "error": str(e),
                    "file_path": diff.file_path,
                    "review_type": review_type,
                    "success": False,
                }
            }
    
    async def _save_ai_review(
        self,
        pull_request_id: str,
        review_type: str,
        llm_provider: str,
        review_data: Dict[str, Any],
    ) -> CodeReview:
        """Save AI review to database as a ReviewJob + CodeReview pair."""
        
        summary = review_data.get("summary", {})
        meta = review_data.get("meta", {})
        metrics = review_data.get("metrics", {})
        
        # Determine overall status from risk level
        risk_level = metrics.get("risk_level", "low")
        if risk_level in ("critical", "high"):
            overall_status = "needs_changes"
        elif risk_level == "medium":
            overall_status = "needs_changes"
        else:
            overall_status = "approved"
        
        now = datetime.utcnow()
        
        # Create a completed ReviewJob for this AI review
        review_job = ReviewJob(
            pull_request_id=pull_request_id,
            status="completed",
            attempts=1,
            started_at=now,
            completed_at=now,
        )
        self.db.add(review_job)
        await self.db.flush()
        
        # Create the CodeReview record
        code_review = CodeReview(
            pull_request_id=pull_request_id,
            review_job_id=review_job.id,
            model_provider=llm_provider,
            model_name=meta.get("llm_model", "unknown"),
            review_type=review_type,
            summary=summary.get("overall_assessment", ""),
            overall_status=overall_status,
            token_usage=meta.get("total_tokens", 0),
            estimated_cost=meta.get("cost_estimate", 0.0),
            review_payload=json.dumps(review_data),
        )
        
        self.db.add(code_review)
        await self.db.commit()
        await self.db.refresh(code_review)
        
        return code_review
    
    async def _save_ai_findings(
        self,
        code_review_id: str,
        issues: List[Dict[str, Any]],
    ) -> None:
        """Save AI review issues to database as Findings."""
        
        for issue in issues:
            file_path = issue.get("file_path", "") or "unknown"
            line_number = max(1, int(issue.get("line_start", 0) or 1))
            
            # Build a stable fingerprint for the finding
            fingerprint = "ai_" + uuid4().hex[:16]
            
            finding = Finding(
                review_id=code_review_id,
                file_path=file_path,
                line_number=line_number,
                line_end=int(issue.get("line_end", 0) or line_number) or None,
                severity=self._map_severity(issue.get("severity", "medium")),
                category=issue.get("category", "code_smell"),
                title=issue.get("title", "Untitled issue")[:500],
                description=issue.get("description", ""),
                suggested_fix=issue.get("suggestion", "") or None,
                code_snippet=issue.get("code_snippet", "") or None,
                source="ai_analysis",
                confidence=float(issue.get("confidence", 0.8)),
                fingerprint=fingerprint,
                references_json=json.dumps(issue.get("references", [])),
            )
            
            self.db.add(finding)
        
        await self.db.commit()
    
    @staticmethod
    def _map_severity(severity: str) -> str:
        """Map AI severity scale to Finding severity scale."""
        mapping = {
            "critical": "critical",
            "high": "high",
            "medium": "medium",
            "low": "low",
            "info": "informational",
        }
        return mapping.get(severity, "medium")
    
    async def get_ai_review(self, code_review_id: str) -> Optional[Dict[str, Any]]:
        """Get AI review by ID (CodeReview with AI findings)."""
        from sqlalchemy import select
        
        stmt = select(CodeReview).where(CodeReview.id == code_review_id)
        result = await self.db.execute(stmt)
        code_review = result.scalar_one_or_none()
        
        if not code_review:
            return None
        
        # Get associated AI findings
        stmt = select(Finding).where(
            Finding.review_id == code_review.id,
            Finding.source == "ai_analysis",
        )
        result = await self.db.execute(stmt)
        findings = result.scalars().all()
        
        # Load full review payload if available
        try:
            review_data = json.loads(code_review.review_payload) if code_review.review_payload else {}
        except json.JSONDecodeError:
            review_data = {}
        
        review_data.setdefault("issues", [])
        review_data.setdefault("summary", {"overall_assessment": code_review.summary})
        review_data.setdefault("positive_feedback", [])
        review_data.setdefault("meta", {})
        
        # Convert findings to dictionary format
        severity_map = {"informational": "info"}
        issue_dicts = [
            {
                "id": str(f.id),
                "category": f.category,
                "severity": severity_map.get(f.severity, f.severity),
                "title": f.title,
                "description": f.description,
                "file_path": f.file_path,
                "line_start": f.line_number,
                "line_end": f.line_end or f.line_number,
                "code_snippet": f.code_snippet or "",
                "suggestion": f.suggested_fix or "",
                "confidence": float(f.confidence),
                "rule_id": f.fingerprint,
                "references": json.loads(f.references_json) if f.references_json else [],
            }
            for f in findings
        ]
        
        # Update review data with database findings
        review_data["issues"] = issue_dicts
        
        # Recalculate metrics from stored findings
        review_data["metrics"] = self.response_parser.calculate_review_metrics(
            issue_dicts,
            review_data.get("summary", {}),
        )
        
        return {
            "code_review": code_review,
            "review_data": review_data,
        }
    
    async def compare_reviews(
        self,
        pull_request_id: str,
        review_types: List[str] = None,
    ) -> Dict[str, Any]:
        """Compare multiple AI reviews for a pull request."""
        from sqlalchemy import select
        
        if review_types is None:
            review_types = ["comprehensive", "security", "architecture"]
        
        stmt = (
            select(CodeReview)
            .where(
                CodeReview.pull_request_id == pull_request_id,
                CodeReview.review_type.in_(review_types),
            )
            .order_by(CodeReview.created_at.desc())
        )
        
        result = await self.db.execute(stmt)
        reviews = result.scalars().all()
        
        comparison: Dict[str, Any] = {
            "pull_request_id": pull_request_id,
            "reviews": [],
            "comparison_metrics": {},
        }
        
        for cr in reviews:
            review_data = await self.get_ai_review(str(cr.id))
            if review_data:
                metrics = review_data["review_data"].get("metrics", {})
                comparison["reviews"].append({
                    "code_review_id": str(cr.id),
                    "review_type": cr.review_type,
                    "llm_provider": cr.model_provider,
                    "llm_model": cr.model_name,
                    "quality_score": metrics.get("quality_score", 0),
                    "total_issues": metrics.get("total_issues", 0),
                    "token_usage": cr.token_usage,
                    "cost_estimate": float(cr.estimated_cost),
                    "created_at": cr.created_at.isoformat(),
                })
        
        # Calculate comparison metrics
        if comparison["reviews"]:
            total_issues = [r["total_issues"] for r in comparison["reviews"]]
            quality_scores = [r["quality_score"] for r in comparison["reviews"]]
            
            comparison["comparison_metrics"] = {
                "average_issues": sum(total_issues) / len(total_issues),
                "average_quality_score": sum(quality_scores) / len(quality_scores),
                "most_issues": max(total_issues),
                "least_issues": min(total_issues),
                "highest_quality": max(quality_scores),
                "lowest_quality": min(quality_scores),
            }
        
        return comparison
    
    async def generate_review_report(
        self,
        code_review_id: str,
        format: str = "markdown",
    ) -> str:
        """Generate a human-readable report from AI review."""
        
        review_data = await self.get_ai_review(code_review_id)
        if not review_data:
            raise NotFoundError(f"AI review {code_review_id} not found")
        
        code_review = review_data["code_review"]
        issues = review_data["review_data"].get("issues", [])
        summary = review_data["review_data"].get("summary", {})
        metrics = review_data["review_data"].get("metrics", {})
        
        if format == "markdown":
            return self._generate_markdown_report(
                code_review=code_review,
                issues=issues,
                summary=summary,
                metrics=metrics,
            )
        elif format == "json":
            return json.dumps(review_data["review_data"], indent=2)
        else:
            raise ValidationError(f"Unsupported report format: {format}")
    
    def _generate_markdown_report(
        self,
        code_review: CodeReview,
        issues: List[Dict[str, Any]],
        summary: Dict[str, Any],
        metrics: Dict[str, Any],
    ) -> str:
        """Generate markdown report."""
        
        # Header
        report = f"""# Code Review Report

**Review ID:** {code_review.id}  
**Pull Request:** {code_review.pull_request_id}  
**Review Type:** {code_review.review_type}  
**LLM Provider:** {code_review.model_provider} ({code_review.model_name})  
**Overall Status:** {code_review.overall_status.upper()}  
**Date:** {code_review.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')}  

---

## Executive Summary

**Overall Assessment:** {summary.get('overall_assessment', 'No assessment provided')}

**Quality Score:** {metrics.get('quality_score', 0)}/100  
**Risk Level:** {metrics.get('risk_level', 'low').upper()}  
**Total Issues:** {metrics.get('total_issues', 0)}

**Severity Distribution:**
- Critical: {metrics.get('severity_distribution', {}).get('critical', 0)}
- High: {metrics.get('severity_distribution', {}).get('high', 0)}
- Medium: {metrics.get('severity_distribution', {}).get('medium', 0)}
- Low: {metrics.get('severity_distribution', {}).get('low', 0)}
- Info: {metrics.get('severity_distribution', {}).get('info', 0)}

**Security Assessment:** {"⚠️ **SECURITY ISSUES FOUND**" if metrics.get('has_security_issues') else "✅ No security issues found"}  
**Performance Impact:** {"⚠️ Performance issues found" if metrics.get('has_performance_issues') else "✅ No performance issues"}  
**Maintainability:** {"⚠️ Maintainability issues found" if metrics.get('has_maintainability_issues') else "✅ Good maintainability"}

**Estimated Fix Time:** {summary.get('estimated_time_to_fix', 0)} minutes

---

## Detailed Issues

"""
        
        # Group issues by severity
        issues_by_severity = {}
        for issue in issues:
            severity = issue.get("severity", "info")
            if severity not in issues_by_severity:
                issues_by_severity[severity] = []
            issues_by_severity[severity].append(issue)
        
        # Sort severities: critical, high, medium, low, info
        severity_order = ["critical", "high", "medium", "low", "info"]
        
        for severity in severity_order:
            if severity in issues_by_severity and issues_by_severity[severity]:
                report += f"\n### {severity.upper()} Severity Issues ({len(issues_by_severity[severity])})\n\n"
                
                for i, issue in enumerate(issues_by_severity[severity], 1):
                    report += f"#### {i}. {issue.get('title', 'Untitled Issue')}\n\n"
                    report += f"**File:** `{issue.get('file_path', 'Unknown')}`  \n"
                    report += f"**Lines:** {issue.get('line_start', 0)}-{issue.get('line_end', 0)}  \n"
                    report += f"**Category:** {issue.get('category', 'Unknown')}  \n"
                    report += f"**Confidence:** {issue.get('confidence', 0.8) * 100:.1f}%  \n\n"
                    
                    if issue.get("description"):
                        report += f"**Description:** {issue['description']}\n\n"
                    
                    if issue.get("code_snippet"):
                        report += "**Code Snippet:**\n```\n" + issue["code_snippet"] + "\n```\n\n"
                    
                    if issue.get("suggestion"):
                        report += f"**Suggestion:** {issue['suggestion']}\n\n"
                    
                    if issue.get("references"):
                        report += "**References:**\n"
                        for ref in issue["references"]:
                            report += f"- {ref}\n"
                        report += "\n"
                    
                    report += "---\n"
        
        # Suggested Actions
        if summary.get("suggested_actions"):
            report += "\n## Suggested Actions\n\n"
            for i, action in enumerate(summary["suggested_actions"], 1):
                report += f"{i}. {action}\n"
        
        # Positive Feedback
        positive_feedback = summary.get("positive_feedback", [])
        if positive_feedback:
            report += "\n## Positive Feedback\n\n"
            for feedback in positive_feedback:
                report += f"- ✅ {feedback}\n"
        
        # Technical Details
        report += f"""

---

## Technical Details

**Tokens Used:** {code_review.token_usage:,}  
**Cost Estimate:** ${float(code_review.estimated_cost):.6f}

*Report generated by CodeSentinel AI*
"""
        
        return report