from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


# Request schemas
class RepositoryConnectRequest(BaseModel):
    """Repository connection request."""
    
    organization_id: UUID
    installation_id: str = Field(..., min_length=1)
    github_repo_id: int = Field(..., gt=0)
    full_name: Optional[str] = Field(
        None,
        description="GitHub 'owner/repo' slug (e.g. 'acme/api-server'). "
                    "Required unless the GitHub App can list installation repos automatically.",
        pattern=r"^[^/]+/[^/]+$",
    )


class RepositoryUpdateRequest(BaseModel):
    """Repository update request."""
    
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    default_branch: Optional[str] = Field(None, min_length=1, max_length=100)
    is_active: Optional[bool] = None


# Response schemas
class RepositoryResponse(BaseModel):
    """Repository response."""
    
    id: UUID
    organization_id: UUID
    github_repo_id: int
    name: str
    full_name: str
    description: Optional[str] = None
    default_branch: str
    installation_id: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class PullRequestResponse(BaseModel):
    """Pull request response."""
    
    id: UUID
    repository_id: UUID
    pr_number: int
    title: str
    description: Optional[str] = None
    base_branch: str
    head_branch: str
    head_sha: str
    author: str
    status: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ReviewJobResponse(BaseModel):
    """Review job response."""
    
    id: UUID
    pull_request_id: UUID
    status: str
    attempts: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# Internal schemas
class GitHubRepositoryData(BaseModel):
    """GitHub repository data."""
    
    id: int
    name: str
    full_name: str
    description: Optional[str] = None
    default_branch: str = "main"
    owner: str
    private: bool
    html_url: str
    created_at: datetime
    updated_at: datetime
    pushed_at: Optional[datetime] = None


class GitHubPullRequestData(BaseModel):
    """GitHub pull request data."""
    
    number: int
    title: str
    body: Optional[str] = None
    state: str
    base: dict
    head: dict
    user: dict
    created_at: datetime
    updated_at: datetime
    closed_at: Optional[datetime] = None
    merged_at: Optional[datetime] = None