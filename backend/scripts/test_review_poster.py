"""Unit tests for GitHub review posting logic (no network required)."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.review_poster import (
    GitHubReviewPoster,
    parse_commentable_lines,
    SEVERITY_EMOJI,
)


SAMPLE_PATCH = """@@ -1,4 +1,7 @@
 import os
 
+def get_user(conn, user_id):
+    query = "SELECT * FROM users WHERE id = " + str(user_id)
+    return conn.execute(query)
 def old_function():
-    return None
+    return 42
"""


def test_parse_commentable_lines():
    lines = parse_commentable_lines(SAMPLE_PATCH)
    
    # Right side starts at line 1:
    #   1: " import os"         (context)
    #   2: ""                   (context, blank)
    #   3: "+def get_user..."   (added)
    #   4: "+query = ..."       (added)
    #   5: "+return conn..."    (added)
    #   6: "def old_function():" (context)
    #   7: "+return 42"         (added)
    #   (the "-return None" line does not advance the right side)
    assert lines == {1, 2, 3, 4, 5, 6, 7}, lines
    print("✅ Patch line parsing OK:", sorted(lines))


def test_format_finding_comment():
    poster = GitHubReviewPoster.__new__(GitHubReviewPoster)  # no DB init
    
    finding = SimpleNamespace(
        severity="high",
        category="security",
        title="SQL injection in get_user",
        source="ai_analysis",
        confidence=0.95,
        description="User input is concatenated into the query string.",
        suggested_fix="Use a parameterized query: conn.execute('... WHERE id = ?', (user_id,))",
        code_snippet="query = 'SELECT ... ' + str(user_id)",
        file_path="app/db.py",
        line_number=4,
    )
    
    body = poster._format_finding_comment(finding)
    
    assert "SQL injection" in body
    assert "HIGH" in body
    assert "ai" in body.lower() or "AI" in body
    assert "parameterized" in body
    assert "```" in body
    assert "CodeSentinel" in body
    print("✅ Finding comment formatting OK")


def test_build_review_body():
    poster = GitHubReviewPoster.__new__(GitHubReviewPoster)
    
    code_review = SimpleNamespace(
        overall_status="needs_changes",
        summary="SQL injection found in database layer.",
        model_name="openai/gpt-oss-120b",
        token_usage=3229,
        estimated_cost=0.0,
    )
    
    findings = [
        SimpleNamespace(severity="high", source="ai_analysis",
                        title="SQL injection", file_path="app/db.py",
                        line_number=4, category="security"),
        SimpleNamespace(severity="low", source="static_analysis",
                        title="Unused import", file_path="app/db.py",
                        line_number=1, category="style"),
        SimpleNamespace(severity="medium", source="ai_analysis",
                        title="Missing return", file_path="app/util.py",
                        line_number=9, category="bug"),
    ]
    
    body = poster._build_review_body(
        code_review=code_review,
        findings=findings,
        summary_extra=[findings[2]],
        inline_count=2,
    )
    
    assert "Changes requested" in body
    assert "3 total findings" in body
    assert "1 from static analysis, 2 from AI review" in body
    assert "Additional findings" in body
    assert "Missing return" in body
    assert "gpt-oss-120b" in body
    print("✅ Review body building OK")


def test_severity_emoji_coverage():
    for sev in ("critical", "high", "medium", "low", "informational"):
        assert sev in SEVERITY_EMOJI
    print("✅ Severity emoji coverage OK")


if __name__ == "__main__":
    test_parse_commentable_lines()
    test_format_finding_comment()
    test_build_review_body()
    test_severity_emoji_coverage()
    print("\n🎉 ALL REVIEW POSTER TESTS PASSED")
