"""
Smoke test for the Week 4 AI analysis pipeline.

Runs AIAnalysisPipeline end-to-end with the local mock LLM provider,
verifying: diff building, prompt generation, response parsing,
static-dedup, and finding normalization.
"""

import asyncio
import sys
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main() -> None:
    from app.ai.analysis_pipeline import AIAnalysisPipeline, detect_language
    from app.ai.prompts import CodeLanguage
    
    # 1. Language detection
    assert detect_language("app/api/auth.py") == CodeLanguage.PYTHON
    assert detect_language("src/components/Login.tsx") == CodeLanguage.TYPESCRIPT
    assert detect_language("Dockerfile") == CodeLanguage.DOCKERFILE
    assert detect_language("logo.png") is None
    print("✅ Language detection OK")
    
    # 2. Build fake PR context
    pull_request = SimpleNamespace(
        title="Add user login endpoint",
        description="Implements JWT login for the API.",
        author="malla",
        base_branch="main",
        head_branch="feature/login",
    )
    
    file_contents = [
        {
            "filename": "app/api/auth.py",
            "content": (
                "import os\n"
                "import jwt\n\n"
                "def login(username, password):\n"
                "    query = f\"SELECT * FROM users WHERE name = '{username}'\"\n"
                "    token = jwt.encode({'user': username}, os.environ['SECRET'])\n"
                "    return {'token': token, 'query': query}\n"
            ),
            "patch": "@@ -1,6 +1,8 @@",
            "status": "modified",
            "additions": 8,
            "deletions": 1,
            "changes": 9,
        },
    ]
    
    # A static finding that the AI finding should duplicate (same file/line/category)
    static_findings = [
        {
            "file_path": "app/api/auth.py",
            "line_number": 5,
            "end_line": 5,
            "severity": "high",
            "category": "security",
            "title": "SQL injection via f-string",
            "description": "User input concatenated into SQL.",
            "suggested_fix": "Use parameterized queries.",
            "source": "static_analysis",
            "confidence": 1.0,
            "fingerprint": "static_123",
        },
    ]
    
    # 3. Run the pipeline with the local mock LLM
    pipeline = AIAnalysisPipeline(llm_provider="local")
    result = await pipeline.analyze(
        repository_name="acme/api-server",
        pull_request=pull_request,
        file_contents=file_contents,
        static_findings=static_findings,
        review_type="comprehensive",
    )
    
    # 4. Verify structure
    assert "findings" in result, "missing findings"
    assert "summary" in result, "missing summary"
    assert "metrics" in result, "missing metrics"
    assert result["meta"]["files_reviewed"] == 1
    
    for f in result["findings"]:
        assert f["source"] == "ai_analysis"
        assert f["severity"] in ("critical", "high", "medium", "low", "informational")
        assert 0 < f["confidence"] <= 1
        assert f["file_path"], "finding must have a file path"
        assert f["fingerprint"].startswith("ai_"), f"bad fingerprint: {f['fingerprint']}"
        assert f["line_number"] >= 1
    
    print(f"✅ Pipeline produced {len(result['findings'])} AI findings")
    print(f"   Model: {result['meta']['model']}")
    print(f"   Summary: {result['summary'].get('overall_assessment', '')[:80]}")
    
    # 5. Dedup check: no AI finding on same file+category+~same line as the static one
    for f in result["findings"]:
        if f["file_path"] == "app/api/auth.py" and f["category"] == "security":
            assert abs(f["line_number"] - 5) > 3, "AI finding duplicated the static finding"
    print("✅ Static dedup OK")
    
    # 6. Metrics sanity
    metrics = result["metrics"]
    assert 0 <= metrics["quality_score"] <= 100
    assert metrics["risk_level"] in ("critical", "high", "medium", "low")
    print(f"✅ Metrics OK (quality={metrics['quality_score']}, risk={metrics['risk_level']})")
    
    print("\n🎉 ALL AI PIPELINE SMOKE TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
