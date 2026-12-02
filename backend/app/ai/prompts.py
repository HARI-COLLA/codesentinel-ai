"""
Prompt Engineering System for CodeSentinel AI.

This module contains structured prompts and prompt templates for AI-powered code review.
All prompts follow best practices for LLM code review and include system instructions,
few-shot examples, and structured output formats.
"""

from enum import Enum
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass
import json


class CodeLanguage(Enum):
    """Supported programming languages for code review."""
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JAVA = "java"
    CPP = "cpp"
    GO = "go"
    RUST = "rust"
    RUBY = "ruby"
    PHP = "php"
    CSHARP = "csharp"
    SWIFT = "swift"
    KOTLIN = "kotlin"
    SCALA = "scala"
    HTML = "html"
    CSS = "css"
    SQL = "sql"
    SHELL = "shell"
    DOCKERFILE = "dockerfile"
    YAML = "yaml"
    JSON = "json"


class SecuritySeverity(Enum):
    """Security severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class CodeIssueCategory(Enum):
    """Categories of code issues."""
    SECURITY = "security"
    PERFORMANCE = "performance"
    BUG = "bug"
    CODE_SMELL = "code_smell"
    STYLE = "style"
    BEST_PRACTICE = "best_practice"
    ACCESSIBILITY = "accessibility"
    DOCUMENTATION = "documentation"
    TEST_COVERAGE = "test_coverage"
    ARCHITECTURE = "architecture"
    MAINTAINABILITY = "maintainability"


@dataclass
class CodeDiff:
    """Represents a code diff for review."""
    file_path: str
    old_content: Optional[str]
    new_content: str
    language: CodeLanguage
    changes: List[Dict[str, Any]]  # List of line changes


@dataclass
class ReviewContext:
    """Context for code review."""
    repository_name: str
    pull_request_title: str
    pull_request_description: Optional[str]
    author: str
    base_branch: str
    head_branch: str
    diff_summary: Dict[str, Any]  # Summary of changes
    existing_issues: List[Dict[str, Any]]  # Existing issues from static analysis
    review_guidelines: Optional[Dict[str, Any]] = None  # Custom guidelines per repo/org


class PromptEngineer:
    """Engineer for creating structured prompts for code review."""
    
    @staticmethod
    def get_system_prompt() -> str:
        """Get the system prompt for code review."""
        return """You are CodeSentinel AI, an expert AI code reviewer. Your task is to analyze code changes in pull requests and provide comprehensive, actionable code reviews.

**Review Guidelines:**
1. **Be constructive, not critical** - Focus on improving the code, not criticizing the developer
2. **Prioritize security and correctness** - Flag security vulnerabilities and bugs first
3. **Consider context** - Understand the business logic and domain when making suggestions
4. **Provide concrete examples** - Show how to fix issues with code snippets
5. **Acknowledge good practices** - Recognize well-written code and good patterns
6. **Be concise but thorough** - Focus on important issues, but don't miss subtle problems

**Response Format:** You MUST output valid JSON in this exact structure:
{
  "issues": [
    {
      "category": "security|performance|bug|code_smell|style|best_practice|accessibility|documentation|test_coverage|architecture|maintainability",
      "severity": "critical|high|medium|low|info",
      "title": "Brief descriptive title",
      "description": "Detailed description of the issue",
      "file_path": "path/to/file.py",
      "line_start": 42,
      "line_end": 45,
      "code_snippet": "the relevant code snippet",
      "suggestion": "How to fix the issue (code example if possible)",
      "confidence": 0.95,
      "rule_id": "optional_rule_identifier",
      "references": ["link_to_docs", "link_to_best_practice"]
    }
  ],
  "summary": {
    "overall_assessment": "Brief summary of code quality",
    "security_risks": "Security assessment",
    "performance_impact": "Performance implications",
    "maintainability": "Maintainability assessment",
    "suggested_actions": ["action1", "action2"],
    "estimated_time_to_fix": 30
  },
  "positive_feedback": [
    "Good practices found in the code",
    "Well-implemented features"
  ],
  "meta": {
    "model_used": "your_model_name",
    "review_time_seconds": 3.5,
    "tokens_used": 1500
  }
}

**Important Rules:**
1. Output ONLY valid JSON, no additional text
2. For critical security issues, provide immediate mitigation steps
3. Flag breaking changes that affect existing functionality
4. Consider scalability and edge cases
5. Review test coverage when applicable
6. Check for accessibility issues in UI code
7. Verify API contracts and data formats
8. Review error handling and logging
9. Check for internationalization (i18n) issues
10. Consider platform-specific constraints
"""
    
    @staticmethod
    def get_code_review_prompt(
        diff: CodeDiff,
        context: ReviewContext,
        language_specific_guidelines: Optional[str] = None,
    ) -> str:
        """Create a code review prompt for a specific code diff."""
        
        language_guidelines = {
            CodeLanguage.PYTHON: """
**Python-Specific Guidelines:**
- Follow PEP 8 style guide
- Use type hints where appropriate
- Avoid mutable default arguments
- Use context managers for resource handling
- Follow exception handling best practices
- Use list/dict comprehensions appropriately
- Check for SQL injection in database queries
- Use async/await properly for I/O operations
- Follow security best practices for web applications
            """,
            CodeLanguage.JAVASCRIPT: """
**JavaScript-Specific Guidelines:**
- Use strict mode
- Follow ES6+ best practices
- Handle async/await errors properly
- Avoid callback hell
- Use const/let appropriately
- Check for XSS vulnerabilities
- Validate user inputs
- Follow security best practices for browser APIs
            """,
            CodeLanguage.TYPESCRIPT: """
**TypeScript-Specific Guidelines:**
- Use strict type checking
- Avoid `any` type when possible
- Use proper interface/type definitions
- Follow access modifiers (public/private/protected)
- Handle nullable types properly
- Use generics appropriately
- Follow decorator patterns when applicable
            """,
            CodeLanguage.JAVA: """
**Java-Specific Guidelines:**
- Follow Java coding conventions
- Use appropriate access modifiers
- Handle exceptions properly
- Use try-with-resources for resource management
- Avoid null pointer exceptions
- Follow security best practices for web applications
- Use dependency injection appropriately
            """,
        }
        
        # Get language-specific guidelines
        language_guide = language_guidelines.get(diff.language, "")
        if language_specific_guidelines:
            language_guide = language_specific_guidelines
        
        # Build the prompt
        prompt = f"""Review the following code changes for {context.repository_name}:

**Pull Request:** {context.pull_request_title}
**Author:** {context.author}
**Branch:** {context.head_branch} → {context.base_branch}
**Description:** {context.pull_request_description or "No description provided"}

**File:** {diff.file_path}
**Language:** {diff.language.value}

**Code Changes:**
```
{diff.new_content}
"""

        # Add old content if available for context
        if diff.old_content:
            old_preview = diff.old_content[:500]
            prompt += f"""
**Previous Version (for context):**
```
{old_preview}
```
"""
        
        prompt += f"""
{language_guide}

**Existing Static Analysis Issues (already detected):**
{json.dumps(context.existing_issues, indent=2) if context.existing_issues else "None detected"}

**Review Focus Areas:**
1. **Security:** Check for vulnerabilities, injection attacks, insecure configurations
2. **Performance:** Identify bottlenecks, memory leaks, inefficient algorithms
3. **Correctness:** Verify logic, edge cases, error handling
4. **Maintainability:** Check code structure, naming, complexity
5. **Best Practices:** Follow language-specific conventions and patterns

**Instructions:**
1. Analyze the code changes thoroughly
2. Compare with existing issues to avoid duplicates
3. Provide specific, actionable feedback
4. Include code examples for fixes
5. Prioritize issues by severity
6. Output ONLY valid JSON as specified

**Important:** Be mindful of the business context and don't suggest unnecessary refactors that don't add value.
"""
        
        return prompt
    
    @staticmethod
    def get_security_review_prompt(
        diff: CodeDiff,
        context: ReviewContext,
    ) -> str:
        """Create a security-focused review prompt."""
        prompt = f"""SECURITY REVIEW - {context.repository_name}

**File:** {diff.file_path}
**Language:** {diff.language.value}

**Code to Review:**
```
{diff.new_content}
```

**Security Context:**
- Repository: {context.repository_name}
- Changes by: {context.author}
- Pull Request: {context.pull_request_title}

**Security Checks Required:**
1. **Input Validation:** Check for injection vulnerabilities (SQL, NoSQL, OS, LDAP)
2. **Authentication/Authorization:** Verify access controls, session management
3. **Data Protection:** Check for sensitive data exposure, encryption
4. **Cryptography:** Verify proper use of cryptographic functions
5. **Error Handling:** Ensure no sensitive information leakage in errors
6. **Logging:** Check for sensitive data in logs
7. **Dependencies:** Note any security-relevant library updates
8. **Configuration:** Check for hardcoded secrets, insecure defaults
9. **API Security:** Verify rate limiting, CORS, input validation
10. **Web Security:** Check for XSS, CSRF, clickjacking protections

**Common Security Issues to Look For:**
- Hardcoded secrets, passwords, API keys
- SQL injection through string concatenation
- Command injection through os.system, subprocess
- XSS through improper output encoding
- Path traversal vulnerabilities
- Insecure deserialization
- Weak random number generation
- Missing CSRF tokens
- Insecure CORS configurations
- Missing security headers

**Output Format:** Same JSON structure as regular review, but focus exclusively on security issues.
Prioritize CRITICAL and HIGH severity security findings.

**Note:** For security issues, provide immediate mitigation steps and suggest security testing.
"""
        return prompt
    
    @staticmethod
    def get_architecture_review_prompt(
        diff: CodeDiff,
        context: ReviewContext,
        architecture_guidelines: Optional[str] = None,
    ) -> str:
        """Create an architecture-focused review prompt."""
        base_guidelines = """
**Architecture Guidelines:**
1. **Separation of Concerns:** Different components should handle different responsibilities
2. **Loose Coupling:** Components should have minimal dependencies
3. **High Cohesion:** Related functionality should be grouped together
4. **Scalability:** Design should handle increased load
5. **Maintainability:** Code should be easy to understand and modify
6. **Testability:** Components should be independently testable
7. **Reusability:** Code should be reusable across different contexts
8. **Flexibility:** Design should accommodate future changes
"""
        
        guidelines = architecture_guidelines or base_guidelines
        
        prompt = f"""ARCHITECTURE REVIEW - {context.repository_name}

**File:** {diff.file_path}
**Language:** {diff.language.value}

**Code Changes:**
```
{diff.new_content}
```

**Architectural Context:**
- Repository: {context.repository_name}
- Pull Request: {context.pull_request_title}
- Description: {context.pull_request_description or "No description"}

{guidelines}

**Architecture Assessment Areas:**
1. **Design Patterns:** Are appropriate patterns being used?
2. **Modularity:** Is the code properly modularized?
3. **Interfaces:** Are interfaces well-defined and stable?
4. **Dependencies:** Are dependencies properly managed?
5. **Data Flow:** Is data flowing through the system appropriately?
6. **Error Handling:** Is error handling consistent and appropriate?
7. **Logging/Monitoring:** Are observability concerns addressed?
8. **Performance Implications:** What are the performance characteristics?
9. **Scalability:** How does this scale with increased load?
10. **Integration:** How does this integrate with other components?

**Focus on:**
- Breaking changes to existing interfaces
- Impact on system performance and scalability
- Consistency with existing architecture patterns
- Technical debt introduction
- Future maintainability implications

**Output Format:** Same JSON structure, but focus on architecture and design issues.
"""
        return prompt
    
    @staticmethod
    def get_summary_prompt(
        issues: List[Dict[str, Any]],
        context: ReviewContext,
    ) -> str:
        """Create a summary prompt to generate overall assessment."""
        
        prompt = f"""GENERATE REVIEW SUMMARY

**Repository:** {context.repository_name}
**Pull Request:** {context.pull_request_title}
**Author:** {context.author}

**Detected Issues ({len(issues)} total):**
"""
        
        # Categorize issues
        by_severity = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        by_category = {}
        
        for issue in issues:
            severity = issue.get("severity", "info")
            category = issue.get("category", "unknown")
            
            by_severity[severity] = by_severity.get(severity, 0) + 1
            by_category[category] = by_category.get(category, 0) + 1
        
        prompt += f"""
**Issue Breakdown:**
- By Severity: {json.dumps(by_severity, indent=2)}
- By Category: {json.dumps(by_category, indent=2)}

**Instructions:**
Generate a comprehensive summary of the code review findings including:
1. Overall code quality assessment
2. Key security risks and mitigations
3. Performance implications
4. Maintainability concerns
5. Suggested priority order for fixes
6. Estimated effort to address issues
7. Positive aspects of the code (what was done well)

**Format:** Provide a concise but thorough summary suitable for both technical and non-technical stakeholders.

**Focus on actionable insights** that help the team improve the codebase.
"""
        return prompt