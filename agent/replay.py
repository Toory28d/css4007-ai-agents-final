"""Render the same event format for live and recorded runs."""
import json
from pathlib import Path


def display(row):
    event = row["event"]
    if event == "observe":
        row = {"tool": row["tool"], "result": row["result"], "plan": row["plan"]}
    elif event == "stop":
        row = {k: row[k] for k in ("status", "reason", "counters")}
    else:
        row = {k: v for k, v in row.items() if k != "event"}
    print(f"[{event}] {json.dumps(row, ensure_ascii=False)}", flush=True)


def main():
    root = Path(__file__).resolve().parents[1] / "evidence"
    for path in (root / "workflow.jsonl",
                 root / "retest/traces/35c1fbfe84bd41929b60a098287a1797.jsonl"):
        print(f"\nRECORDED ONLY | {path.name}")
        for line in path.read_text(encoding="utf8").splitlines():
            display(json.loads(line))


if __name__ == "__main__":
    main()
