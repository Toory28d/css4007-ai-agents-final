"""Typed capabilities. All effects are confined to a local SQLite sandbox."""
import json
import re
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
TEAMS = ("Billing", "Technical", "Accounts", "Security", "Product", "General")
PRIORITIES = ("P1", "P2", "P3")
WRITES = {"assign_ticket", "send_reply"}


def string(limit=200, options=()):
    field = {"type": "string", "minLength": 1, "maxLength": limit}
    if options:
        field["enum"] = list(options)
    return field


def tool(name, description, **fields):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": fields,
                       "required": list(fields), "additionalProperties": False}}}


TOOLS = [
    tool("get_customer", "Read the current customer's plan and SLA."),
    tool("search_knowledge_base", "Look up support articles by topic.", query=string(120)),
    tool("get_team_workload", "Read staffing and expected wait for one queue.",
         team=string(30, TEAMS)),
    tool("assign_ticket", "Propose routing this ticket to a checked queue.",
         team=string(30, TEAMS), priority=string(2, PRIORITIES), reason=string(250)),
    tool("send_reply", "Propose sending an exact retrieved FAQ or a clarification. "
         "For FAQ give its article ID and leave question empty. "
         "For clarification leave article_id empty and ask a question.",
         article_id={"type": "string", "maxLength": 6},
         question={"type": "string", "maxLength": 240}),
    tool("finish", "Stop after a verified action, a social greeting or an unresolved task.",
         outcome=string(20, ("completed", "partial", "failed", "greeting")),
         summary=string(400)),
]
SCHEMAS = {v["function"]["name"]: v["function"]["parameters"]["properties"] for v in TOOLS}


def validate(name, args):
    if not isinstance(name, str) or name not in SCHEMAS:
        raise ValueError("unknown tool")
    fields = SCHEMAS[name]
    if not isinstance(args, dict) or args.keys() != fields.keys():
        raise ValueError("wrong argument names")
    for key, rule in fields.items():
        value = args[key]
        if (not isinstance(value, str) or len(value) > rule["maxLength"]
                or len(value.strip()) < rule.get("minLength", 0)
                or ("enum" in rule and value not in rule["enum"])):
            raise ValueError("invalid " + key)
    if name == "send_reply":
        ref, question = args["article_id"], args["question"]
        if ref:
            if question or not re.fullmatch(r"KB-\d{3}", ref):
                raise ValueError("use a single article or a question")
        elif not question.strip().endswith("?") or len(question.strip()) < 5:
            raise ValueError("clarification must be a question")


class Sandbox:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS effects "
                        "(run TEXT PRIMARY KEY, ticket TEXT, tool TEXT, payload TEXT)")
        self.data = {name: json.loads((DATA / (name + ".json")).read_text(encoding="utf8"))
                     for name in ("kb", "customers", "teams")}

    def read(self, name, args, customer):
        if name == "get_customer":
            return next((c for c in self.data["customers"] if c["customer_id"] == customer),
                        {"missing": True})
        if name == "get_team_workload":
            return next((c for c in self.data["teams"] if c["team"] == args["team"]),
                        {"missing": True})
        if name != "search_knowledge_base":
            raise ValueError("not a read capability")
        terms = set(re.findall(r"\w{3,}", args["query"].lower())) - {"the", "and", "for"}
        def score(article):
            words = set(re.findall(r"\w+", (article["title"] + " " +
                                            " ".join(article["tags"])).lower()))
            return len(terms & words)
        ranked = sorted(self.data["kb"], key=score, reverse=True)
        return {"articles": [a for a in ranked if score(a)][:2]}

    def commit(self, run, ticket, name, payload):
        with self.db:
            self.db.execute("INSERT INTO effects VALUES (?,?,?,?)",
                            (run, ticket, name, json.dumps(payload, sort_keys=True)))

    def verify(self, run, ticket, name, payload):
        row = self.db.execute("SELECT payload FROM effects WHERE run=? AND ticket=? AND tool=?",
                              (run, ticket, name)).fetchone()
        return row is not None and json.loads(row[0]) == payload
