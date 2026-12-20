# ToolFailBench: Diagnosing Tool-Use Failures in LLM Agents

Essaulov Denis, CSS 4007. Discussion of [Harsh Soni, arXiv:2607.04686v1](https://arxiv.org/html/2607.04686v1), 6 July 2026.

## 1. One wrong answer, several causes (0:00–0:45)

Imagine a support agent tells a customer that an invoice is settled. The database says that payment is pending. If all we measure is the final answer, we know it is wrong. We cannot tell whether the agent skipped the lookup, made the right call but ignored the result, or invented a result. Each failure needs a different fix. This is the question behind ToolFailBench. Can we separate these failures by examining the observable record of what the agent did?

## 2. What a conventional score misses (0:45–1:30)

An end-to-end benchmark asks whether the task succeeded. A function-call check can tell us whether the model selected a valid tool and supplied acceptable parameters. Both are useful. But suppose the answer is a familiar public fact. A model could guess correctly without reading the tool result. Conversely, a model that calls a tool on every task may appear competent if every problem requires a lookup. The paper changes the experimental design so both shortcuts become visible.

## 3. The controlled experiment (1:30–2:25)

The benchmark contains 1,000 tasks across five professional domains. Some require a tool. In the others, tools are available but unnecessary. On a required task, the tool can return a value the model is unlikely to infer from general knowledge.

Consider a teaching example adapted to my project. In a synthetic database, a particular customer has a gold SLA. The agent must look it up to answer. Now change just that record to standard. Does the answer follow the new record? For a control, ask the model to greet the customer without requesting any account information. It should leave the account tool alone. These examples illustrate the design, rather than reproducing individual benchmark items.

## 4. Reading a trace (2:25–3:15)

The author tracks four types of failure. A required lookup may be missing. A real result may be ignored. The model may also invent output or call a tool unnecessarily on a control. These distinctions make it possible to test whether a proposed fix helps the intended behavior.

The paper uses a rule-based classifier and two model judges, combining their decisions by majority vote. Rules make objective checks repeatable. Model judges can help when a correct answer paraphrases the tool output. However, agreement cannot guarantee truth if judges share a blind spot.

## 5. How to interpret the results (3:15–4:10)

Across the 19 models in the headline comparison, Grok-4.3 reached an 86.33% clean tool-use rate. Its 95% Wilson interval ran from 83.67% to 88.61%. The runner-up scored 84.11%. The paper reports a p-value of 0.23 for that comparison. The numerical lead alone is weak evidence of a reliable advantage.

The control cases reveal a bigger difference. Llama-3.1-70B and Qwen2.5-72B differed by 89 percentage points on control accuracy. One practical lesson is that we should inspect which tasks go wrong before choosing a model or changing its instructions.

## 6. What this leaves open (4:10–4:55)

ToolFailBench isolates single-turn decisions. A helpdesk agent may need to recover from a failed lookup, carry a customer identifier across steps and respond to an operator refusing a write. The benchmark does not tell us how well those behaviors work together. The domains are also limited. Results may change for short multilingual support tickets. I would repeat the evaluation with unseen paraphrases and have human reviewers resolve disagreements about whether a lookup was justified.

## 7. Applying it to QoldaWay (4:55–5:45)

My own evaluation separates proposal quality from permission. If the model selects Billing for a duplicate charge and the operator refuses, that is a correct routing proposal and a blocked change. A single success score would hide one of those facts. The trace records the lookup, proposed arguments, approval result and final state.

My next experiment would vary the workload and account tier while holding the customer request fixed. If the model makes the same choice regardless of those observations, I need to investigate whether it uses the returned evidence. My current tests are a small engineering check. I have not reproduced the paper’s benchmark.

Sources for the experiment and results: [benchmark design and evaluation](https://arxiv.org/html/2607.04686v1), especially the headline model comparison and limitations. Project example: [recorded workflow](../evidence/workflow.jsonl).
