# QoldaWay helpdesk agent

Essaulov Denis, CSS 4007. Final preparation on 20 December 2026.

## Fork URL and Final Commit Hash

[Repository](https://github.com/Toory28d/css4007-ai-agents-final/tree/main). Submit the exact commit printed by `git rev-parse HEAD` after the final push. The implementation baseline is 0481ce8. The project and course handout are separate files. The original proposal describes the earlier implementation plan.

## Demonstrated Level and Functionality

Target level A. A local Qwen model can inspect the synthetic customer profile, search a knowledge base, check queue workload and propose a local assignment or reply. The controller can finish without a domain call. The agent has no access to live accounts, customer channels, external write APIs or arbitrary commands.

## Setup and Execution

Follow [the README](../README.md). Python uses only standard-library modules. The test suite needs no model. Live inference requires Ollama and qwen3.5:9b. The captured run used local Qwen 3.5 9B and a synthetic ticket on Windows. No third-party API keys are needed.

## Architecture and Decisions

The controller validates input and owns state. It asks for one call per turn to make decisions observable between tools. Tool results are separate messages. Unknown functions, extra fields and invalid enum values fail validation. Customer and ticket IDs come from the bound scope. The model can propose a change, but it has no ability to approve it. A SQLite transaction records one effect per run with a unique ID.

## Evaluation Results and Limitations

| Experiment | Observed result | Scope |
|---|---|---|
| [Offline tests](../evidence/tests.txt) | 31 passed | Scripted model and isolated state |
| [First pass](../evidence/evaluation.json) | 5/6 first proposals matched | Misrouted password reset and one malformed follow-up after denial |
| [Repeat](../evidence/retest/evaluation.json) | 6/6 first proposals matched | Same prompts after instruction changes |
| [Additional cases](../evidence/challenges/results.json) | 4/4 specified checks passed | Greeting, knowledge reference, security, refusal to execute unknown operations |
| [Complete workflow](../evidence/workflow.jsonl) | Verified Billing assignment at P2 | Approval double restricted to one RAM-only test |

There are 30 numbered dataset entries but only six unique ticket texts once suffixes are removed. The first pass stopped after the six distinct prompts. The repeat uses explicit deduplication. Five expected routes matched and the sixth proposal asked for clarification. All six were denied by the evaluation harness and stopped partial. Across 17 model steps the mean was 2.83 steps per request. The denial traces show no completed writes. The historical result on master belongs to a different runtime.

The first run hit a cold-start timeout before a successful retry. The model confused email delivery with Technical support and tried to continue after a rejected action. The revised instructions assign reset email issues to Accounts and request a partial stop on denial. The controller also blocks alternative writes after denial. The measured improvement is on the tuning set. These small checks cannot estimate production accuracy, multilingual coverage, priority quality or real support time saved. All examples use synthetic data.

## Tool Selection Evidence (C/A)

The same schemas were available on each turn. A greeting used only finish. The subscription question led to a search and a proposal citing KB-006. A compromise report led to Security. Compare [the extra trace files](../evidence/challenges) with [the routing traces](../evidence/retest/traces). The evaluator reads expected labels after the agent returns.

## State, Multi-step Trace, and Guardrails (A)

In the [complete trace](../evidence/workflow.jsonl), the first call reads the gold service tier, the second observes Billing staffing and the third proposes assignment to Billing with priority P2. A **test double** accepts only the designated synthetic Billing assignment. The fourth turn finishes. The backend compares the exact stored ticket, tool and payload with the approved proposal. The interactive CLI separately requires a human to type YES.

The [denied trace](../evidence/denied.jsonl) illustrates a rejected action and recovery limits. [Tests G1–G4](../tests/test_agent.py) cover a hostile article, failed tool retries, refusal and step exhaustion. Additional tests exercise token and call limits, uncertain writes, missing profiles, scope, citations and logging. On a write timeout, stop unverified to avoid duplicating an effect. Missing data and failures can change subsequent choices. The status is always determined by the host.

In a [second local run](../evidence/recovery.jsonl) with the same input, the model proposed an assignment before checking the queue. Python rejected that attempt without asking for approval. The model then looked up Billing, proposed the assignment again and finished with a verified P2 record. This took five steps, four domain calls and 6,880 reported tokens. Both smoke runs used the same in-memory approval fixture. An operator refusal would instead block further writes. Run `python -m agent.replay` to compare the recovery and refusal paths offline.

## Research Paper and Presentation (A)

[ToolFailBench selection](paper-selection.md) and [5–7 minute oral presentation](paper-talk.md). The paper falls inside the required release window. The selection was documented late. Instructor acceptance and actual presentation are pending.

## AI Assistance Disclosure

Codex also drafted the [technical slides](../defense/QoldaWay_Agent.pdf), [paper slides](../defense/ToolFailBench.pdf) and accompanying speaker notes.

The archived proposal records use of Claude. OpenAI Codex assisted with the Python port, test design, report drafting, paper search and running local checks. Qwen provided the observable live-model calls. No simulated permission is presented as an actual user approval. Weekly files are retrospective notes or a preparation checklist. The student must demonstrate understanding, verify personal contributions and submit the final commit ID.
