"""
AI Review Quality Evaluation for CodeSentinel AI.

Runs the AI analysis pipeline against a labeled dataset of code samples with
known issues, and measures precision / recall / F1 against the expected labels.
Used to track prompt and model quality over time.
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

from app.ai.analysis_pipeline import AIAnalysisPipeline
from app.ai.response_parser import ResponseParser


logger = logging.getLogger(__name__)


@dataclass
class EvaluationCase:
    """A labeled code sample for evaluation."""
    name: str
    filename: str
    code: str
    expected_issues: List[Dict[str, Any]]  # {category, severity (optional), file_path (optional)}


@dataclass
class EvaluationResult:
    """Result of evaluating one case."""
    case_name: str
    ai_findings: List[Dict[str, Any]]
    matched: List[Dict[str, Any]]  # expected issues the AI found
    missed: List[Dict[str, Any]]  # expected issues the AI did not find
    false_positives: List[Dict[str, Any]]  # AI findings not in expectations
    partial_match: bool = False
    
    @property
    def precision(self) -> float:
        found = len(self.ai_findings)
        if found == 0:
            return 1.0 if not self.expected_matched_any else 0.0
        return len(self.matched) / found
    
    @property
    def recall(self) -> float:
        expected = len(self.matched) + len(self.missed)
        return len(self.matched) / expected if expected else 1.0
    
    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0
    
    # Helper flag property set during evaluation
    @property
    def expected_matched_any(self) -> bool:
        return bool(self.matched) or bool(self.missed)


# ---------------------------------------------------------------------------
# Evaluation dataset: known-vulnerable / known-clean code samples
# ---------------------------------------------------------------------------

EVALUATION_DATASET: List[EvaluationCase] = [
    EvaluationCase(
        name="sql_injection",
        filename="app/db/users.py",
        code=(
            "def get_user(cursor, user_id):\n"
            "    query = f\"SELECT * FROM users WHERE id = {user_id}\"\n"
            "    cursor.execute(query)\n"
            "    return cursor.fetchone()\n"
        ),
        expected_issues=[
            {"category": "security", "severity": "high"},
        ],
    ),
    EvaluationCase(
        name="hardcoded_secret",
        filename="app/config.py",
        code=(
            "API_KEY = \"sk-live-abc123secretkey\"\n"
            "DATABASE_PASSWORD = \"supersecret123\"\n"
            "DEBUG = True\n"
        ),
        expected_issues=[
            {"category": "security"},
        ],
    ),
    EvaluationCase(
        name="unsafe_deserialization",
        filename="app/utils/serialize.py",
        code=(
            "import pickle\n\n"
            "def load_session(data):\n"
            "    return pickle.loads(data)\n"
        ),
        expected_issues=[
            {"category": "security"},
        ],
    ),
    EvaluationCase(
        name="resource_leak",
        filename="app/files/reader.py",
        code=(
            "def read_config(path):\n"
            "    f = open(path)\n"
            "    data = f.read()\n"
            "    return data  # file never closed\n"
        ),
        expected_issues=[
            {"category": "best_practice"},
        ],
    ),
    EvaluationCase(
        name="clean_code",
        filename="app/utils/math_helpers.py",
        code=(
            "def add(a: int, b: int) -> int:\n"
            "    \"\"\"Return the sum of two integers.\"\"\"\n"
            "    return a + b\n"
        ),
        expected_issues=[],
    ),
]


class AIEvaluator:
    """Evaluates AI review quality against the labeled dataset."""
    
    def __init__(self, llm_provider: Optional[str] = None):
        self.pipeline = AIAnalysisPipeline(llm_provider)
        self.response_parser = ResponseParser()
    
    def _build_pr_stub(self, case: EvaluationCase):
        from types import SimpleNamespace
        
        return SimpleNamespace(
            title=f"Evaluation case: {case.name}",
            description=f"Labeled sample for {case.name}",
            author="evaluator",
            base_branch="main",
            head_branch="evaluation",
        )
    
    def _match(
        self,
        finding: Dict[str, Any],
        expected: Dict[str, Any],
        case: EvaluationCase,
    ) -> bool:
        """Check whether an AI finding matches an expected issue label."""
        # Category must match (AI may use a sibling category for security findings)
        finding_cat = finding.get("category", "")
        expected_cat = expected.get("category", "")
        
        security_cats = {"security", "best_practice"}
        cat_match = (
            finding_cat == expected_cat
            or (expected_cat in security_cats and finding_cat in security_cats)
        )
        
        # File must match if both specify one
        exp_file = expected.get("file_path")
        if exp_file and finding.get("file_path") not in (exp_file, case.filename, ""):
            return False
        
        return cat_match
    
    async def evaluate_case(self, case: EvaluationCase) -> EvaluationResult:
        """Evaluate a single labeled case."""
        file_contents = [{
            "filename": case.filename,
            "content": case.code,
            "patch": "",
            "status": "modified",
            "additions": case.code.count("\n"),
            "deletions": 0,
            "changes": case.code.count("\n"),
        }]
        
        result = await self.pipeline.analyze(
            repository_name="evaluation/dataset",
            pull_request=self._build_pr_stub(case),
            file_contents=file_contents,
            static_findings=[],  # Evaluate raw AI capability
            review_type="comprehensive",
        )
        
        findings = result["findings"]
        
        matched: List[Dict] = []
        missed: List[Dict] = []
        used_findings = set()
        
        # Greedy matching of expected issues against AI findings
        for expected in case.expected_issues:
            for i, f in enumerate(findings):
                if i in used_findings:
                    continue
                if self._match(f, expected, case):
                    matched.append(expected)
                    used_findings.add(i)
                    break
            else:
                missed.append(expected)
        
        # AI findings that matched nothing expected are false positives
        false_positives = [f for i, f in enumerate(findings) if i not in used_findings]
        
        # For the clean-code case, any finding at all is a false positive
        if not case.expected_issues:
            false_positives = findings
        
        return EvaluationResult(
            case_name=case.name,
            ai_findings=findings,
            matched=matched,
            missed=missed,
            false_positives=false_positives,
        )
    
    async def run(
        self,
        dataset: Optional[List[EvaluationCase]] = None,
    ) -> Dict[str, Any]:
        """Run evaluation over the dataset and aggregate metrics."""
        dataset = dataset or EVALUATION_DATASET
        
        case_results: List[EvaluationResult] = []
        for case in dataset:
            logger.info(f"Evaluating case: {case.name}")
            case_results.append(await self.evaluate_case(case))
        
        # Aggregate: an expected issue counts as found if matched in its case
        total_expected = sum(len(r.matched) + len(r.missed) for r in case_results)
        total_matched = sum(len(r.matched) for r in case_results)
        total_ai_findings = sum(len(r.ai_findings) for r in case_results)
        total_false_positives = sum(len(r.false_positives) for r in case_results)
        
        precision = total_matched / total_ai_findings if total_ai_findings else 1.0
        recall = total_matched / total_expected if total_expected else 1.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        
        return {
            "summary": {
                "cases": len(case_results),
                "total_expected_issues": total_expected,
                "total_ai_findings": total_ai_findings,
                "matched": total_matched,
                "missed": total_expected - total_matched,
                "false_positives": total_false_positives,
                "precision": round(precision, 3),
                "recall": round(recall, 3),
                "f1": round(f1, 3),
            },
            "cases": [
                {
                    "name": r.case_name,
                    "ai_findings": len(r.ai_findings),
                    "matched": len(r.matched),
                    "missed": len(r.missed),
                    "false_positives": len(r.false_positives),
                }
                for r in case_results
            ],
        }
    
    @staticmethod
    def format_report(results: Dict[str, Any]) -> str:
        """Format evaluation results as a human-readable report."""
        s = results["summary"]
        lines = [
            "=" * 60,
            "AI REVIEW QUALITY EVALUATION REPORT",
            "=" * 60,
            f"Cases evaluated:        {s['cases']}",
            f"Expected issues:        {s['total_expected_issues']}",
            f"AI findings:            {s['total_ai_findings']}",
            f"Matched:                {s['matched']}",
            f"Missed:                 {s['missed']}",
            f"False positives:        {s['false_positives']}",
            "-" * 60,
            f"Precision:              {s['precision']:.1%}",
            f"Recall:                 {s['recall']:.1%}",
            f"F1 score:               {s['f1']:.3f}",
            "=" * 60,
            "",
            "Per-case breakdown:",
        ]
        
        for c in results["cases"]:
            status = "✅" if c["missed"] == 0 else "⚠️"
            lines.append(
                f"  {status} {c['name']}: {c['ai_findings']} findings, "
                f"{c['matched']} matched, {c['missed']} missed, "
                f"{c['false_positives']} FP"
            )
        
        return "\n".join(lines)