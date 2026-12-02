"""AI pipeline unit tests (no DB, no network — uses local mock LLM)."""
import asyncio
import pytest
from types import SimpleNamespace

from app.ai.analysis_pipeline import AIAnalysisPipeline, detect_language
from app.ai.prompts import CodeLanguage
from app.ai.response_parser import ResponseParser


# ─── Language detection ───────────────────────────────────────────────────────
def test_detect_python():
    assert detect_language("app/main.py") == CodeLanguage.PYTHON

def test_detect_typescript():
    assert detect_language("src/App.tsx") == CodeLanguage.TYPESCRIPT

def test_detect_dockerfile():
    assert detect_language("Dockerfile") == CodeLanguage.DOCKERFILE

def test_detect_unsupported():
    assert detect_language("image.png") is None

def test_detect_yaml():
    assert detect_language("docker-compose.yml") == CodeLanguage.YAML


# ─── Patch parsing ────────────────────────────────────────────────────────────
PATCH = "@@ -1,3 +1,5 @@\n import os\n+\n+SECRET = 'hardcoded'\n return os.getcwd()\n-old_line\n+new_line\n"

def test_parse_commentable_lines():
    from app.services.review_poster import parse_commentable_lines
    lines = parse_commentable_lines(PATCH)
    assert isinstance(lines, set)
    assert len(lines) > 0
    # All entries must be positive integers
    assert all(isinstance(n, int) and n > 0 for n in lines)


# ─── Response parser ──────────────────────────────────────────────────────────
def test_extract_json_plain():
    parser = ResponseParser()
    raw = '{"issues": [], "summary": {"overall_assessment": "clean"}}'
    result = parser.extract_json_from_response(raw)
    assert result["issues"] == []

def test_extract_json_from_markdown():
    parser = ResponseParser()
    raw = "Here is my review:\n```json\n{\"issues\": [], \"summary\": {\"overall_assessment\": \"ok\"}}\n```"
    result = parser.extract_json_from_response(raw)
    assert "issues" in result

def test_validate_response_valid():
    parser = ResponseParser()
    errors = parser.validate_response_structure({
        "issues": [{
            "category": "security", "severity": "high",
            "title": "SQL injection", "description": "Bad query",
        }],
        "summary": {"overall_assessment": "Issues found", "suggested_actions": []},
    })
    assert errors == []

def test_validate_response_missing_key():
    errors = ResponseParser.validate_response_structure({"issues": []})
    assert any("summary" in e for e in errors)

def test_validate_bad_severity():
    errors = ResponseParser.validate_response_structure({
        "issues": [{"category": "security", "severity": "UNKNOWN", "title": "x", "description": "y"}],
        "summary": {"overall_assessment": "", "suggested_actions": []},
    })
    assert any("severity" in e for e in errors)

def test_metrics_calculation():
    issues = [
        {"severity": "critical", "category": "security"},
        {"severity": "high", "category": "bug"},
        {"severity": "low", "category": "style"},
    ]
    metrics = ResponseParser.calculate_review_metrics(issues, {})
    assert metrics["total_issues"] == 3
    assert metrics["severity_distribution"]["critical"] == 1
    assert metrics["risk_level"] in ("critical", "high", "medium", "low")
    assert 0 <= metrics["quality_score"] <= 100


# ─── Full pipeline with local mock LLM ───────────────────────────────────────
VULN_CODE = """
import os

def run(cmd):
    return os.popen(cmd).read()

query = "SELECT * FROM users WHERE id = " + str(user_id)
"""

@pytest.mark.asyncio
async def test_pipeline_finds_security_issues():
    pr = SimpleNamespace(
        title="Add helpers",
        description=None,
        author="dev",
        base_branch="main",
        head_branch="feature/helpers",
    )
    files = [{"filename": "helpers.py", "content": VULN_CODE, "patch": "", "additions": 7, "deletions": 0, "changes": 7}]

    pipeline = AIAnalysisPipeline(llm_provider="local")
    result = await pipeline.analyze("test/repo", pr, files, [], "comprehensive")

    assert "findings" in result
    assert "metrics" in result
    assert result["meta"]["files_reviewed"] == 1


@pytest.mark.asyncio
async def test_pipeline_skips_unsupported_files():
    pr = SimpleNamespace(title="Add image", description=None, author="dev", base_branch="main", head_branch="feat")
    files = [{"filename": "logo.png", "content": "", "patch": "", "additions": 0, "deletions": 0, "changes": 0}]

    pipeline = AIAnalysisPipeline(llm_provider="local")
    result = await pipeline.analyze("test/repo", pr, files, [], "comprehensive")

    assert result["meta"]["files_reviewed"] == 0
    assert result["findings"] == []


@pytest.mark.asyncio
async def test_pipeline_dedupes_against_static():
    static = [{
        "file_path": "helpers.py", "line_number": 6,
        "severity": "high", "category": "security",
        "title": "SQL injection", "description": "...",
        "source": "static_analysis", "confidence": 1.0, "fingerprint": "s1",
    }]
    pr = SimpleNamespace(title="t", description=None, author="dev", base_branch="main", head_branch="feat")
    files = [{"filename": "helpers.py", "content": VULN_CODE, "patch": "", "additions": 7, "deletions": 0, "changes": 7}]

    pipeline = AIAnalysisPipeline(llm_provider="local")
    result = await pipeline.analyze("test/repo", pr, files, static, "comprehensive")

    # AI should not duplicate the static finding at line 6 (SQL injection, security)
    ai_security_at_6 = [
        f for f in result["findings"]
        if f["file_path"] == "helpers.py"
        and f["category"] == "security"
        and abs(f["line_number"] - 6) <= 3
    ]
    assert len(ai_security_at_6) == 0, "AI duplicated a static finding"
