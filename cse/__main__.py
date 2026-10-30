"""python -m cse "question" [--budget N]: answer one question and print the result."""

import argparse
import json

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.jev import default_decider
from cse.llm import LLMClient
from cse.pipeline import Engine


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--budget", type=int, default=None)
    args = ap.parse_args()
    s = Settings()
    path = s.report_dir / "combiner.json"
    combiner = Combiner.load(path) if path.exists() else Combiner()
    engine = Engine(MockConnector(), default_decider(s), LLMClient(s), combiner, s)
    result, trace = engine.run(args.question, args.budget)
    print(json.dumps(result.model_dump(), indent=2))
    print(f"trace: {s.trace_dir / (trace.id + '.json')}")


if __name__ == "__main__":
    main()
