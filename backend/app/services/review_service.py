from datetime import datetime
from typing import List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.pull_request import PullRequest
from app.models.review_job import ReviewJob
from app.models.repository import Repository


class ReviewService:
    """Service for review management operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def get_or_create_pull_request(
        self,
        repository_id: str,
        pr_number: int,
        title: str,
        description: Optional[str],
        base_branch: str,
        head_branch: str,
        head_sha: str,
        author: str,
        status: str = "open",
    ) -> PullRequest:
        """Get or create a pull request record."""
        # Check if pull request already exists
        stmt = select(PullRequest).where(
            PullRequest.repository_id == UUID(repository_id),
            PullRequest.pr_number == pr_number,
        )
        result = await self.db.execute(stmt)
        existing_pr = result.scalar_one_or_none()
        
        if existing_pr:
            # Update existing PR
            existing_pr.title = title
            existing_pr.description = description
            existing_pr.base_branch = base_branch
            existing_pr.head_branch = head_branch
            existing_pr.head_sha = head_sha
            existing_pr.author = author
            existing_pr.status = status
            
            await self.db.commit()
            await self.db.refresh(existing_pr)
            return existing_pr
        
        # Create new pull request
        pull_request = PullRequest(
            repository_id=UUID(repository_id),
            pr_number=pr_number,
            title=title,
            description=description,
            base_branch=base_branch,
            head_branch=head_branch,
            head_sha=head_sha,
            author=author,
            status=status,
        )
        
        self.db.add(pull_request)
        await self.db.commit()
        await self.db.refresh(pull_request)
        
        return pull_request
    
    async def get_pull_request_by_id(self, pull_request_id: str) -> Optional[PullRequest]:
        """Get pull request by ID."""
        stmt = select(PullRequest).where(PullRequest.id == UUID(pull_request_id))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_repository_pull_requests(
        self,
        repository_id: str,
        skip: int = 0,
        limit: int = 100,
    ) -> List[PullRequest]:
        """Get pull requests for a repository."""
        stmt = (
            select(PullRequest)
            .where(PullRequest.repository_id == UUID(repository_id))
            .order_by(PullRequest.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
    
    async def create_review_job(
        self,
        pull_request_id: str,
    ) -> ReviewJob:
        """Create a review job for a pull request."""
        # Check if pull request exists
        pull_request = await self.get_pull_request_by_id(pull_request_id)
        if not pull_request:
            raise NotFoundError("Pull request not found")
        
        # Check for existing pending or processing jobs
        stmt = select(ReviewJob).where(
            ReviewJob.pull_request_id == UUID(pull_request_id),
            ReviewJob.status.in_(["pending", "queued", "processing"]),
        )
        result = await self.db.execute(stmt)
        existing_job = result.scalar_one_or_none()
        
        if existing_job:
            return existing_job
        
        # Create new review job
        review_job = ReviewJob(
            pull_request_id=UUID(pull_request_id),
            status="pending",
            attempts=0,
        )
        
        self.db.add(review_job)
        await self.db.commit()
        await self.db.refresh(review_job)
        
        # Dispatch to the Celery worker
        await self._dispatch_review_job(review_job)
        
        return review_job
    
    async def _dispatch_review_job(self, review_job: ReviewJob) -> None:
        """Send the review job to the Celery worker queue."""
        try:
            from app.workers.review_tasks import process_review_job
            
            process_review_job.delay(str(review_job.id))
            
            # Mark as queued once the task is accepted
            review_job.status = "queued"
            await self.db.commit()
            
        except Exception as e:
            # Worker unreachable - the job stays pending and will be picked
            # up by the periodic dispatch_pending_jobs sweep.
            print(f"⚠️ Could not dispatch review job {review_job.id}: {e}")
    
    async def get_review_job_by_id(self, review_job_id: str) -> Optional[ReviewJob]:
        """Get review job by ID."""
        stmt = select(ReviewJob).where(ReviewJob.id == UUID(review_job_id))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update_review_job_status(
        self,
        review_job_id: str,
        status: str,
        error_message: Optional[str] = None,
    ) -> ReviewJob:
        """Update review job status."""
        review_job = await self.get_review_job_by_id(review_job_id)
        if not review_job:
            raise NotFoundError("Review job not found")
        
        review_job.status = status
        
        if status == "processing":
            review_job.started_at = datetime.utcnow()
        elif status in ["completed", "failed", "cancelled"]:
            review_job.completed_at = datetime.utcnow()
        
        if error_message:
            review_job.error_message = error_message
        
        await self.db.commit()
        await self.db.refresh(review_job)
        
        return review_job
    
    async def increment_review_job_attempts(self, review_job_id: str) -> ReviewJob:
        """Increment review job attempts."""
        review_job = await self.get_review_job_by_id(review_job_id)
        if not review_job:
            raise NotFoundError("Review job not found")
        
        review_job.attempts += 1
        
        await self.db.commit()
        await self.db.refresh(review_job)
        
        return review_job
    
    async def get_pull_request_review_jobs(
        self,
        pull_request_id: str,
    ) -> List[ReviewJob]:
        """Get review jobs for a pull request."""
        stmt = (
            select(ReviewJob)
            .where(ReviewJob.pull_request_id == UUID(pull_request_id))
            .order_by(ReviewJob.created_at.desc())
        )
        
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
    
    async def trigger_manual_review(
        self,
        pull_request_id: str,
        user_id: str,
    ) -> ReviewJob:
        """Trigger a manual review for a pull request."""
        # Check if user has access to the repository
        pull_request = await self.get_pull_request_by_id(pull_request_id)
        if not pull_request:
            raise NotFoundError("Pull request not found")
        
        # Get repository to check organization membership
        stmt = select(Repository).where(Repository.id == pull_request.repository_id)
        result = await self.db.execute(stmt)
        repository = result.scalar_one_or_none()
        
        if not repository:
            raise NotFoundError("Repository not found")
        
        # Check if user is a member of the organization
        from sqlalchemy import select
        from app.models.membership import Membership
        
        stmt = select(Membership).where(
            Membership.organization_id == repository.organization_id,
            Membership.user_id == UUID(user_id),
        )
        result = await self.db.execute(stmt)
        membership = result.scalar_one_or_none()
        
        if not membership:
            raise ValidationError("User does not have access to this repository")
        
        # Create review job
        review_job = await self.create_review_job(pull_request_id)
        
        return review_job