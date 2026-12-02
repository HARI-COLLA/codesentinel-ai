import json
from typing import Dict, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import DbSession
from app.core.exceptions import ValidationError
from app.services.github_service import GitHubService
from app.services.repository_service import RepositoryService
from app.services.review_service import ReviewService


router = APIRouter()


@router.post("/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: DbSession,
    x_hub_signature_256: str = Header(None),
    x_github_event: str = Header(None),
    x_github_delivery: str = Header(None),
) -> JSONResponse:
    """Handle GitHub webhook events."""
    
    # Read request body
    try:
        body_bytes = await request.body()
        payload = json.loads(body_bytes)
    except json.JSONDecodeError:
        raise ValidationError("Invalid JSON payload")
    
    # Verify webhook signature
    github_service = GitHubService(db)
    
    if x_hub_signature_256:
        if not await github_service.verify_webhook_signature(
            body_bytes,
            x_hub_signature_256,
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid webhook signature",
            )
    
    # Process webhook event
    await process_github_event(
        db=db,
        event_type=x_github_event,
        delivery_id=x_github_delivery,
        payload=payload,
        background_tasks=background_tasks,
    )
    
    # Return success response immediately
    return JSONResponse(
        content={"status": "received"},
        status_code=202,  # Accepted
    )


async def process_github_event(
    db: DbSession,
    event_type: str,
    delivery_id: str,
    payload: Dict[str, Any],
    background_tasks: BackgroundTasks,
) -> None:
    """Process GitHub webhook event."""
    from sqlalchemy import select
    from app.models.webhook_event import WebhookEvent
    
    # Store webhook event for tracking
    webhook_event = WebhookEvent(
        github_delivery_id=delivery_id or "unknown",
        event_type=event_type or "unknown",
        action=payload.get("action"),
        payload_metadata={
            "action": payload.get("action"),
            "repository_id": payload.get("repository", {}).get("id"),
            "sender": payload.get("sender", {}).get("login"),
        },
        raw_payload=payload,
        status="received",
    )
    
    db.add(webhook_event)
    await db.commit()
    
    # Process based on event type
    if event_type == "installation":
        await handle_installation_event(db, payload)
    
    elif event_type == "installation_repositories":
        await handle_installation_repositories_event(db, payload)
    
    elif event_type == "pull_request":
        await handle_pull_request_event(
            db,
            payload,
            background_tasks,
        )
    
    # Mark event as processed
    webhook_event.status = "processed"
    webhook_event.processed_at = datetime.utcnow()
    await db.commit()


async def handle_installation_event(
    db: DbSession,
    payload: Dict[str, Any],
) -> None:
    """Handle GitHub installation event."""
    github_service = GitHubService(db)
    await github_service.handle_installation_event(payload)


async def handle_installation_repositories_event(
    db: DbSession,
    payload: Dict[str, Any],
) -> None:
    """Handle GitHub installation repositories event."""
    action = payload.get("action")
    installation = payload.get("installation", {})
    installation_id = str(installation.get("id"))
    
    if action == "added":
        # New repositories added to installation
        repositories_added = payload.get("repositories_added", [])
        
        for repo_data in repositories_added:
            # Check if repository already exists
            repository_service = RepositoryService(db)
            existing_repo = await repository_service.get_repository_by_github_id(
                repo_data.get("id")
            )
            
            if not existing_repo:
                # Repository doesn't exist, could prompt user to connect
                pass


async def handle_pull_request_event(
    db: DbSession,
    payload: Dict[str, Any],
    background_tasks: BackgroundTasks,
) -> None:
    """Handle GitHub pull request event."""
    from sqlalchemy import select
    from app.models.repository import Repository
    
    github_service = GitHubService(db)
    pr_data = await github_service.handle_pull_request_event(payload)
    
    if not pr_data:
        return  # Unsupported action
    
    # Get repository from database
    repository_service = RepositoryService(db)
    repository = await repository_service.get_repository_by_github_id(
        pr_data["repository"]["id"]
    )
    
    if not repository:
        # Repository not connected to CodeSentinel
        return
    
    if not repository.is_active:
        # Repository is inactive
        return
    
    # Create or update pull request
    pull_request_service = ReviewService(db)
    pull_request = await pull_request_service.get_or_create_pull_request(
        repository_id=repository.id,
        pr_number=pr_data["pr_number"],
        title=pr_data["title"],
        description=pr_data["description"],
        base_branch=pr_data["base_branch"],
        head_branch=pr_data["head_branch"],
        head_sha=pr_data["head_sha"],
        author=pr_data["author"],
        status=pr_data["status"],
    )
    
    # Queue review job in background
    background_tasks.add_task(
        create_review_job,
        db,
        pull_request.id,
    )


async def create_review_job(
    db: AsyncSession,
    pull_request_id: str,
) -> None:
    """Create a review job for a pull request."""
    from app.services.review_service import ReviewService
    
    review_service = ReviewService(db)
    await review_service.create_review_job(pull_request_id)


# Helper function to get datetime
from datetime import datetime