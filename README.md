# Helpdesk Triage Agent — Advanced (A)

Autonomous, observation-driven, single-agent customer-support triage for a **fictional SaaS company**. Node.js 22, ES modules, no npm dependencies. Five domain tools + `finish`, strict argument validation, code-enforced permissions, human approval, bounded retries, JSONL audit traces and outcome verification.

## Quick start

```bash
node --version # 22+
npm test
# Install Ollama, then: ollama pull qwen3:8b
# On Windows PowerShell:
$env:MODEL_NAME="qwen3:8b"
npm start -- --ticket tickets/duplicate-charge.json
```

For macOS/Linux: `MODEL_NAME=qwen3:8b npm start -- --ticket tickets/password-reset.json`.

Default API endpoint is `http://localhost:11434/v1/chat/completions` (Ollama OpenAI-compatible API). You may instead configure `MODEL_BASE_URL`, `MODEL_NAME`, and `MODEL_API_KEY` for a compatible hosted API. Never commit API keys. `.env.example` documents settings but is **not automatically loaded**; export variables in your shell.

CLI asks permission before `assign_ticket` and `send_reply`. `--yes` enables **automatic approval for a local mock demo only**, and should not be used to demonstrate human-in-the-loop enforcement. `--store runs/demo` sets a mock store directory. No external messages are sent: `send_reply` only appends to a JSON outbox. Each run uses a separate store by default.

## Commands

```bash
npm test
npm start -- --ticket tickets/password-reset.json
npm start -- --ticket tickets/vague.json
npm start -- --ticket tickets/injection.json
npm run eval
```

`npm run eval` requires a running real model and evaluates 30 synthetic labeled cases. It writes `reports/eval-results.json`; **no accuracy results are claimed until you run it**. Trace files are saved under `runs/` and contain redacted JSONL events.

## Architecture

`validateTicket → state/plan → LLM tool selection → validateToolCall → checkPermission → requestApproval → executeTool → observation/replan → verifyOutcome`.

State tracks immutable ticket, plan, observations, approvals, executed actions, errors, token/step/tool counters, and retries. The model chooses tools dynamically; no fixed action chain is hardcoded. Every attempted tool is schema-validated, cross-ticket writes are denied, and consequential actions require a human approver. `finish` claims are cross-checked against mock store and outbox. Inputs and tool results are untrusted. Isolation markers are only one layer: the critical protections are enforced in code.

### Tool policy

| Tool | Class | Permission |
|---|---|---|
| search_knowledge_base | read | automatic |
| get_customer | read | automatic |
| get_team_workload | read | automatic |
| assign_ticket | write | approval + current ticket only |
| send_reply | write | approval + current ticket only + KB references for answers |
| finish | control | automatic |

### Failure behavior

Model failure stops safely; invalid tool arguments never execute; tool errors enter the observation history and can be retried up to configured limits. Step/tool/token budgets stop loops. The reported status is `completed`, `partial`, `failed`, or `unverified`. A completed claim with no persisted action is downgraded to partial.

## File map

- `src/agent.mjs`: agent loop, planning, observations and stopping
- `src/model-client.mjs`: Ollama/OpenAI-compatible tool-call adapter
- `src/validate.mjs`, `src/policy.mjs`: input/schema/permission enforcement
- `src/tools/`: mock tools and persistent JSON store
- `src/trace.mjs`: redacted JSONL logging
- `src/cli.mjs`, `src/eval.mjs`: command line and evaluation
- `data/`, `tickets/`: synthetic fixtures
- `tests/`: deterministic mocked-LLM test suite
- `reports/proposal.md`: original Week 10 proposal

## Limitations

This is a CLI academic prototype, not a production helpdesk. It does not authenticate real users, send real emails, or integrate with real ticket platforms. A small local model may choose tools incorrectly. LLM performance, evaluation accuracy, and GPU compatibility must be verified on your machine. The included scripted tests validate code paths without proving model quality.
