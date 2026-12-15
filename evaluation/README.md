# Independent evaluation runner

This directory is separate from the supplied judge_simulator.py. The official simulator and datasets remain unchanged.

Canonical dry run:

    python -m evaluation.runner --mode canonical --dataset expanded --dry-run

Official full-evaluation compatibility flow against an isolated local backend:

    python -m evaluation.runner --mode official-compat --dataset seed --base-url http://127.0.0.1:8080 --now 2026-04-26T10:00:00Z

Configuration is available through command-line options or VERA_EVAL_* environment variables. Provider credentials are read only from the provider-specific environment variable, such as GROQ_API_KEY, and are never printed or stored in result artifacts. Dry-run mode makes no LLM request and records score fields as NOT MEASURED.

The runner supports bounded retry/backoff, request timeouts, rate limiting, an LLM-call ceiling, resumable JSONL canonical execution, dataset hashing, structured JSON/JSONL outputs, and strict separation between independent scores and official-simulator compatibility evidence.

