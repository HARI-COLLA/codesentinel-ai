from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from enum import Enum
import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime

from app.config import settings
from app.core.exceptions import LLMError


class LLMProvider(Enum):
    """Supported LLM providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GROQ = "groq"
    AZURE_OPENAI = "azure_openai"
    LOCAL = "local"
    # Add more providers as needed


@dataclass
class LLMResponse:
    """Structured response from LLM."""
    content: str
    raw_response: Dict[str, Any]
    model: str
    provider: LLMProvider
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    processing_time: float = 0.0
    cost_estimate: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "content": self.content,
            "model": self.model,
            "provider": self.provider.value,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "processing_time": self.processing_time,
            "cost_estimate": self.cost_estimate,
            "timestamp": datetime.utcnow().isoformat(),
        }


@dataclass
class LLMRequest:
    """LLM request parameters."""
    prompt: str
    system_prompt: Optional[str] = None
    temperature: float = 0.1
    max_tokens: int = 4000
    top_p: float = 1.0
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    stop_sequences: Optional[List[str]] = None
    model: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API calls."""
        return {
            "prompt": self.prompt,
            "system_prompt": self.system_prompt,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
            "frequency_penalty": self.frequency_penalty,
            "presence_penalty": self.presence_penalty,
            "stop_sequences": self.stop_sequences,
            "model": self.model,
        }


class BaseLLMClient(ABC):
    """Abstract base class for LLM clients."""
    
    def __init__(self, provider: LLMProvider, api_key: Optional[str] = None):
        self.provider = provider
        self.api_key = api_key or settings.LLM_API_KEY
        self.timeout = 60  # Default timeout in seconds
        self.max_retries = 3
        self.retry_delay = 1  # seconds
        
        if not self.api_key and provider != LLMProvider.LOCAL:
            raise LLMError(f"API key required for {provider.value}")
    
    @abstractmethod
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """Perform chat completion."""
        pass
    
    @abstractmethod
    async def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        pass
    
    @abstractmethod
    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost for token usage."""
        pass
    
    async def generate_with_retry(self, request: LLMRequest) -> LLMResponse:
        """Generate response with retry logic."""
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                return await self.chat_completion(request)
                
            except Exception as e:
                last_error = e
                
                # Check if we should retry
                if not self._should_retry(e):
                    raise
                
                # Wait before retry
                if attempt < self.max_retries - 1:
                    wait_time = self.retry_delay * (2 ** attempt)  # Exponential backoff
                    print(f"Retry attempt {attempt + 1}/{self.max_retries} after {wait_time}s")
                    await asyncio.sleep(wait_time)
        
        # If we get here, all retries failed
        raise LLMError(f"Failed after {self.max_retries} retries: {last_error}")
    
    def _should_retry(self, error: Exception) -> bool:
        """Determine if a request should be retried."""
        error_str = str(error).lower()
        
        # Retry on these errors
        retry_errors = [
            "timeout",
            "rate limit",
            "429",
            "503",
            "service unavailable",
            "connection",
            "network",
        ]
        
        return any(retry_error in error_str for retry_error in retry_errors)
    
    def _calculate_processing_time(self, start_time: float) -> float:
        """Calculate processing time."""
        return time.time() - start_time


class OpenAIClient(BaseLLMClient):
    """OpenAI client implementation."""
    
    def __init__(self, api_key: Optional[str] = None):
        super().__init__(LLMProvider.OPENAI, api_key)
        self.base_url = "https://api.openai.com/v1"
        self.default_model = settings.LLM_MODEL or "gpt-3.5-turbo"
        
        # Model pricing (per 1K tokens)
        self.pricing = {
            "gpt-3.5-turbo": {"input": 0.0015, "output": 0.002},
            "gpt-3.5-turbo-16k": {"input": 0.003, "output": 0.004},
            "gpt-4": {"input": 0.03, "output": 0.06},
            "gpt-4-turbo": {"input": 0.01, "output": 0.03},
            "gpt-4-32k": {"input": 0.06, "output": 0.12},
        }
    
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """Perform OpenAI chat completion."""
        import httpx
        
        start_time = time.time()
        model = request.model or self.default_model
        
        # Prepare messages
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        
        # Prepare request
        api_request = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
            "frequency_penalty": request.frequency_penalty,
            "presence_penalty": request.presence_penalty,
        }
        
        if request.stop_sequences:
            api_request["stop"] = request.stop_sequences
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=api_request,
                )
                
                if response.status_code != 200:
                    error_data = response.json()
                    raise LLMError(
                        f"OpenAI API error: {error_data.get('error', {}).get('message', 'Unknown error')}"
                    )
                
                data = response.json()
                
                # Extract response
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                
                processing_time = self._calculate_processing_time(start_time)
                
                # Calculate cost
                input_tokens = usage.get("prompt_tokens", 0)
                output_tokens = usage.get("completion_tokens", 0)
                total_tokens = usage.get("total_tokens", 0)
                cost_estimate = self.estimate_cost(input_tokens, output_tokens)
                
                return LLMResponse(
                    content=content,
                    raw_response=data,
                    model=model,
                    provider=self.provider,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=total_tokens,
                    processing_time=processing_time,
                    cost_estimate=cost_estimate,
                )
                
        except httpx.TimeoutException:
            raise LLMError(f"OpenAI API timeout after {self.timeout}s")
        except Exception as e:
            if isinstance(e, LLMError):
                raise
            raise LLMError(f"OpenAI API error: {str(e)}")
    
    async def count_tokens(self, text: str) -> int:
        """Count tokens using tiktoken."""
        try:
            import tiktoken
            
            # Get encoding for the default model
            encoding = tiktoken.encoding_for_model(self.default_model)
            return len(encoding.encode(text))
            
        except ImportError:
            # Fallback rough estimate: 4 chars per token
            return len(text) // 4
        except Exception:
            # Conservative fallback
            return len(text) // 3
    
    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost for OpenAI models."""
        model = self.default_model
        
        if model not in self.pricing:
            # Default to GPT-3.5 pricing if model unknown
            model = "gpt-3.5-turbo"
        
        pricing = self.pricing[model]
        input_cost = (input_tokens / 1000) * pricing["input"]
        output_cost = (output_tokens / 1000) * pricing["output"]
        
        return round(input_cost + output_cost, 6)


class GroqClient(OpenAIClient):
    """Groq client (OpenAI-compatible API, generous free tier).
    
    Groq exposes an OpenAI-compatible endpoint, so we reuse the OpenAI
    client and swap the base URL and model.
    """
    
    # Solid free-tier models for code review (in order of preference)
    PREFERRED_MODELS = [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ]
    
    def __init__(self, api_key: Optional[str] = None):
        # Skip OpenAIClient's __init__ (it checks for an OpenAI key/model);
        # initialize from the base class directly.
        BaseLLMClient.__init__(self, LLMProvider.GROQ, api_key)
        
        self.base_url = "https://api.groq.com/openai/v1"
        self.default_model = settings.LLM_MODEL if settings.LLM_MODEL else self.PREFERRED_MODELS[0]
        self.pricing = {}  # Free tier: no cost
        self.timeout = 120  # Reasoning models can take longer
    
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """Groq completion with reasoning-model tuning.
        
        gpt-oss reasoning models spend tokens on internal thinking, so we
        set reasoning_effort=low and ensure max_tokens is generous enough
        for the full JSON review output.
        """
        import httpx
        
        start_time = time.time()
        model = request.model or self.default_model
        
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        
        # For reasoning models on Groq we need enough room for internal
        # reasoning tokens (they don't count toward the visible output).
        api_request: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": max(request.max_tokens, 8000),
            "top_p": request.top_p,
        }
        
        # Pass reasoning_effort only for gpt-oss reasoning models
        if "gpt-oss" in model:
            api_request["reasoning_effort"] = "low"
        
        if request.stop_sequences:
            api_request["stop"] = request.stop_sequences
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=api_request,
                )
                
                if response.status_code != 200:
                    error_data = response.json()
                    raise LLMError(
                        f"Groq API error {response.status_code}: "
                        f"{error_data.get('error', {}).get('message', 'Unknown error')}"
                    )
                
                data = response.json()
                content = data["choices"][0]["message"]["content"] or ""
                usage = data.get("usage", {})
                
                processing_time = self._calculate_processing_time(start_time)
                input_tokens = usage.get("prompt_tokens", 0)
                output_tokens = usage.get("completion_tokens", 0)
                
                return LLMResponse(
                    content=content,
                    raw_response=data,
                    model=model,
                    provider=self.provider,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=usage.get("total_tokens", input_tokens + output_tokens),
                    processing_time=processing_time,
                    cost_estimate=0.0,
                )
                
        except httpx.TimeoutException:
            raise LLMError(f"Groq API timeout after {self.timeout}s")
        except Exception as e:
            if isinstance(e, LLMError):
                raise
            raise LLMError(f"Groq API error: {str(e)}")
    
    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Groq free tier costs nothing."""
        return 0.0


class AnthropicClient(BaseLLMClient):
    """Anthropic Claude client implementation."""
    
    def __init__(self, api_key: Optional[str] = None):
        super().__init__(LLMProvider.ANTHROPIC, api_key)
        self.base_url = "https://api.anthropic.com/v1"
        self.default_model = "claude-3-sonnet-20240229"
        
        # Claude pricing (per 1K tokens)
        self.pricing = {
            "claude-3-opus-20240229": {"input": 0.015, "output": 0.075},
            "claude-3-sonnet-20240229": {"input": 0.003, "output": 0.015},
            "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125},
            "claude-2.1": {"input": 0.008, "output": 0.024},
            "claude-2.0": {"input": 0.008, "output": 0.024},
            "claude-instant-1.2": {"input": 0.0008, "output": 0.0024},
        }
    
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """Perform Anthropic Claude completion."""
        import httpx
        
        start_time = time.time()
        model = request.model or self.default_model
        
        # Prepare messages for Anthropic format
        messages = [{"role": "user", "content": request.prompt}]
        
        # Prepare request
        api_request = {
            "model": model,
            "messages": messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "top_p": request.top_p,
            "system": request.system_prompt,
        }
        
        if request.stop_sequences:
            api_request["stop_sequences"] = request.stop_sequences
        
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/messages",
                    headers=headers,
                    json=api_request,
                )
                
                if response.status_code != 200:
                    error_data = response.json()
                    raise LLMError(
                        f"Anthropic API error: {error_data.get('error', {}).get('message', 'Unknown error')}"
                    )
                
                data = response.json()
                
                # Extract response
                content = data["content"][0]["text"]
                usage = data.get("usage", {})
                
                processing_time = self._calculate_processing_time(start_time)
                
                # Calculate cost
                input_tokens = usage.get("input_tokens", 0)
                output_tokens = usage.get("output_tokens", 0)
                cost_estimate = self.estimate_cost(input_tokens, output_tokens)
                
                return LLMResponse(
                    content=content,
                    raw_response=data,
                    model=model,
                    provider=self.provider,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=input_tokens + output_tokens,
                    processing_time=processing_time,
                    cost_estimate=cost_estimate,
                )
                
        except httpx.TimeoutException:
            raise LLMError(f"Anthropic API timeout after {self.timeout}s")
        except Exception as e:
            if isinstance(e, LLMError):
                raise
            raise LLMError(f"Anthropic API error: {str(e)}")
    
    async def count_tokens(self, text: str) -> int:
        """Count tokens for Claude."""
        # Rough estimate: Claude uses different tokenization than OpenAI
        # This is an approximation - for production, use Anthropic's tokenizer
        return len(text) // 3
    
    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost for Claude models."""
        model = self.default_model
        
        if model not in self.pricing:
            # Default to Claude Sonnet pricing
            model = "claude-3-sonnet-20240229"
        
        pricing = self.pricing[model]
        input_cost = (input_tokens / 1000) * pricing["input"]
        output_cost = (output_tokens / 1000) * pricing["output"]
        
        return round(input_cost + output_cost, 6)


class LocalLLMClient(BaseLLMClient):
    """Local LLM client (for testing/development)."""
    
    def __init__(self):
        super().__init__(LLMProvider.LOCAL)
        self.default_model = "local-llm"
    
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """Simulate local LLM completion for testing."""
        start_time = time.time()
        
        # Simulate processing time
        await asyncio.sleep(0.5)
        
        # Generate a mock response based on the prompt
        # In a real implementation, this would call a local LLM
        mock_response = self._generate_mock_response(request.prompt)
        
        processing_time = self._calculate_processing_time(start_time)
        
        # Estimate tokens (rough approximation)
        input_tokens = len(request.prompt) // 3
        output_tokens = len(mock_response) // 3
        
        return LLMResponse(
            content=mock_response,
            raw_response={"mock": True, "model": "local"},
            model=self.default_model,
            provider=self.provider,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            processing_time=processing_time,
            cost_estimate=0.0,  # Local is free
        )
    
    def _generate_mock_response(self, prompt: str) -> str:
        """Generate a mock AI response for testing (matches parser schema)."""
        # Simple keyword-based mock responses
        prompt_lower = prompt.lower()
        
        if any(keyword in prompt_lower for keyword in ["sql", "injection"]):
            return """{
  "issues": [
    {
      "title": "SQL Injection Risk",
      "severity": "high",
      "category": "security",
      "file_path": "app/database.py",
      "line_start": 42,
      "line_end": 42,
      "description": "User input directly concatenated into SQL query string.",
      "suggestion": "Use parameterized queries or prepared statements.",
      "confidence": 0.95,
      "rule_id": "ai-sql-injection",
      "references": ["https://owasp.org/www-community/attacks/SQL_Injection"]
    }
  ],
  "summary": {
    "overall_assessment": "Potential SQL injection vulnerability detected in database layer.",
    "security_risks": "High-risk SQL injection via string concatenation.",
    "performance_impact": "None identified.",
    "maintainability": "Acceptable.",
    "suggested_actions": ["Replace string concatenation with parameterized queries"],
    "estimated_time_to_fix": 30
  },
  "positive_feedback": ["Repository layer is well organized"]
}"""
        
        elif any(keyword in prompt_lower for keyword in ["password", "secret"]):
            return """{
  "issues": [
    {
      "title": "Hardcoded Password",
      "severity": "high",
      "category": "security",
      "file_path": "app/config.py",
      "line_start": 15,
      "line_end": 15,
      "description": "Password appears to be hardcoded in source code.",
      "suggestion": "Move credentials to environment variables or secret manager.",
      "confidence": 0.9,
      "rule_id": "ai-hardcoded-secret",
      "references": []
    }
  ],
  "summary": {
    "overall_assessment": "Hardcoded credentials detected in configuration.",
    "security_risks": "Hardcoded secret may leak into version control.",
    "performance_impact": "None identified.",
    "maintainability": "Acceptable.",
    "suggested_actions": ["Move credentials to environment variables"],
    "estimated_time_to_fix": 15
  },
  "positive_feedback": ["Configuration is centralized"]
}"""
        
        else:
            return """{
  "issues": [
    {
      "title": "Missing Docstring",
      "severity": "low",
      "category": "documentation",
      "file_path": "app/utils.py",
      "line_start": 28,
      "line_end": 28,
      "description": "Function lacks documentation string.",
      "suggestion": "Add a docstring describing the function's purpose and parameters.",
      "confidence": 0.8,
      "rule_id": "ai-missing-docstring",
      "references": []
    }
  ],
  "summary": {
    "overall_assessment": "Code review completed. No critical issues found.",
    "security_risks": "No security issues identified.",
    "performance_impact": "No performance concerns.",
    "maintainability": "Good overall structure.",
    "suggested_actions": ["Add docstrings to public functions"],
    "estimated_time_to_fix": 10
  },
  "positive_feedback": ["Clean, readable implementation"]
}"""
    
    async def count_tokens(self, text: str) -> int:
        """Estimate token count for local LLM."""
        return len(text) // 3
    
    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Local LLM has no cost."""
        return 0.0


class LLMClientFactory:
    """Factory for creating LLM clients."""
    
    @staticmethod
    def create_client(provider: Optional[str] = None) -> BaseLLMClient:
        """Create an LLM client for the specified provider."""
        provider_str = provider or settings.LLM_PROVIDER
        
        try:
            provider_enum = LLMProvider(provider_str.lower())
        except ValueError:
            raise LLMError(f"Unsupported LLM provider: {provider_str}")
        
        if provider_enum == LLMProvider.OPENAI:
            return OpenAIClient()
        elif provider_enum == LLMProvider.ANTHROPIC:
            return AnthropicClient()
        elif provider_enum == LLMProvider.GROQ:
            return GroqClient()
        elif provider_enum == LLMProvider.LOCAL:
            return LocalLLMClient()
        elif provider_enum == LLMProvider.AZURE_OPENAI:
            # Azure OpenAI would be implemented here
            raise LLMError("Azure OpenAI not yet implemented")
        else:
            raise LLMError(f"LLM provider not implemented: {provider_enum}")
    
    @staticmethod
    def get_available_providers() -> List[str]:
        """Get list of available LLM providers."""
        return [provider.value for provider in LLMProvider]