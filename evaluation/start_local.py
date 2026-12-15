"""Start an isolated local backend for evaluation-only runs."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    dependency_path = os.getenv("VERA_EVAL_DEPENDENCY_PATH")
    if dependency_path:
        sys.path.insert(0, dependency_path)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import uvicorn

    uvicorn.run(
        "bot:app",
        host="127.0.0.1",
        port=args.port,
        workers=1,
        log_level="warning",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
