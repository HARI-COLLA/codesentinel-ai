"""AI engineering module for CodeSentinel AI.

Public exports for the Week 4 AI stack:
- LLMClientFactory / LLMRequest / LLMResponse: provider abstraction
- PromptEngineer: structured review prompts
- ResponseParser: LLM response parsing, validation, normalization
- AIAnalysisPipeline: combined static + AI analysis
- AIReviewService: AI review persistence and reporting
"""

from app.ai.llm_client import (
    LLMClientFactory,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    OpenAIClient,
    AnthropicClient,
    GroqClient,
    LocalLLMClient,
)
from app.ai.prompts import PromptEngineer, CodeDiff, ReviewContext, CodeLanguage
from app.ai.response_parser import ResponseParser
from app.ai.analysis_pipeline import AIAnalysisPipeline, detect_language

__all__ = [
    "LLMClientFactory",
    "LLMProvider",
    "LLMRequest",
    "LLMResponse",
    "OpenAIClient",
    "AnthropicClient",
    "GroqClient",
    "LocalLLMClient",
    "PromptEngineer",
    "CodeDiff",
    "ReviewContext",
    "CodeLanguage",
    "ResponseParser",
    "AIAnalysisPipeline",
    "detect_language",
]
