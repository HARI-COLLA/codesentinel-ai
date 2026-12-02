import hmac
import hashlib
import json
import jwt
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import GitHubAPIError, ValidationError
from app.models.repository import Repository


class GitHubService:
    """Service for GitHub API interactions and webhook handling."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.base_url = "https://api.github.com"
        self.timeout = 30
    
    async def verify_webhook_signature(
        self,
        payload_body: bytes,
        signature_header: str,
    ) -> bool:
        """Verify GitHub webhook signature."""
        if not settings.GITHUB_WEBHOOK_SECRET:
            raise ValidationError("GitHub webhook secret not configured")
        
        # Compute expected signature
        expected_signature = hmac.new(
            settings.GITHUB_WEBHOOK_SECRET.encode(),
            payload_body,
            hashlib.sha256,
        ).hexdigest()
        
        # Compare signatures
        expected_signature = f"sha256={expected_signature}"
        return hmac.compare_digest(expected_signature, signature_header)
    
    def create_jwt_token(self) -> str:
        """Create JWT token for GitHub App authentication."""
        if not settings.GITHUB_APP_ID or not settings.GITHUB_APP_PRIVATE_KEY:
            raise ValidationError("GitHub App credentials not configured")
        
        # Generate JWT token
        payload = {
            "iat": int(time.time()) - 60,  # Issued at time, 60 seconds in the past
            "exp": int(time.time()) + (10 * 60),  # JWT expiration time (10 minutes)
            "iss": settings.GITHUB_APP_ID,
        }
        
        # Create JWT token
        token = jwt.encode(
            payload,
            settings.GITHUB_APP_PRIVATE_KEY.replace('\\n', '\n'),
            algorithm="RS256",
        )
        
        return token
    
    async def get_installation_access_token(
        self,
        installation_id: str,
    ) -> str:
        """Get installation access token for a specific installation."""
        jwt_token = self.create_jwt_token()
        
        headers = {
            "Authorization": f"Bearer {jwt_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/app/installations/{installation_id}/access_tokens",
                headers=headers,
            )
            
            if response.status_code != 201:
                raise GitHubAPIError(
                    f"Failed to get installation token: {response.text}"
                )
            
            data = response.json()
            return data["token"]
    
    async def get_installation_repositories(
        self,
        installation_id: str,
    ) -> List[Dict[str, Any]]:
        """Get repositories accessible to an installation."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/installation/repositories",
                headers=headers,
            )
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get installation repositories: {response.text}"
                )
            
            data = response.json()
            return data["repositories"]
    
    async def get_repository_details(
        self,
        installation_id: str,
        owner: str,
        repo: str,
    ) -> Dict[str, Any]:
        """Get repository details."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}",
                headers=headers,
            )
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get repository details: {response.text}"
                )
            
            return response.json()
    
    async def get_pull_request(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        pr_number: int,
    ) -> Dict[str, Any]:
        """Get pull request details."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}",
                headers=headers,
            )
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get pull request: {response.text}"
                )
            
            return response.json()
    
    async def get_pull_request_files(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        pr_number: int,
    ) -> List[Dict[str, Any]]:
        """Get files changed in a pull request."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/files",
                headers=headers,
            )
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get pull request files: {response.text}"
                )
            
            return response.json()
    
    async def get_file_content(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        path: str,
        ref: Optional[str] = None,
    ) -> Optional[str]:
        """Get file content from repository."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        params = {}
        if ref:
            params["ref"] = ref
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/contents/{path}",
                headers=headers,
                params=params,
            )
            
            if response.status_code == 404:
                return None
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get file content: {response.text}"
                )
            
            data = response.json()
            
            # Decode base64 content
            if "content" in data:
                import base64
                content = data["content"]
                # Remove newlines from base64 content
                content = content.replace("\n", "")
                return base64.b64decode(content).decode("utf-8")
            
            return None
    
    async def create_review_comment(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        pr_number: int,
        body: str,
        commit_id: str,
        path: str,
        line: int,
        side: str = "RIGHT",
    ) -> Dict[str, Any]:
        """Create a review comment on a pull request."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        payload = {
            "body": body,
            "commit_id": commit_id,
            "path": path,
            "line": line,
            "side": side,
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/comments",
                headers=headers,
                json=payload,
            )
            
            if response.status_code not in [200, 201]:
                raise GitHubAPIError(
                    f"Failed to create review comment: {response.text}"
                )
            
            return response.json()
    
    async def create_review(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        pr_number: int,
        body: str,
        event: str = "COMMENT",
        comments: Optional[List[Dict]] = None,
        commit_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a review on a pull request."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        payload = {
            "body": body,
            "event": event,
        }
        
        if commit_id:
            payload["commit_id"] = commit_id
        
        if comments:
            payload["comments"] = comments
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
                headers=headers,
                json=payload,
            )
            
            if response.status_code not in [200, 201]:
                raise GitHubAPIError(
                    f"Failed to create review: {response.text}"
                )
            
            return response.json()
    
    async def get_review_comments(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        pr_number: int,
        review_id: int,
    ) -> List[Dict[str, Any]]:
        """List the inline comments submitted as part of a review."""
        access_token = await self.get_installation_access_token(installation_id)
        
        headers = {
            "Authorization": f"token {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/reviews/{review_id}/comments",
                headers=headers,
            )
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get review comments: {response.text}"
                )
            
            return response.json()
    
    async def get_installation_info(
        self,
        installation_id: str,
    ) -> Dict[str, Any]:
        """Get installation information."""
        jwt_token = self.create_jwt_token()
        
        headers = {
            "Authorization": f"Bearer {jwt_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/app/installations/{installation_id}",
                headers=headers,
            )
            
            if response.status_code != 200:
                raise GitHubAPIError(
                    f"Failed to get installation info: {response.text}"
                )
            
            return response.json()
    
    async def handle_installation_event(
        self,
        event_data: Dict[str, Any],
    ) -> None:
        """Handle GitHub installation event."""
        from sqlalchemy import select
        
        action = event_data.get("action")
        installation = event_data.get("installation", {})
        installation_id = str(installation.get("id"))
        
        if action == "deleted":
            # Remove all repositories for this installation
            stmt = select(Repository).where(
                Repository.installation_id == installation_id
            )
            result = await self.db.execute(stmt)
            repositories = result.scalars().all()
            
            for repo in repositories:
                repo.is_active = False
            
            await self.db.commit()
    
    async def handle_pull_request_event(
        self,
        event_data: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Handle GitHub pull request event and return PR data."""
        action = event_data.get("action")
        pull_request = event_data.get("pull_request", {})
        repository = event_data.get("repository", {})
        
        # Only process supported actions
        if action not in ["opened", "synchronize", "reopened"]:
            return None
        
        # Extract PR data
        pr_data = {
            "pr_number": pull_request.get("number"),
            "title": pull_request.get("title"),
            "description": pull_request.get("body"),
            "base_branch": pull_request.get("base", {}).get("ref"),
            "head_branch": pull_request.get("head", {}).get("ref"),
            "head_sha": pull_request.get("head", {}).get("sha"),
            "author": pull_request.get("user", {}).get("login"),
            "status": pull_request.get("state"),
            "repository": {
                "id": repository.get("id"),
                "name": repository.get("name"),
                "full_name": repository.get("full_name"),
                "owner": repository.get("owner", {}).get("login"),
            },
            "installation_id": str(event_data.get("installation", {}).get("id")),
        }
        
        return pr_data