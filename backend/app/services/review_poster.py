"""
GitHub Review Poster for CodeSentinel AI.

Publishes combined static + AI review results back to GitHub:
- One PR review with a markdown summary body
- Inline comments on findings located inside the PR diff
- File-level or summary-body fallback for out-of-diff findings
- Deduplication of previously published findings (per PR)
- Per-finding tracking in the ReviewComment table
"""

import logging
import re
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import GitHubAPIError
from app.models.code_review import CodeReview
from app.models.finding import Finding
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.review_comment import ReviewComment
from app.services.github_service import GitHubService


logger = logging.getLogger(__name__)

# Limits (GitHub review payloads get unwieldy beyond this)
MAX_INLINE_COMMENTS = 20
INLINE_SEVERITIES = ("critical", "high", "medium", "low")

SEVERITY_EMOJI = {
    "critical": "🔴",
    "high": "🟠",
    "medium": "🟡",
    "low": "🔵",
    "informational": "⚪",
}

STATUS_EVENT = {
    "approved": "APPROVE",
    "needs_changes": "REQUEST_CHANGES",
}


def parse_commentable_lines(patch: str) -> Set[int]:
    """
    Parse a unified diff patch and return the set of NEW-side line numbers
    that GitHub will accept inline comments on (context + added lines).
    """
    commentable: Set[int] = set()
    right_line = 0
    in_hunk = False
    
    for line in patch.split("\n"):
        hunk_match = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if hunk_match:
            right_line = int(hunk_match.group(1))
            in_hunk = True
            continue
        
        if not in_hunk or not line:
            continue
        
        marker = line[0]
        if marker == "+":
            # Added line - always commentable
            commentable.add(right_line)
            right_line += 1
        elif marker == "-":
            # Removed line - right side doesn't advance
            continue
        else:
            # Context line - commentable, advances right side
            commentable.add(right_line)
            right_line += 1
    
    return commentable


class GitHubReviewPoster:
    """Posts review results to GitHub pull requests."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.github = GitHubService(db)
    
    async def post_review(
        self,
        pull_request: PullRequest,
        repository: Repository,
        code_review: CodeReview,
        findings: List[Finding],
        pr_files: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Publish a code review to the GitHub pull request.
        
        Args:
            pull_request: PR model instance
            repository: Repository model instance
            code_review: The CodeReview to publish
            findings: Finding rows belonging to the review
            pr_files: PR file list from the GitHub API (used to place
                inline comments only on diff lines)
        
        Returns:
            {"posted": bool, "review_id": ..., "inline_comments": n,
             "skipped_findings": n, "reason": ...}
        """
        # Only publish if the GitHub App is configured
        if not (repository.installation_id and self._github_configured()):
            reason = "GitHub App not configured - review stored but not posted"
            logger.info(reason)
            return {"posted": False, "reason": reason, "inline_comments": 0,
                    "skipped_findings": len(findings)}
        
        owner, repo_name = self._split_full_name(repository.full_name)
        
        # Build the map of commentable lines per file from the diff patches
        commentable_by_file: Dict[str, Set[int]] = {}
        for f in (pr_files or []):
            patch = f.get("patch")
            if patch:
                commentable_by_file[f.get("filename", "")] = parse_commentable_lines(patch)
        
        # Find findings already published on this PR (any previous review)
        published_fingerprints = await self._get_published_fingerprints(
            str(pull_request.id)
        )
        
        # Build inline comments for unpublished, in-diff findings
        inline_comments = []
        skipped = []
        summary_extra = []  # Findings that can't be inlined
        
        for finding in findings:
            if finding.fingerprint in published_fingerprints:
                skipped.append(finding)
                continue
            
            can_inline = (
                finding.file_path in commentable_by_file
                and finding.line_number in commentable_by_file[finding.file_path]
            )
            
            if can_inline and len(inline_comments) < MAX_INLINE_COMMENTS:
                inline_comments.append({
                    "path": finding.file_path,
                    "line": finding.line_number,
                    "side": "RIGHT",
                    "body": self._format_finding_comment(finding),
                })
            else:
                summary_extra.append(finding)
        
        # Build the review body
        body = self._build_review_body(
            code_review=code_review,
            findings=findings,
            summary_extra=summary_extra,
            inline_count=len(inline_comments),
        )
        
        # Decide the review event
        event = STATUS_EVENT.get(code_review.overall_status, "COMMENT")
        
        try:
            review = await self.github.create_review(
                installation_id=repository.installation_id,
                owner=owner,
                repo=repo_name,
                pr_number=pull_request.pr_number,
                body=body,
                event=event,
                comments=inline_comments,
                commit_id=pull_request.head_sha,
            )
            
            review_id = review.get("id")
            
            # Track the published comments
            tracked = await self._track_inline_comments(
                repository=repository,
                pull_request=pull_request,
                inline_comments=inline_comments,
                findings=findings,
                review_id=review_id,
            )
            
            logger.info(
                f"Posted review {review_id} to PR #{pull_request.pr_number} "
                f"({len(inline_comments)} inline comments, "
                f"{len(skipped)} previously published findings skipped)"
            )
            
            return {
                "posted": True,
                "review_id": review_id,
                "review_url": review.get("html_url"),
                "event": event,
                "inline_comments": len(inline_comments),
                "tracked_comments": tracked,
                "skipped_findings": len(skipped),
                "summary_only_findings": len(summary_extra),
            }
            
        except GitHubAPIError as e:
            logger.error(f"Failed to post review to GitHub: {e}")
            # Record failures so we don't lose the state
            await self._record_failed_comments(findings, str(e))
            return {
                "posted": False,
                "reason": f"GitHub API error: {e}",
                "inline_comments": 0,
                "skipped_findings": len(skipped),
            }
    
    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    
    @staticmethod
    def _github_configured() -> bool:
        from app.config import settings
        return bool(settings.GITHUB_APP_ID and settings.GITHUB_APP_PRIVATE_KEY)
    
    @staticmethod
    def _split_full_name(full_name: str) -> Tuple[str, str]:
        parts = full_name.split("/")
        if len(parts) != 2:
            raise ValueError(f"Invalid repository full_name: {full_name}")
        return parts[0], parts[1]
    
    async def _get_published_fingerprints(
        self,
        pull_request_id: str,
    ) -> Set[str]:
        """Fingerprints of findings already commented on this PR."""
        stmt = (
            select(Finding.fingerprint)
            .join(ReviewComment, ReviewComment.finding_id == Finding.id)
            .join(CodeReview, CodeReview.id == Finding.review_id)
            .where(
                CodeReview.pull_request_id == pull_request_id,
                ReviewComment.status == "published",
            )
        )
        result = await self.db.execute(stmt)
        return set(result.scalars().all())
    
    def _format_finding_comment(self, finding: Finding) -> str:
        """Markdown body for a single inline comment."""
        emoji = SEVERITY_EMOJI.get(finding.severity, "⚪")
        source_label = "AI" if finding.source == "ai_analysis" else "static"
        confidence = f"{float(finding.confidence) * 100:.0f}%"
        
        lines = [
            f"{emoji} **{finding.title}**",
            "",
            f"`{finding.severity.upper()}` · {finding.category} · "
            f"via {source_label} analysis · confidence {confidence}",
            "",
            finding.description or "",
        ]
        
        if finding.suggested_fix:
            lines += ["", "**Suggested fix:**", finding.suggested_fix]
        
        if finding.code_snippet:
            snippet = finding.code_snippet
            if len(snippet) > 600:
                snippet = snippet[:600] + "\n..."
            lines += ["", "```", snippet, "```"]
        
        lines += ["", "---", "*Posted by CodeSentinel AI 🤖*"]
        
        return "\n".join(lines)
    
    def _build_review_body(
        self,
        code_review: CodeReview,
        findings: List[Finding],
        summary_extra: List[Finding],
        inline_count: int,
    ) -> str:
        """Markdown body for the PR review summary."""
        # Severity distribution
        severity_counts: Dict[str, int] = {}
        for f in findings:
            severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1
        
        static_count = sum(1 for f in findings if f.source == "static_analysis")
        ai_count = sum(1 for f in findings if f.source == "ai_analysis")
        
        if code_review.overall_status == "approved":
            status_line = "## ✅ CodeSentinel AI Review — No blocking issues"
        else:
            status_line = "## ⚠️ CodeSentinel AI Review — Changes requested"
        
        body_lines = [
            status_line,
            "",
            code_review.summary or "Automated review completed.",
            "",
            "### Findings",
            "",
            f"| Severity | Count |",
            f"|----------|-------|",
        ]
        
        for sev in ("critical", "high", "medium", "low", "informational"):
            if sev in severity_counts:
                body_lines.append(
                    f"| {SEVERITY_EMOJI.get(sev, '⚪')} {sev} | {severity_counts[sev]} |"
                )
        
        body_lines += [
            "",
            f"**{len(findings)} total findings** "
            f"({static_count} from static analysis, {ai_count} from AI review)"
            + (f", {inline_count} commented inline below" if inline_count else ""),
        ]
        
        # Out-of-diff findings that could not be inlined
        if summary_extra:
            body_lines += ["", "### Additional findings", ""]
            for f in summary_extra[:15]:
                emoji = SEVERITY_EMOJI.get(f.severity, "⚪")
                body_lines.append(
                    f"- {emoji} **{f.title}** — `{f.file_path}:{f.line_number}` "
                    f"({f.severity}, {f.category})"
                )
            if len(summary_extra) > 15:
                body_lines.append(f"- …and {len(summary_extra) - 15} more")
        
        # Technical footer
        body_lines += [
            "",
            "---",
            f"Model: `{code_review.model_name}` · "
            f"Tokens: {code_review.token_usage:,} · "
            f"Cost: ${float(code_review.estimated_cost):.4f}",
            "*Configured to review every push. Feedback? React to a comment.*",
        ]
        
        return "\n".join(body_lines)
    
    async def _track_inline_comments(
        self,
        repository: Repository,
        pull_request: PullRequest,
        inline_comments: List[Dict[str, Any]],
        findings: List[Finding],
        review_id: Optional[int],
    ) -> int:
        """Persist ReviewComment rows for the posted inline comments."""
        if not inline_comments:
            return 0
        
        # Fetch the created comments to get their GitHub IDs
        owner, repo_name = self._split_full_name(repository.full_name)
        github_comment_ids: Dict[Tuple[str, int], str] = {}
        
        if review_id:
            try:
                comments = await self.github.get_review_comments(
                    installation_id=repository.installation_id,
                    owner=owner,
                    repo=repo_name,
                    pr_number=pull_request.pr_number,
                    review_id=review_id,
                )
                for c in comments:
                    # GitHub returns line/original_line; prefer "line"
                    line = c.get("line") or c.get("original_line") or 0
                    github_comment_ids[(c.get("path", ""), int(line))] = str(c["id"])
            except GitHubAPIError as e:
                logger.warning(f"Could not fetch review comment IDs: {e}")
        
        now = datetime.utcnow()
        tracked = 0
        
        for comment_spec in inline_comments:
            key = (comment_spec["path"], comment_spec["line"])
            github_id = github_comment_ids.get(key)
            
            if not github_id:
                # Fall back to the review id as a stable reference
                github_id = f"review-{review_id}-{comment_spec['path']}:{comment_spec['line']}"
            
            # Find the matching finding
            matching = next(
                (
                    f for f in findings
                    if f.file_path == comment_spec["path"]
                    and f.line_number == comment_spec["line"]
                ),
                None,
            )
            
            if not matching:
                continue
            
            review_comment = ReviewComment(
                finding_id=str(matching.id),
                github_comment_id=github_id,
                status="published",
                published_at=now,
            )
            self.db.add(review_comment)
            tracked += 1
        
        await self.db.commit()
        return tracked
    
    async def _record_failed_comments(
        self,
        findings: List[Finding],
        error: str,
    ) -> None:
        """Record publication failures for diagnostics."""
        logger.error(f"Review posting failed: {error}")
        # We don't create ReviewComment rows for failures (finding_id is
        # required and no GitHub comment exists); the error is logged and
        # surfaced through the review job instead.
