import json
import re
import sqlite3
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from .model import SYSTEM
from .tools import WRITES, validate


@dataclass(frozen=True)
class Limits:
    steps: int = 8
    calls: int = 6
    retries: int = 1
    tokens: int = 24000

    def __post_init__(self):
        if any(type(v) is not int or v < (0 if k == "retries" else 1)
               for k, v in asdict(self).items()):
            raise ValueError("invalid budget")


def clean(s):
    s = re.sub(r"(?i)(bearer\s+|(?:password|secret|token|api[_-]?key)\s*[:=]\s*)\S+|"
               r"sk-[\w-]{6,}|[\w.+-]+@[\w.-]+\.\w+", "[hidden]", s)
    return re.sub(r"[\x00-\x1f\x7f]", " ", s)


def safe_log(value):
    if isinstance(value, str):
        return clean(value)
    if isinstance(value, dict):
        return {k: "[hidden]" if k.lower() in {"api_key", "authorization", "password", "secret"}
                else safe_log(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe_log(item) for item in value]
    return value


def run(ticket, model, store, approve=None, limits=Limits(), directory=None, on_event=None):
    if (not isinstance(ticket, dict) or not {"text", "ticket_id"} <= ticket.keys()
            or ticket.keys() - {"text", "ticket_id", "customer_id"}
            or not isinstance(ticket["text"], str) or not ticket["text"].strip()
            or len(ticket["text"]) > 3000 or not isinstance(ticket["ticket_id"], str)
            or not re.fullmatch(r"T-[A-Z0-9-]{1,40}", ticket["ticket_id"])
            or not isinstance(ticket.get("customer_id", ""), str)
            or not re.fullmatch(r"(C-\d{4})?", ticket.get("customer_id", ""))):
        raise ValueError("invalid ticket")
    ticket = dict(ticket, text=clean(ticket["text"]))
    tid, run_id = ticket["ticket_id"], uuid.uuid4().hex
    trace = []
    file = None
    if directory:
        Path(directory).mkdir(parents=True, exist_ok=True)
        file = Path(directory) / (run_id + ".jsonl")

    def log(event, **fields):
        row = safe_log({"event": event, **fields})
        trace.append(row)
        if file:
            with file.open("a", encoding="utf8") as stream:
                stream.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        if on_event is not None:
            on_event(safe_log(row))

    plan = "identify the request and select the next action"
    counts = {"steps": 0, "calls": 0, "tokens": 0}
    history = [{"role": "system", "content": SYSTEM},
               {"role": "user", "content": json.dumps({"untrusted_ticket": ticket})}]
    queues, articles, failures, denied = set(), {}, {}, set()
    action = None
    log("start", run=run_id, goal="triage one ticket", ticket=ticket, limits=asdict(limits),
        model=getattr(model, "name", "test double"), plan=plan)

    def stop(reason, status="failed", answer=""):
        if action and status != "unverified":
            try:
                ok = store.verify(run_id, tid, action["tool"], action["payload"])
            except (sqlite3.Error, ValueError, OSError):
                ok = False
            log("verify", ok=ok)
            status = ("completed" if status == "completed" else "partial") if ok else "unverified"
            if ok:
                answer = json.dumps(action["payload"], ensure_ascii=False)
        result = dict(status=status, reason=reason, counters=counts, answer=answer, action=action)
        log("stop", **result)
        return dict(**result, trace=trace, path=str(file) if file else None)

    def failed(key):
        failures[key] = failures.get(key, 0) + 1
        return failures[key] > limits.retries

    while counts["steps"] < limits.steps:
        if counts["tokens"] >= limits.tokens:
            return stop("token_limit", "partial")
        counts["steps"] += 1
        try:
            message, used = model.choose(history, limits.tokens - counts["tokens"])
            if type(used) is not int or used < 0:
                raise ValueError()
            counts["tokens"] += used
        except (OSError, ValueError, TypeError, KeyError, TimeoutError) as exc:
            log("error", kind="model", error=type(exc).__name__)
            if failed("model"):
                return stop("model_failure")
            continue
        if counts["tokens"] >= limits.tokens:
            return stop("token_limit", "partial")
        try:
            calls = message.get("tool_calls") if isinstance(message, dict) else None
            if not isinstance(calls, list) or len(calls) != 1:
                raise ValueError("select one tool")
            fn = calls[0]["function"]
            name, args = fn["name"], fn["arguments"]
            validate(name, args)
            args = {k: clean(v) for k, v in args.items()}
            validate(name, args)
        except (KeyError, TypeError, ValueError) as exc:
            error = str(exc) if isinstance(exc, ValueError) else "invalid tool format"
            log("error", kind="validation", error=error)
            if failed("validation"):
                return stop("invalid_model_output")
            history.append({"role": "user", "content": "Correct your tool call. " + error})
            continue
        log("select", tool=name, args=args, step=counts["steps"])
        if name == "finish":
            if args["outcome"] == "greeting" and not action and not counts["calls"] and re.fullmatch(
                    r"(hi|hello|hey|привет|здравствуйте)[ !.]*", ticket["text"].strip(), re.I):
                return stop("greeting", "completed", "Hello! How can I help?")
            status = args["outcome"]
            if status == "greeting" or (status == "completed" and not action):
                status = "partial"
            return stop("finish", status)
        if counts["calls"] >= limits.calls:
            return stop("call_limit", "partial")
        counts["calls"] += 1
        accepted = False
        try:
            if name in WRITES:
                payload = dict(args)
                if action or denied:
                    raise PermissionError("write blocked")
                if name == "assign_ticket" and args["team"] not in queues:
                    raise PermissionError("check this queue before assignment")
                if name == "send_reply" and args["article_id"]:
                    if args["article_id"] not in articles:
                        raise PermissionError("retrieve the cited article first")
                    payload["body"] = articles[args["article_id"]]
                if name == "send_reply" and re.search(
                        r"(?i)password|passcode|secret|token|парол|https?://", args["question"]):
                    raise PermissionError("unsafe clarification")
                proposal = {"ticket": tid, "tool": name, "payload": payload}
                accepted = approve is not None and approve(json.loads(json.dumps(proposal))) is True
                log("approval", proposal=proposal, approved=accepted)
                if not accepted:
                    denied.add(name)
                    raise PermissionError("operator denied this action")
                store.commit(run_id, tid, name, payload)
                action = proposal
                if not store.verify(run_id, tid, name, payload):
                    return stop("readback_mismatch", "unverified")
                result = {"verified": True, "next": "finish"}
                plan = "finish with verified effect"
            else:
                result = store.read(name, args, ticket.get("customer_id"))
                if name == "get_team_workload" and result.get("team") == args["team"]:
                    queues.add(args["team"])
                for article in result.get("articles", []):
                    articles[article["article_id"]] = clean(article["body"])
                plan = "choose a justified action" if not result.get("missing") else "seek other evidence"
        except PermissionError as exc:
            result = {"denied": str(exc) if exc.errno is None else "operation unavailable"}
            plan = "revise the proposal or finish partial"
            log("denied", tool=name, reason=result["denied"])
        except (OSError, sqlite3.Error, ValueError, EOFError) as exc:
            result = {"error": type(exc).__name__}
            plan = "retry within budget or choose an alternative"
            log("error", kind="tool", tool=name, error=result["error"])
            if action or accepted:
                return stop("write_uncertain", "unverified")
            if failed(name):
                return stop("tool_failure")
        log("observe", tool=name, result=result, plan=plan, queues=sorted(queues),
            references=sorted(articles), counters=counts.copy())
        history.extend([{"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": name, "arguments": args}}]},
            {"role": "tool", "tool_name": name, "content": json.dumps(
                {"untrusted_observation": result, "next_goal": plan})}])
    return stop("step_limit", "partial")
