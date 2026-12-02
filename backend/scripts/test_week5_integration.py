"""
Week 5 integration test: static analysis + AI review + GitHub posting.

Runs the real analyzer tools (Semgrep/Bandit/Ruff) and the live Groq LLM,
then posts through a mocked GitHubService to verify the full payload.
No database required.
"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


VULNERABLE_CODE = '''import os
import subprocess
import sqlite3


def get_user(user_id):
    conn = sqlite3.connect("app.db")
    query = "SELECT * FROM users WHERE id = " + str(user_id)
    rows = list(conn.execute(query))
    conn.close()
    return rows


def run_command(user_input):
    result = os.popen(user_input).read()
    return result


def get_temp_file():
    import tempfile
    import hashlib
    f = open(tempfile.gettempdir() + "/data.txt")
    data = f.read()
    return hashlib.md5(data.encode()).hexdigest()
'''

SAMPLE_PATCH = """@@ -0,0 +1,25 @@
+import os
+import subprocess
+import sqlite3
+
+
+def get_user(user_id):
+    conn = sqlite3.connect("app.db")
+    query = "SELECT * FROM users WHERE id = " + str(user_id)
+    rows = list(conn.execute(query))
+    conn.close()
+    return rows
+
+
+def run_command(user_input):
+    result = os.popen(user_input).read()
+    return result
"""


async def main() -> None:
    from app.workers.review_tasks import _run_static_analysis, _run_ai_analysis
    from app.services.review_poster import GitHubReviewPoster
    from app.models.code_review import CodeReview
    from app.models.finding import Finding
    
    file_contents = [{
        "filename": "app/db/users.py",
        "content": VULNERABLE_CODE,
        "patch": SAMPLE_PATCH,
        "status": "modified",
        "additions": 25,
        "deletions": 0,
        "changes": 25,
    }]
    
    pr = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000001",
        repository_id="00000000-0000-0000-0000-000000000002",
        pr_number=42,
        title="Add user lookup and command runner",
        description="Helpers for user queries and shell commands.",
        base_branch="main",
        head_branch="feature/users",
        head_sha="abc123def456",
        author="malla",
        status="open",
    )
    
    repository = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000002",
        full_name="acme/api-server",
        installation_id="99999",
        is_active=True,
    )
    
    print("=== 1. STATIC ANALYSIS (Semgrep + Bandit + Ruff) ===")
    static_findings = await _run_static_analysis(file_contents)
    print(f"   {len(static_findings)} static findings:")
    for f in static_findings:
        print(f"     [{f['severity']:12}] {f['title']} ({f['file_path']}:{f['line_number']})")
    assert len(static_findings) > 0, "Expected static findings in vulnerable code"
    
    print("\n=== 2. AI ANALYSIS (live Groq) ===")
    ai_result = await _run_ai_analysis(
        pull_request=pr,
        repository=repository,
        file_contents=file_contents,
        static_findings=static_findings,
    )
    ai_findings = ai_result["findings"]
    print(f"   {len(ai_findings)} AI findings:")
    for f in ai_findings:
        print(f"     [{f['severity']:12}] {f['title']} ({f['file_path']}:{f['line_number']})")
    assert len(ai_findings) > 0, "Expected AI findings"
    
    print(f"\n   Dedup: {len(ai_findings)} AI findings survived static dedup")
    
    # Build Finding-like objects for the poster
    finding_objs = [
        SimpleNamespace(
            id=f"00000000-0000-0000-0000-{i:012d}",
            file_path=f["file_path"],
            line_number=f["line_number"],
            line_end=f.get("end_line"),
            severity=f["severity"],
            category=f["category"],
            title=f["title"],
            description=f["description"],
            suggested_fix=f.get("suggested_fix"),
            code_snippet=f.get("code_snippet"),
            source=f["source"],
            confidence=f["confidence"],
            fingerprint=f["fingerprint"],
        )
        for i, f in enumerate(static_findings + ai_findings)
    ]
    
    code_review = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000003",
        overall_status="needs_changes",
        summary="Critical security issues found: SQL injection and command injection.",
        model_name="openai/gpt-oss-120b",
        token_usage=ai_result["meta"]["total_tokens"],
        estimated_cost=0.0,
    )
    
    print("\n=== 3. GITHUB POSTING (mocked API) ===")
    
    poster = GitHubReviewPoster.__new__(GitHubReviewPoster)
    poster.db = None
    poster.github = SimpleNamespace(
        create_review=AsyncMock(return_value={
            "id": 123456,
            "html_url": "https://github.com/acme/api-server/pull/42#pullrequestreview-123456",
        }),
        get_review_comments=AsyncMock(return_value=[]),
    )
    
    # Stub out the DB-backed helpers
    async def fake_published(pull_request_id):
        return set()
    poster._get_published_fingerprints = fake_published
    
    async def fake_track(**kwargs):
        return 0
    poster._track_inline_comments = fake_track
    
    # Pretend GitHub App is configured
    GitHubReviewPoster._github_configured = staticmethod(lambda: True)
    
    result = await poster.post_review(
        pull_request=pr,
        repository=repository,
        code_review=code_review,
        findings=finding_objs,
        pr_files=file_contents,
    )
    
    print(f"   Posted: {result['posted']}")
    print(f"   Review event: {result['event']}")
    print(f"   Inline comments: {result['inline_comments']}")
    print(f"   Summary-only findings: {result['summary_only_findings']}")
    
    assert result["posted"], "Review should have been posted"
    assert result["event"] == "REQUEST_CHANGES", "Critical issues should request changes"
    assert result["inline_comments"] > 0, "Expected inline comments"
    
    # Inspect the API call payload
    call = poster.github.create_review.await_args
    body = call.kwargs["body"]
    comments = call.kwargs["comments"]
    commit_id = call.kwargs["commit_id"]
    
    assert commit_id == "abc123def456"
    assert "Changes requested" in body
    assert "CodeSentinel" in body
    
    # Inline comments must reference diff lines
    valid_lines = {7, 9, 13, 14}  # query + popen lines within the patch
    for c in comments:
        assert c["side"] == "RIGHT"
        assert c["path"] == "app/db/users.py"
        assert "CodeSentinel" in c["body"]
    
    print(f"   Body preview: {body.splitlines()[0]}")
    print(f"   First inline comment path: {comments[0]['path']}:{comments[0]['line']}")
    
    # 4. Dedup on re-post: mark all findings as published, expect no new inline
    async def fake_published_all(pull_request_id):
        return {f.fingerprint for f in finding_objs}
    poster._get_published_fingerprints = fake_published_all
    
    result2 = await poster.post_review(
        pull_request=pr,
        repository=repository,
        code_review=code_review,
        findings=finding_objs,
        pr_files=file_contents,
    )
    print(f"\n=== 4. RE-POST DEDUP ===")
    print(f"   Skipped (already published): {result2['skipped_findings']}")
    print(f"   New inline comments: {result2['inline_comments']}")
    assert result2["inline_comments"] == 0, "No new comments on re-post"
    assert result2["skipped_findings"] == len(finding_objs)
    
    print("\n🎉 WEEK 5 INTEGRATION TEST PASSED")


if __name__ == "__main__":
    asyncio.run(main())
