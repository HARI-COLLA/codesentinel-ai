# Static Analysis Engine Architecture

## Overview

The Static Analysis Engine is a core component of CodeSentinel AI that performs automated code analysis using industry-standard tools. It integrates Semgrep, Bandit, and Ruff to provide comprehensive security, quality, and style analysis for Python code.

## Architecture Diagram

```mermaid
graph TB
    subgraph "Analysis Orchestration"
        AnalyzerService[Analyzer Service]
        DiffParser[Diff Parser]
        FindingDeduplicator[Finding Deduplicator]
        StatisticsCalculator[Statistics Calculator]
    end
    
    subgraph "Static Analyzers"
        Semgrep[Semgrep Analyzer]
        Bandit[Bandit Analyzer]
        Ruff[Ruff Analyzer]
    end
    
    subgraph "Input Sources"
        PullRequest[GitHub Pull Request]
        FileContent[File Content]
        DirectCode[Direct Code]
    end
    
    subgraph "Output"
        Findings[Code Findings]
        Statistics[Analysis Statistics]
        Reports[Summary Reports]
    end
    
    PullRequest --> AnalyzerService
    FileContent --> AnalyzerService
    DirectCode --> AnalyzerService
    
    AnalyzerService --> DiffParser
    AnalyzerService --> Semgrep
    AnalyzerService --> Bandit
    AnalyzerService --> Ruff
    
    Semgrep --> FindingDeduplicator
    Bandit --> FindingDeduplicator
    Ruff --> FindingDeduplicator
    
    FindingDeduplicator --> StatisticsCalculator
    StatisticsCalculator --> Findings
    StatisticsCalculator --> Statistics
    StatisticsCalculator --> Reports
```

## Component Details

### 1. Analyzer Service (`app/analyzers/analyzer_service.py`)
**Purpose**: Orchestrates analysis across multiple tools and files.

**Key Features:**
- Parallel execution of analyzers
- File filtering and preprocessing
- Findings deduplication
- Statistics generation
- Summary report creation

**Configuration:**
```python
{
    "semgrep": True,      # Enable Semgrep analysis
    "bandit": True,       # Enable Bandit analysis
    "ruff": True,         # Enable Ruff analysis
    "ruleset": "security", # Analyzer-specific configuration
    "timeout": 60,        # Analysis timeout in seconds
}
```

### 2. Semgrep Analyzer (`app/analyzers/semgrep.py`)
**Purpose**: Security-focused pattern matching and vulnerability detection.

**Capabilities:**
- **Security Vulnerabilities**: Injection attacks, XSS, SQLi, etc.
- **Best Practices**: Code quality and maintainability
- **Performance**: Inefficient patterns and anti-patterns

**Rulesets:**
- `security`: Security vulnerability detection
- `best-practices`: Code quality and maintainability
- `performance`: Performance optimization patterns

**Integration:**
- Uses Semgrep's rule registry
- Supports custom rule files
- JSON output parsing

### 3. Bandit Analyzer (`app/analyzers/bandit.py`)
**Purpose**: Python-specific security analysis.

**Capabilities:**
- **Hardcoded Secrets**: Passwords, API keys, tokens
- **Insecure Functions**: `eval()`, `exec()`, `pickle.loads()`
- **Crypto Issues**: Weak hashing, insecure randomness
- **Shell Injection**: Unsafe subprocess usage

**Profiles:**
- `security`: All security tests
- `basic`: Fundamental security checks
- `crypto`: Cryptography-related issues
- `injection`: Code injection vulnerabilities
- `hardcoded`: Hardcoded secret detection

### 4. Ruff Analyzer (`app/analyzers/ruff.py`)
**Purpose**: Code quality, style, and bug detection.

**Capabilities:**
- **Style Violations**: PEP 8 compliance
- **Bug Detection**: Common programming errors
- **Complexity**: Cyclomatic complexity analysis
- **Security**: Security-related linting rules

**Categories:**
- `all`: All available rules
- `security`: Security-focused rules
- `bug`: Bug detection rules
- `complexity`: Code complexity rules
- `performance`: Performance-related rules
- `style`: Style and formatting rules
- `maintainability`: Maintainability rules

### 5. Diff Parser (`app/utils/diff_parser.py`)
**Purpose**: Parses GitHub diff/patch content for context-aware analysis.

**Features:**
- Unified diff format parsing
- Changed line extraction
- Context-aware analysis
- File filtering by extension
- Diff complexity scoring

## Analysis Workflow

### Single File Analysis
```
1. Receive code content and file path
2. Create temporary file with code
3. Run analyzers in parallel:
   - Semgrep with security ruleset
   - Bandit with security profile
   - Ruff with style category
4. Parse and normalize results
5. Deduplicate findings
6. Generate statistics
7. Clean up temporary files
8. Return findings
```

### Multiple Files Analysis
```
1. Receive list of files with content
2. Create temporary directory
3. Write all files to directory
4. Run analyzers on directory:
   - Semgrep: Rule-based pattern matching
   - Bandit: Security scanning
   - Ruff: Linting and style checking
5. Combine and deduplicate findings
6. Calculate aggregate statistics
7. Clean up temporary directory
8. Return comprehensive results
```

### Pull Request Analysis
```
1. Receive GitHub PR file changes
2. Parse diff/patch content
3. Filter for relevant files (Python)
4. Extract code from patches
5. Run multi-file analysis
6. Generate PR-specific statistics
7. Create summary report
8. Return analysis results
```

## Finding Data Structure

### Core Fields
```python
{
    "file_path": "app/auth.py",           # Source file path
    "line_number": 42,                    # Line number (1-indexed)
    "end_line": 45,                       # End line for multi-line issues
    "severity": "high",                   # critical/high/medium/low/informational
    "category": "security",               # security/bug/performance/maintainability/style/reliability
    "title": "Potential SQL Injection",   # Concise title
    "description": "User input directly...", # Detailed description
    "suggested_fix": "Use parameterized...", # Suggested fix
    "source": "static_analysis",          # static_analysis/ai_analysis
    "confidence": 0.9,                    # Confidence score (0.0-1.0)
    "fingerprint": "semgrep:sql-inject...", # Unique identifier for deduplication
    "metadata": {                         # Tool-specific metadata
        "check_id": "python.sql-injection",
        "rule_url": "https://...",
        "cwe": ["CWE-89"],
        "fixable": True,
    }
}
```

### Severity Mapping
| Tool Severity | Our Severity | Description |
|---------------|--------------|-------------|
| Critical/Error | critical | Immediate security threat |
| High/Warning | high | Significant security issue |
| Medium/Info | medium | Moderate issue |
| Low/Style | low | Minor issue |
| Info/Hint | informational | Suggestion |

## Statistics and Reporting

### Generated Statistics
```python
{
    "total_files": 10,
    "files_with_findings": 7,
    "findings_count": 25,
    "analysis_time_seconds": 12.5,
    "findings_per_file": 2.5,
    "severity_distribution": {
        "critical": 2,
        "high": 5,
        "medium": 10,
        "low": 6,
        "informational": 2,
    },
    "category_distribution": {
        "security": 8,
        "bug": 5,
        "performance": 3,
        "maintainability": 6,
        "style": 3,
    },
    "source_distribution": {
        "static_analysis": 25,
        "ai_analysis": 0,
    }
}
```

### Summary Report
The analyzer service generates human-readable reports:
```
# Code Analysis Summary

## Statistics
- Files Analyzed: 10
- Files with Findings: 7
- Total Findings: 25
- Analysis Time: 12.5 seconds

## Severity Breakdown
- Critical: 2
- High: 5
- Medium: 10
- Low: 6
- Informational: 2

## Category Breakdown
- Security: 8
- Bug: 5
- Performance: 3
- Maintainability: 6
- Style: 3

## Top Findings
1. [CRITICAL] SQL Injection vulnerability
   - File: app/database.py:42
   - Category: Security
...
```

## Integration Points

### With GitHub Service
- Receives file changes from PR webhooks
- Fetches file content for analysis
- Returns findings for GitHub comment posting

### With Review Tasks
- Called by Celery workers during PR review
- Provides findings for database storage
- Supports background processing

### With AI Engine (Week 4)
- Static findings provide context for AI analysis
- AI can validate and expand on static findings
- Combined analysis provides comprehensive review

## Performance Considerations

### Parallel Execution
- Analyzers run concurrently using `asyncio`
- File processing in batches
- Timeout handling for long-running analysis

### Resource Management
- Temporary file cleanup
- Memory usage monitoring
- Process isolation

### Caching Strategy
- Rule caching for Semgrep
- Configuration caching
- Result caching for unchanged files

## Security Considerations

### Sandboxing
- Analysis runs in isolated processes
- No network access during analysis
- Resource limits on analysis time and memory

### Input Validation
- File size limits
- File type validation
- Malicious input detection

### Credential Safety
- No hardcoded credentials in analysis
- Secure temporary file handling
- Cleanup of analysis artifacts

## Configuration and Extensibility

### Analyzer Configuration
```python
# config.py
SEMGREP_TIMEOUT = 60
BANDIT_TIMEOUT = 30
RUFF_TIMEOUT = 30
ANALYSIS_CONFIG = {
    "default": {
        "semgrep": True,
        "bandit": True,
        "ruff": True,
    },
    "security_only": {
        "semgrep": True,
        "bandit": True,
        "ruff": False,
    },
    "style_only": {
        "semgrep": False,
        "bandit": False,
        "ruff": True,
    }
}
```

### Custom Rules
- Semgrep: Custom rule files in `.semgrep/`
- Bandit: Custom plugin development
- Ruff: Custom rule configuration

### Language Support
Currently supports:
- **Python**: Full support via all three analyzers

Planned support:
- **JavaScript/TypeScript**: ESLint integration
- **Java**: SpotBugs integration
- **Go**: GoSec integration
- **C/C++**: Clang-Tidy integration

## Testing Strategy

### Unit Tests
- Individual analyzer functionality
- Diff parser accuracy
- Finding normalization

### Integration Tests
- Complete analysis workflow
- Multiple file analysis
- Statistics calculation

### Performance Tests
- Large codebase analysis
- Concurrent analysis
- Memory and CPU usage

### Security Tests
- Malicious input handling
- Resource exhaustion prevention
- Data isolation verification

## Deployment Considerations

### Docker Configuration
```dockerfile
# Install analyzers
RUN pip install semgrep bandit ruff

# Verify installations
RUN semgrep --version && \
    bandit --version && \
    ruff --version
```

### System Requirements
- Python 3.8+
- 2GB+ RAM for large codebases
- Network access for rule updates
- Temporary storage for analysis

### Monitoring and Logging
- Analysis success/failure rates
- Performance metrics
- Error tracking
- Resource usage monitoring

## Troubleshooting

### Common Issues
1. **Missing Analyzer Dependencies**
   - Check installation with `--version` flags
   - Verify PATH environment variable
   - Reinstall with updated packages

2. **Analysis Timeouts**
   - Increase timeout configuration
   - Reduce batch size for large files
   - Implement incremental analysis

3. **Memory Issues**
   - Implement file size limits
   - Use streaming analysis for large files
   - Monitor and kill runaway processes

4. **False Positives**
   - Tune analyzer configurations
   - Implement custom rule exceptions
   - Use confidence scoring for filtering

### Debug Mode
Enable debug logging for detailed analysis information:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## Future Enhancements

### Planned Features
1. **Custom Rule Engine**: User-defined analysis rules
2. **Incremental Analysis**: Only analyze changed code
3. **Multi-language Support**: Expand beyond Python
4. **Real-time Analysis**: IDE integration
5. **Historical Analysis**: Trend analysis over time
6. **Team-specific Rules**: Organization-level configurations

### Performance Optimizations
1. **Rule Caching**: Cache compiled rules
2. **Parallel Processing**: Distributed analysis
3. **Incremental Updates**: Only update changed rules
4. **Result Caching**: Cache analysis results

### Integration Enhancements
1. **CI/CD Integration**: GitHub Actions, Jenkins
2. **IDE Plugins**: VS Code, PyCharm
3. **API Extensions**: REST API for custom analysis
4. **Webhook Support**: Real-time analysis triggers

---

*This architecture provides a robust, extensible foundation for static code analysis that integrates seamlessly with the CodeSentinel AI platform.*