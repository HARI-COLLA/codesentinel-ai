import asyncio
import json
import traceback
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from celery import Task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import settings
from app.models.pull_request import PullRequest
from app.models.review_job import ReviewJob
from app.models.repository import Repository
from app.services.github_service import GitHubService
from app.workers.celery_app import celery_app

# Create async engine for database access
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_size=5,
    max_overflow=10,
)


class ReviewTask(Task):
    """Base task for review operations with error handling."""
    
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Handle task failure."""
        print(f"❌ Task {task_id} failed: {exc}")
        print(traceback.format_exc())
        
        # Try to update review job status
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            async def update_job():
                async with AsyncSession(engine) as db:
                    review_job_id = args[0] if args else None
                    if review_job_id:
                        from app.services.review_service import ReviewService
                        review_service = ReviewService(db)
                        await review_service.update_review_job_status(
                            review_job_id=review_job_id,
                            status="failed",
                            error_message=str(exc),
                        )
            
            loop.run_until_complete(update_job())
            loop.close()
        except Exception as e:
            print(f"Failed to update review job status: {e}")


@celery_app.task(base=ReviewTask, bind=True, max_retries=3)
def process_review_job(self, review_job_id: str) -> Dict:
    """Process a review job."""
    print(f"🔍 Processing review job: {review_job_id}")
    
    # Run async function in sync context
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        result = loop.run_until_complete(
            _process_review_job_async(review_job_id)
        )
        return result
    except Exception as exc:
        # Retry on certain errors
        if isinstance(exc, (ConnectionError, TimeoutError)):
            print(f"⚠️ Retrying review job {review_job_id}: {exc}")
            raise self.retry(exc=exc, countdown=60)
        else:
            print(f"❌ Failed to process review job {review_job_id}: {exc}")
            raise
    finally:
        loop.close()


async def _process_review_job_async(review_job_id: str) -> Dict:
    """Async function to process a review job."""
    async with AsyncSession(engine) as db:
        # Get review job
        from app.services.review_service import ReviewService
        
        review_service = ReviewService(db)
        review_job = await review_service.get_review_job_by_id(review_job_id)
        
        if not review_job:
            return {"status": "error", "message": "Review job not found"}
        
        # Update status to processing
        review_job = await review_service.update_review_job_status(
            review_job_id=review_job_id,
            status="processing",
        )
        
        # Get pull request
        pull_request = await review_service.get_pull_request_by_id(
            str(review_job.pull_request_id)
        )
        
        if not pull_request:
            await review_service.update_review_job_status(
                review_job_id=review_job_id,
                status="failed",
                error_message="Pull request not found",
            )
            return {"status": "error", "message": "Pull request not found"}
        
        # Get repository
        stmt = select(Repository).where(Repository.id == pull_request.repository_id)
        result = await db.execute(stmt)
        repository = result.scalar_one_or_none()
        
        if not repository:
            await review_service.update_review_job_status(
                review_job_id=review_job_id,
                status="failed",
                error_message="Repository not found",
            )
            return {"status": "error", "message": "Repository not found"}
        
        if not repository.is_active:
            await review_service.update_review_job_status(
                review_job_id=review_job_id,
                status="failed",
                error_message="Repository is inactive",
            )
            return {"status": "error", "message": "Repository is inactive"}
        
        try:
            # Process the review
            result = await _perform_code_review(
                db=db,
                review_job=review_job,
                pull_request=pull_request,
                repository=repository,
            )
            
            # Update job status to completed
            await review_service.update_review_job_status(
                review_job_id=review_job_id,
                status="completed",
            )
            
            return result
            
        except Exception as e:
            # Update job status to failed
            await review_service.update_review_job_status(
                review_job_id=review_job_id,
                status="failed",
                error_message=str(e),
            )
            
            # Increment attempts
            await review_service.increment_review_job_attempts(review_job_id)
            
            raise


async def _perform_code_review(
    db: AsyncSession,
    review_job: ReviewJob,
    pull_request: PullRequest,
    repository: Repository,
) -> Dict:
    """Perform code review for a pull request."""
    from app.services.github_service import GitHubService
    
    github_service = GitHubService(db)
    
    print(f"📋 Reviewing PR #{pull_request.pr_number} in {repository.full_name}")
    
    # Extract repository owner and name from full_name
    full_name_parts = repository.full_name.split("/")
    if len(full_name_parts) != 2:
        raise ValueError(f"Invalid repository full_name: {repository.full_name}")
    
    owner, repo_name = full_name_parts
    
    # Get PR files
    files = await github_service.get_pull_request_files(
        installation_id=repository.installation_id,
        owner=owner,
        repo=repo_name,
        pr_number=pull_request.pr_number,
    )
    
    # Filter for relevant files (Python files for now)
    python_files = [
        file for file in files
        if file.get("filename", "").endswith(".py")
    ]
    
    if not python_files:
        print("ℹ️ No Python files changed in this PR")
        return {
            "status": "completed",
            "message": "No Python files to review",
            "files_processed": 0,
            "findings_count": 0,
        }
    
    print(f"📄 Found {len(python_files)} Python files to review")
    
    # Get file contents for analysis
    file_contents = []
    for file in python_files[:10]:  # Limit to 10 files for now
        filename = file.get("filename")
        patch = file.get("patch", "")
        
        # Get file content
        content = await github_service.get_file_content(
            installation_id=repository.installation_id,
            owner=owner,
            repo=repo_name,
            path=filename,
            ref=pull_request.head_sha,
        )
        
        if content:
            file_contents.append({
                "filename": filename,
                "content": content,
                "patch": patch,
                "status": file.get("status"),
                "additions": file.get("additions", 0),
                "deletions": file.get("deletions", 0),
                "changes": file.get("changes", 0),
            })
    
    print(f"📖 Retrieved {len(file_contents)} file contents")
    
    # Run static analysis (Semgrep, Bandit, Ruff)
    static_findings = await _run_static_analysis(file_contents)
    
    # Run AI analysis (LLM + prompt engineering, deduplicated vs static)
    ai_result = await _run_ai_analysis(
        pull_request=pull_request,
        repository=repository,
        file_contents=file_contents,
        static_findings=static_findings,
    )
    
    # Store the combined review results in the database
    code_review_id = await _store_review_results(
        db=db,
        review_job=review_job,
        pull_request=pull_request,
        static_findings=static_findings,
        ai_result=ai_result,
    )
    
    # Post the review to GitHub
    github_result = await _post_review_to_github(
        db=db,
        pull_request=pull_request,
        repository=repository,
        code_review_id=code_review_id,
        pr_files=file_contents,
    )
    
    all_findings_count = len(static_findings) + len(ai_result["findings"])
    
    return {
        "status": "completed",
        "message": "Review completed successfully",
        "code_review_id": code_review_id,
        "files_processed": len(file_contents),
        "findings_count": all_findings_count,
        "static_findings": len(static_findings),
        "ai_findings": len(ai_result["findings"]),
        "overall_status": "needs_changes" if all_findings_count > 0 else "approved",
        "github_review": github_result,
    }


async def _store_review_results(
    db: AsyncSession,
    review_job: ReviewJob,
    pull_request: PullRequest,
    static_findings: List[Dict],
    ai_result: Dict,
) -> str:
    """Persist combined static + AI review results as CodeReview + Findings."""
    import hashlib
    from decimal import Decimal
    
    from app.models.code_review import CodeReview
    from app.models.finding import Finding
    from app.config import settings
    
    summary = ai_result.get("summary", {})
    meta = ai_result.get("meta", {})
    metrics = ai_result.get("metrics", {})
    
    # Determine overall status from combined risk
    ai_risk = metrics.get("risk_level", "low")
    static_critical = [
        f for f in static_findings
        if f.get("severity") in ("critical", "high")
    ]
    
    if ai_risk in ("critical", "high") or static_critical:
        overall_status = "needs_changes"
    elif ai_risk == "medium" or len(static_findings) > 10:
        overall_status = "needs_changes"
    else:
        overall_status = "approved"
    
    # Full payload for the frontend / reports
    review_payload = {
        "summary": summary,
        "metrics": metrics,
        "meta": meta,
        "static_findings_count": len(static_findings),
        "ai_findings_count": len(ai_result.get("findings", [])),
    }
    
    code_review = CodeReview(
        pull_request_id=str(pull_request.id),
        review_job_id=str(review_job.id),
        model_provider=meta.get("provider", settings.LLM_PROVIDER),
        model_name=meta.get("model", "unknown"),
        review_type="comprehensive",
        summary=summary.get("overall_assessment", ""),
        overall_status=overall_status,
        token_usage=meta.get("total_tokens", 0),
        estimated_cost=Decimal(str(meta.get("cost_estimate", 0.0))),
        review_payload=json.dumps(review_payload),
    )
    
    db.add(code_review)
    await db.flush()  # Get code_review.id before adding findings
    
    # Persist all findings (static first, then AI)
    all_findings = static_findings + ai_result.get("findings", [])
    
    for f in all_findings:
        file_path = f.get("file_path", "") or "unknown"
        line_number = max(1, int(f.get("line_number", 0) or 1))
        
        # Ensure a fingerprint exists (static analyzers should provide one)
        fingerprint = f.get("fingerprint")
        if not fingerprint:
            source_material = f"{file_path}:{line_number}:{f.get('title', '')}"
            fingerprint = hashlib.sha256(source_material.encode()).hexdigest()[:20]
        
        finding = Finding(
            review_id=str(code_review.id),
            file_path=file_path,
            line_number=line_number,
            line_end=int(f.get("end_line", 0) or line_number) or None,
            severity=f.get("severity", "medium"),
            category=f.get("category", "maintainability"),
            title=(f.get("title", "Untitled issue") or "Untitled issue")[:500],
            description=f.get("description", ""),
            suggested_fix=f.get("suggested_fix") or None,
            code_snippet=f.get("code_snippet") or None,
            source=f.get("source", "static_analysis"),
            confidence=Decimal(str(f.get("confidence", 1.0))),
            fingerprint=fingerprint,
            references_json=json.dumps(f.get("references", [])) if f.get("references") else None,
        )
        
        db.add(finding)
    
    await db.commit()
    
    print(f"💾 Stored review results: {len(all_findings)} findings (status: {overall_status})")

    # Record token usage for billing analytics
    await _record_usage(db, code_review, pull_request)

    return str(code_review.id)


async def _record_usage(
    db: AsyncSession,
    code_review: "CodeReview",
    pull_request: "PullRequest",
) -> None:
    """Record LLM usage against the repository's organization."""
    from sqlalchemy import select as sa_select
    from app.models.repository import Repository
    from app.services.usage_service import UsageService

    stmt = sa_select(Repository).where(Repository.id == pull_request.repository_id)
    result = await db.execute(stmt)
    repository = result.scalar_one_or_none()

    if repository:
        usage_svc = UsageService(db)
        await usage_svc.record_from_code_review(
            code_review=code_review,
            organization_id=str(repository.organization_id),
        )


async def _post_review_to_github(
    db: AsyncSession,
    pull_request: PullRequest,
    repository: Repository,
    code_review_id: str,
    pr_files: List[Dict],
) -> Dict:
    """Post the stored review results to the GitHub pull request."""
    from sqlalchemy import select as sa_select
    
    from app.models.code_review import CodeReview
    from app.models.finding import Finding
    from app.services.review_poster import GitHubReviewPoster
    
    # Load the review and its findings
    stmt = sa_select(CodeReview).where(CodeReview.id == code_review_id)
    result = await db.execute(stmt)
    code_review = result.scalar_one_or_none()
    
    if not code_review:
        return {"posted": False, "reason": "Code review not found"}
    
    stmt = sa_select(Finding).where(Finding.review_id == code_review_id)
    result = await db.execute(stmt)
    findings = list(result.scalars().all())
    
    # Sort by severity so the most important issues get inline comments
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}
    findings.sort(key=lambda f: severity_order.get(f.severity, 5))
    
    poster = GitHubReviewPoster(db)
    
    try:
        return await poster.post_review(
            pull_request=pull_request,
            repository=repository,
            code_review=code_review,
            findings=findings,
            pr_files=pr_files,
        )
    except Exception as e:
        print(f"⚠️ Failed to post review to GitHub: {e}")
        return {"posted": False, "reason": str(e)}


async def _run_static_analysis(file_contents: List[Dict]) -> List[Dict]:
    """Run static analysis on file contents."""
    from app.analyzers.analyzer_service import AnalyzerService
    
    print("🔧 Running static analysis with Semgrep, Bandit, and Ruff")
    
    try:
        analyzer_service = AnalyzerService()
        
        # Filter for Python files (our analyzers currently support Python only)
        python_files = []
        for file_data in file_contents:
            filename = file_data.get("filename", "")
            if filename.endswith(".py"):
                python_files.append(file_data)
        
        if not python_files:
            print("ℹ️ No Python files to analyze with static analyzers")
            return []
        
        print(f"📄 Analyzing {len(python_files)} Python files with static analyzers")
        
        # Run static analysis
        findings = await analyzer_service.analyze_multiple_files(
            files=python_files,
            analysis_config={
                "semgrep": True,
                "bandit": True,
                "ruff": True,
            },
        )
        
        # Merge overlapping detections from different tools (same file+line)
        findings = _dedupe_static_findings(findings)
        
        print(f"📊 Found {len(findings)} static analysis findings")
        return findings
        
    except Exception as e:
        print(f"⚠️ Static analysis failed: {e}")
        # Return empty list instead of failing the whole review
        return []


SEVERITY_RANK = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "informational": 4,
}


def _dedupe_static_findings(findings: List[Dict]) -> List[Dict]:
    """
    Merge overlapping detections from Semgrep/Bandit/Ruff.
    
    Multiple analyzers often flag the same line (e.g. SQL injection caught
    by both Bandit and Ruff). We keep the highest-severity, most detailed
    finding per (file, line) and note how many detections were merged.
    """
    if not findings:
        return []
    
    groups: Dict[tuple, List[Dict]] = {}
    for f in findings:
        key = (f.get("file_path", ""), int(f.get("line_number", 0) or 0))
        groups.setdefault(key, []).append(f)
    
    deduped = []
    for group in groups.values():
        if len(group) == 1:
            deduped.append(group[0])
            continue
        
        # Highest severity first, then longest description
        group.sort(key=lambda f: (
            SEVERITY_RANK.get(f.get("severity"), 5),
            -len(f.get("description", "") or ""),
        ))
        best = dict(group[0])  # Copy so we don't mutate analyzer output
        
        merged_count = len(group)
        tools = sorted({g.get("source", "static") or "static" for g in group})
        best["description"] = (
            (best.get("description") or "")
            + f"\n\n*({merged_count} overlapping detection(s) from multiple analyzers merged)*"
        )
        best.setdefault("fingerprint", None)
        
        deduped.append(best)
    
    return deduped


async def _run_ai_analysis(
    pull_request: PullRequest,
    repository: Repository,
    file_contents: List[Dict],
    static_findings: List[Dict],
) -> Dict:
    """Run AI analysis using the AIAnalysisPipeline (LLM + prompt engineering)."""
    from app.ai.analysis_pipeline import AIAnalysisPipeline
    from app.ai.response_parser import ResponseParser
    from app.config import settings
    
    print(f"🤖 Running AI analysis with provider: {settings.LLM_PROVIDER}")
    
    empty_result = {
        "findings": [],
        "summary": {"overall_assessment": "AI analysis unavailable."},
        "metrics": ResponseParser.calculate_review_metrics([], {}),
        "meta": {
            "files_reviewed": 0,
            "model": "none",
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "cost_estimate": 0.0,
        },
    }
    
    if not file_contents:
        print("ℹ️ No files to review with AI")
        return empty_result
    
    try:
        pipeline = AIAnalysisPipeline(llm_provider=settings.LLM_PROVIDER)
        result = await pipeline.analyze(
            repository_name=repository.full_name,
            pull_request=pull_request,
            file_contents=file_contents,
            static_findings=static_findings,
            review_type="comprehensive",
        )
        
        print(
            f"📊 AI analysis found {len(result['findings'])} issues "
            f"across {result['meta']['files_reviewed']} files"
        )
        return result
        
    except Exception as e:
        print(f"⚠️ AI analysis failed: {e}")
        empty_result["summary"]["overall_assessment"] = f"AI analysis failed: {e}"
        empty_result["meta"]["error"] = str(e)
        return empty_result


@celery_app.task
def dispatch_pending_jobs() -> Dict:
    """Sweep up pending jobs that failed to dispatch (worker was down)."""
    print("📬 Dispatching pending review jobs...")
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        result = loop.run_until_complete(_dispatch_pending_jobs_async())
        return result
    finally:
        loop.close()


async def _dispatch_pending_jobs_async() -> Dict:
    """Async function to dispatch pending jobs."""
    from datetime import datetime, timedelta
    
    async with AsyncSession(engine) as db:
        # Jobs pending for over 1 minute (avoids racing fresh dispatches)
        cutoff_time = datetime.utcnow() - timedelta(minutes=1)
        
        stmt = (
            select(ReviewJob)
            .where(
                ReviewJob.status == "pending",
                ReviewJob.created_at < cutoff_time,
            )
            .limit(20)
        )
        
        result = await db.execute(stmt)
        pending_jobs = list(result.scalars().all())
        
        dispatched = 0
        for job in pending_jobs:
            print(f"📬 Dispatching pending job: {job.id}")
            job.status = "queued"
            process_review_job.delay(str(job.id))
            dispatched += 1
        
        await db.commit()
        
        return {
            "status": "completed",
            "message": f"Dispatched {dispatched} pending jobs",
            "dispatched_count": dispatched,
        }


@celery_app.task
def retry_failed_jobs() -> Dict:
    """Retry failed review jobs that haven't exceeded max attempts."""
    print("🔄 Checking for failed jobs to retry...")
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        result = loop.run_until_complete(_retry_failed_jobs_async())
        return result
    finally:
        loop.close()


async def _retry_failed_jobs_async() -> Dict:
    """Async function to retry failed jobs."""
    async with AsyncSession(engine) as db:
        from app.services.review_service import ReviewService
        
        review_service = ReviewService(db)
        
        # Get failed jobs with less than 3 attempts and failed more than 5 minutes ago
        cutoff_time = datetime.utcnow() - timedelta(minutes=5)
        
        stmt = select(ReviewJob).where(
            ReviewJob.status == "failed",
            ReviewJob.attempts < 3,
            ReviewJob.completed_at < cutoff_time,
        ).order_by(ReviewJob.completed_at.asc()).limit(10)
        
        result = await db.execute(stmt)
        failed_jobs = list(result.scalars().all())
        
        retried_count = 0
        
        for job in failed_jobs:
            print(f"🔄 Retrying failed job: {job.id}")
            
            # Reset job status to pending
            job.status = "pending"
            job.error_message = None
            job.started_at = None
            job.completed_at = None
            
            # Queue the job for processing
            process_review_job.delay(str(job.id))
            retried_count += 1
        
        await db.commit()
        
        return {
            "status": "completed",
            "message": f"Retried {retried_count} failed jobs",
            "retried_count": retried_count,
        }


@celery_app.task
def cleanup_old_jobs() -> Dict:
    """Clean up old completed jobs."""
    print("🧹 Cleaning up old jobs...")
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        result = loop.run_until_complete(_cleanup_old_jobs_async())
        return result
    finally:
        loop.close()


async def _cleanup_old_jobs_async() -> Dict:
    """Async function to cleanup old jobs."""
    async with AsyncSession(engine) as db:
        # Delete completed jobs older than 30 days
        cutoff_time = datetime.utcnow() - timedelta(days=30)
        
        stmt = select(ReviewJob).where(
            ReviewJob.status == "completed",
            ReviewJob.completed_at < cutoff_time,
        )
        
        result = await db.execute(stmt)
        old_jobs = list(result.scalars().all())
        
        for job in old_jobs:
            await db.delete(job)
        
        await db.commit()
        
        return {
            "status": "completed",
            "message": f"Cleaned up {len(old_jobs)} old jobs",
            "cleaned_count": len(old_jobs),
        }