"""End-to-end test of the AI analysis pipeline using the live Groq LLM."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


VULNERABLE_CODE = '''import os
import sqlite3


def get_user(conn, user_id):
    query = "SELECT * FROM users WHERE id = " + str(user_id)
    conn.execute(query)


def login(username, password):
    stored = os.environ.get("APP_PASSWORD", "admin123")
    if password == stored:
        return {"token": "hardcoded-token-abc123"}
    return None


def load_data(path):
    import pickle
    with open(path, "rb") as f:
        return pickle.load(f)
'''


async def main() -> None:
    from app.ai.analysis_pipeline import AIAnalysisPipeline
    
    pr = SimpleNamespace(
        title="Add user lookup and login",
        description="Adds user query and login helpers.",
        author="malla",
        base_branch="main",
        head_branch="feature/users",
    )
    
    files = [{
        "filename": "app/db/users.py",
        "content": VULNERABLE_CODE,
        "patch": "",
        "status": "modified",
        "additions": 20,
        "deletions": 0,
        "changes": 20,
    }]
    
    print("Running live Groq review...\n")
    pipeline = AIAnalysisPipeline(llm_provider="groq")
    result = await pipeline.analyze(
        repository_name="acme/api-server",
        pull_request=pr,
        file_contents=files,
        static_findings=[],
        review_type="comprehensive",
    )
    
    print(f"Model:          {result['meta']['model']}")
    print(f"Files reviewed: {result['meta']['files_reviewed']}")
    print(f"Tokens:         {result['meta']['total_tokens']}")
    print(f"Cost:           ${result['meta']['cost_estimate']}")
    print(f"Quality score:  {result['metrics']['quality_score']}")
    print(f"Risk level:     {result['metrics']['risk_level']}")
    print(f"Findings:       {len(result['findings'])}\n")
    
    for f in result["findings"]:
        print(f"  [{f['severity'].upper():14}] {f['title']}")
        print(f"  {' ':14} {f['file_path']}:{f['line_number']} ({f['category']}, conf {f['confidence']})")
        fix = (f.get('suggested_fix') or '')[:100]
        if fix:
            print(f"  {' ':14} fix: {fix}")
        print()
    
    assert result["findings"], "Expected the LLM to find issues in vulnerable code"
    security = [f for f in result["findings"] if f["category"] == "security"]
    assert security, "Expected security findings in vulnerable code"
    
    print("✅ LIVE GROQ PIPELINE TEST PASSED")


if __name__ == "__main__":
    asyncio.run(main())
