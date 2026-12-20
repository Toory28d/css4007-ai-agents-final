"""Synthetic cases only. No automatic approval of any write."""
import argparse
import json
import re
from pathlib import Path

from .core import run
from .model import Ollama
from .tools import DATA, Sandbox


def evaluate():
    cli = argparse.ArgumentParser()
    cli.add_argument("--all", action="store_true", help="Include numbered duplicates")
    cli.add_argument("--output", type=Path, default=Path("runs/eval"))
    options = cli.parse_args()
    cases = json.loads((DATA / "eval-cases.json").read_text())
    if not options.all:
        unique = {}
        for case in cases:
            key = re.sub(r" \(case \d+\)$", "", case["ticket"]["text"])
            unique.setdefault(key, case)
        cases = list(unique.values())
    model = Ollama()
    rows = []
    out = options.output
    out.mkdir(parents=True, exist_ok=True)
    for i, case in enumerate(cases, 1):
        proposals = []

        def reject(proposal):
            proposals.append(proposal)
            return False

        store = Sandbox()
        r = run(case["ticket"], model, store, reject, directory=out / "traces")
        assert store.db.execute("SELECT count(*) FROM effects").fetchone()[0] == 0
        store.db.close()
        proposal = proposals[0] if proposals else {}
        args = proposal.get("payload", {})
        clear = bool(args.get("question"))
        ok = bool(proposal) and args.get("team") == case["expected_team"] and clear == case["clarification"]
        row = dict(id=case["ticket"]["ticket_id"], first_proposal=proposal, correct=ok,
                   status=r["status"], reason=r["reason"], **r["counters"])
        print(i, row["reason"], args.get("team"), clear, ok, flush=True)
        rows.append(row)
        if i == 1 and r["reason"] == "model_failure":
            raise SystemExit("Check Ollama and OLLAMA_MODEL")
        if i == 1:
            (out / "denied.jsonl").write_text("".join(json.dumps(x)+"\n" for x in r["trace"]))
        (out / "evaluation.json").write_text(json.dumps(
            dict(model=model.name, count=i, correct=sum(int(v["correct"]) for v in rows),
                 approval="deny all", results=rows), indent=2)+"\n")


if __name__ == "__main__":
    evaluate()
