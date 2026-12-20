"""One local model test with an explicit fixture, never a user approval."""
import json
from pathlib import Path

from .core import run
from .model import Ollama
from .tools import Sandbox


def fixture_accept(proposal):
    # Test double authorizes only the expected synthetic route in a RAM-only DB.
    return (proposal["ticket"] == "T-TEST-1" and proposal["tool"] == "assign_ticket"
            and proposal["payload"]["team"] == "Billing")


if __name__ == "__main__":
    db = Sandbox()
    try:
        result = run({"ticket_id": "T-TEST-1", "customer_id": "C-1042",
                      "text": "Please escalate a duplicate invoice charge to the right team. "
                              "Consider my SLA before assigning a priority."},
                     Ollama(), db, fixture_accept)
        assert result["status"] == "completed" and result["action"]["tool"] == "assign_ticket"
        folder = Path("evidence")
        folder.mkdir(exist_ok=True)
        with (folder / "workflow.jsonl").open("w", encoding="utf8") as stream:
            stream.write(json.dumps({"event": "fixture", "approval": "test double, not a human",
                                     "storage": "in-memory SQLite"}) + "\n")
            for event in result["trace"]:
                stream.write(json.dumps(event) + "\n")
        print(result["status"], result["counters"])
    finally:
        db.db.close()
