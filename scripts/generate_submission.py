"""Generate the static challenge artifact through bot.compose."""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot import compose  # noqa: E402


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def find_context(folder: str, key: str, value: str) -> dict:
    for path in (ROOT / "expanded" / folder).glob("*.json"):
        payload = read_json(path)
        if payload.get(key) == value:
            return payload
    raise KeyError((folder, value))


def main() -> None:
    output = ROOT / "submission.jsonl"
    pairs = read_json(ROOT / "expanded" / "test_pairs.json")["pairs"]
    lines: list[str] = []
    for pair in pairs:
        trigger = find_context("triggers", "id", pair["trigger_id"])
        merchant = find_context("merchants", "merchant_id", pair["merchant_id"])
        category = read_json(
            ROOT / "expanded" / "categories" / f"{merchant['category_slug']}.json"
        )
        customer = None
        if pair.get("customer_id"):
            customer = find_context("customers", "customer_id", pair["customer_id"])
        result = {"test_id": pair["test_id"], **compose(category, merchant, trigger, customer)}
        lines.append(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sends = sum(bool(json.loads(line)["body"]) for line in lines)
    print(f"wrote {len(lines)} rows: {sends} SEND / {len(lines) - sends} SILENCE")


if __name__ == "__main__":
    main()
