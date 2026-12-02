"""CLI runner for the AI review quality evaluation."""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main() -> None:
    from app.ai.evaluation import AIEvaluator, EVALUATION_DATASET
    
    print(f"Running AI quality evaluation over {len(EVALUATION_DATASET)} labeled cases...\n")
    
    evaluator = AIEvaluator(llm_provider="local")
    results = await evaluator.run()
    
    print(evaluator.format_report(results))
    
    # Save machine-readable results
    out_path = Path(__file__).resolve().parent.parent / "evaluation_results.json"
    out_path.write_text(json.dumps(results, indent=2))
    print(f"\n💾 Results saved to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
