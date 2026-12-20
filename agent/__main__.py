import argparse
import json
from pathlib import Path

from .core import Limits, run
from .model import Ollama
from .tools import Sandbox


def confirm(proposal):
    print("\nLocal simulation only. Proposed change:")
    print(json.dumps(proposal, indent=2, ensure_ascii=False))
    try:
        return input("Type YES to approve this exact change: ").strip() == "YES"
    except EOFError:
        return False


def main():
    cli = argparse.ArgumentParser(description="QoldaWay autonomous helpdesk sandbox")
    cli.add_argument("text", help="Synthetic ticket text only")
    cli.add_argument("--customer", default="", help="Synthetic customer ID, e.g. C-1042")
    cli.add_argument("--ticket", default="T-1001")
    cli.add_argument("--review", action="store_true", help="Ask before every local write")
    for flag, default in vars(Limits()).items():
        cli.add_argument("--" + flag, type=int, default=default)
    args = cli.parse_args()
    Path("runs").mkdir(exist_ok=True)
    store = Sandbox("runs/sandbox.sqlite3")
    try:
        response = run(dict(ticket_id=args.ticket, text=args.text, customer_id=args.customer),
                       Ollama(), store, confirm if args.review else None,
                       Limits(**{k: getattr(args, k) for k in vars(Limits())}), "runs")
    except ValueError as exc:
        cli.error(str(exc))
    finally:
        store.db.close()
    for row in response.pop("trace"):
        if row["event"] in {"select", "denied", "error", "verify"}:
            print(json.dumps(row, ensure_ascii=False))
    print(json.dumps(response, ensure_ascii=False, indent=2))
    if response["status"] in ("failed", "unverified"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
