from typing import List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.repository import Repository
from app.models.organization import Organization
from app.models.membership import Membership


class RepositoryService:
    """Service for repository management operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_repository(
        self,
        organization_id: str,
        github_repo_id: int,
        name: str,
        full_name: str,
        installation_id: str,
        default_branch: str = "main",
        description: Optional[str] = None,
    ) -> Repository:
        """Create a new repository record."""
        # Check if repository already exists
        stmt = select(Repository).where(
            Repository.github_repo_id == github_repo_id,
        )
        result = await self.db.execute(stmt)
        existing_repo = result.scalar_one_or_none()
        
        if existing_repo:
            raise ConflictError("Repository already exists")
        
        # Check if organization exists
        stmt = select(Organization).where(Organization.id == UUID(organization_id))
        result = await self.db.execute(stmt)
        organization = result.scalar_one_or_none()
        
        if not organization:
            raise NotFoundError("Organization not found")
        
        # Create repository
        repository = Repository(
            organization_id=UUID(organization_id),
            github_repo_id=github_repo_id,
            name=name,
            full_name=full_name,
            description=description,
            default_branch=default_branch,
            installation_id=installation_id,
            is_active=True,
        )
        
        self.db.add(repository)
        await self.db.commit()
        await self.db.refresh(repository)
        
        return repository
    
    async def get_repository_by_id(self, repository_id: str) -> Optional[Repository]:
        """Get repository by ID."""
        stmt = select(Repository).where(Repository.id == UUID(repository_id))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_repository_by_github_id(self, github_repo_id: int) -> Optional[Repository]:
        """Get repository by GitHub ID."""
        stmt = select(Repository).where(Repository.github_repo_id == github_repo_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_organization_repositories(
        self,
        organization_id: str,
        user_id: str,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Repository]:
        """Get repositories for an organization that a user can access."""
        # Check if user is a member of the organization
        stmt = select(Membership).where(
            Membership.organization_id == UUID(organization_id),
            Membership.user_id == UUID(user_id),
        )
        result = await self.db.execute(stmt)
        membership = result.scalar_one_or_none()
        
        if not membership:
            return []
        
        # Get repositories
        stmt = (
            select(Repository)
            .where(Repository.organization_id == UUID(organization_id))
            .order_by(Repository.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
    
    async def update_repository(
        self,
        repository_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        default_branch: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Repository:
        """Update repository details."""
        repository = await self.get_repository_by_id(repository_id)
        if not repository:
            raise NotFoundError("Repository not found")
        
        if name is not None:
            repository.name = name
        if description is not None:
            repository.description = description
        if default_branch is not None:
            repository.default_branch = default_branch
        if is_active is not None:
            repository.is_active = is_active
        
        await self.db.commit()
        await self.db.refresh(repository)
        
        return repository
    
    async def delete_repository(self, repository_id: str) -> None:
        """Delete a repository (soft delete)."""
        repository = await self.get_repository_by_id(repository_id)
        if not repository:
            raise NotFoundError("Repository not found")
        
        repository.is_active = False
        await self.db.commit()
    
    async def connect_repository(
        self,
        organization_id: str,
        user_id: str,
        installation_id: str,
        github_repo_id: int,
        full_name: Optional[str] = None,
    ) -> Repository:
        """Connect a GitHub repository to CodeSentinel.
        
        ``full_name`` should be the GitHub ``owner/repo`` slug.  If omitted we
        fetch it from the installation's repository list.
        """
        from app.services.github_service import GitHubService

        # Check permission
        stmt = select(Membership).where(
            Membership.organization_id == UUID(organization_id),
            Membership.user_id == UUID(user_id),
            Membership.role.in_(["owner", "admin"]),
        )
        result = await self.db.execute(stmt)
        if not result.scalar_one_or_none():
            raise ValidationError("Admin or owner role required to connect repositories")

        github_service = GitHubService(self.db)

        # Resolve the owner/repo slug
        if full_name:
            if "/" not in full_name:
                raise ValidationError("full_name must be in 'owner/repo' format")
            owner, repo_slug = full_name.split("/", 1)
        else:
            # Try to find the repo in the installation list
            try:
                install_repos = await github_service.get_installation_repositories(installation_id)
            except Exception as e:
                raise ValidationError(
                    f"Could not list installation repositories: {e}. "
                    "Pass full_name='owner/repo' explicitly."
                )
            match = next(
                (r for r in install_repos if r.get("id") == github_repo_id), None
            )
            if not match:
                raise NotFoundError(
                    f"Repository ID {github_repo_id} not found in installation {installation_id}. "
                    "Pass full_name='owner/repo' explicitly."
                )
            fn = match.get("full_name", "")
            if "/" not in fn:
                raise ValidationError("GitHub returned an unexpected full_name format")
            owner, repo_slug = fn.split("/", 1)

        # Fetch authoritative details from GitHub
        repo_details = await github_service.get_repository_details(
            installation_id=installation_id,
            owner=owner,
            repo=repo_slug,
        )

        return await self.create_repository(
            organization_id=organization_id,
            github_repo_id=github_repo_id,
            name=repo_details.get("name", repo_slug),
            full_name=repo_details.get("full_name", f"{owner}/{repo_slug}"),
            installation_id=installation_id,
            default_branch=repo_details.get("default_branch", "main"),
            description=repo_details.get("description"),
        )
    
    async def get_installation_repositories(
        self,
        installation_id: str,
    ) -> List[Repository]:
        """Get all repositories for a GitHub installation."""
        stmt = select(Repository).where(
            Repository.installation_id == installation_id,
            Repository.is_active == True,
        ).order_by(Repository.created_at.desc())
        
        result = await self.db.execute(stmt)
        return list(result.scalars().all())