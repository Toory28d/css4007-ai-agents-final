# SupportFlow AI — MVP 0.2

## Upgrade existing Windows project (PowerShell)

Stop Uvicorn. Commit or back up your current files. Extract the update ZIP into the existing SupportFlow directory, replacing the included files only. The ZIP does not contain `.env`, a database, external datasets or prior evaluation outputs. Do not replace your `.env` with `.env.example`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Keep the existing Groq key and add or edit these settings in `.env` (do not duplicate existing keys):

```dotenv
MODE=demo
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
ALLOW_EXTERNAL_LLM=true
LLM_INPUT_USD_PER_M=0
LLM_OUTPUT_USD_PER_M=0
RAG_MODE=lexical
RAG_SCOPE=retail
LLM_RETRIES=1
LLM_MAX_RETRY_WAIT=12
```

The zero rates are for free-tier accounting only; verify your Groq account's actual usage and quota. All sending remains simulated in demo mode. The agent calls Groq only when a passage is found and external calls are enabled. Use synthetic requests first; regex redaction is not guaranteed anonymization.

## Enable local multilingual embeddings

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-rag.txt
```

Then edit `.env`:

```dotenv
RAG_MODE=hybrid
RAG_EMBEDDING_MODEL=intfloat/multilingual-e5-small
RAG_DEVICE=cpu
RAG_MIN_SIMILARITY=0.75
```

The first request requiring embeddings downloads model weights from Hugging Face (network access required). Embeddings are calculated locally; text is not sent to Hugging Face. Start on CPU; CUDA needs compatible PyTorch and drivers. The semantic stage reranks lexical candidates, not a global dense index. The 0.75 threshold is an uncalibrated starting value; check actual relevance. If embedding initialization fails, `lexical_fallback` and a warning are shown, not falsely labeled hybrid.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Visit http://127.0.0.1:8000. Test a retail return, order cancellation, and a bank-card issuance question in Kazakh. The latter should be escalated with no API attempt. Check the displayed retrieval mode, LLM outcome, HTTP status and attempts. Old tickets are not recomputed.

## External evaluation

Leave the four previously downloaded JSONL files in `data/external/`. The evaluator intentionally uses the original fictional retail knowledge file, not your SQLite documents, to permit comparison. Real IT threads stay local-only. Other datasets may contain synthetic personal identifiers; review them before external calls.

```powershell
.\.venv\Scripts\python.exe evaluate_external.py --limit 20 --run-id smoke02
.\.venv\Scripts\python.exe evaluate_external.py --llm --limit 20 --run-id smoke02 --pause 10
```

For a larger test use a fresh ID, e.g.:

```powershell
.\.venv\Scripts\python.exe evaluate_external.py --llm --limit 200 --run-id full02 --pause 10
```

If interrupted or stopped by exhausted HTTP 429, resume using the same dataset, seed, limit, settings and code, plus `--resume`. A persistent JSONL checkpoint is written after each completed case; CSV/summary are updated periodically and at normal exit. A terminated process may lose CSV updates since the previous snapshot but the checkpoint is used on resume. The manifest checks dataset content, KB, code and relevant settings. Do not run two evaluators with the same run ID concurrently. `--continue-on-rate-limit` records exhausted HTTP 429 as failures instead of stopping. Retries and failed calls can consume quota; the report cannot measure usage for calls without provider usage fields. A ten-second pause is not a quota guarantee.

```powershell
.\.venv\Scripts\python.exe evaluate_external.py --llm --limit 200 --run-id full02 --pause 10 --resume
```

Output names: `data/external_results_llm_full02.csv`, `data/external_summary_llm_full02.json`, plus checkpoint/manifest. `complete` and `completed/planned` report completeness. Keep these local if they contain ticket text. Add these patterns to your existing `.gitignore` without discarding other entries:

```
.env
.venv/
data/external/
data/external_results_*
data/external_summary_*
data/evaluation_results.csv
data/*.sqlite3*
data/pilot_log.csv
```

## Implementation and known limitations

- Separate heuristic routing and generation, no LLM category override. Retail scope guard is heuristic, not comprehensive. Other sectors require their own scope and taxonomy.
- Bounded overlapping chunks, source ID and offset, conservative lexical retrieval, optional E5 reranking with local cached vectors. No full vector DB yet. Retrieval scores are not confidence probabilities.
- Groq strict JSON schema with supported/unsupported decision, source ID validation, fallback on invalid output, bounded retries for transient failures, HTTP status and sanitized provider error codes. Source ID validation does not prove factual grounding; operator review remains mandatory.
- SQLite schema and existing app API retained. UI adds diagnostic fields. Existing Telegram and WhatsApp adapters unchanged and not tested against real accounts.
- No real-company KB is included. Existing demo KB is intentionally fictional; replace it only with documents you have permission to process. No productivity or commercial claims are proven.
- Model weights and live Groq API are unavailable in the test environment. Semantic reranking is tested with mock scores, provider responses with mocks. Run actual hybrid+LLM tests on the user's machine.
- Sources: https://console.groq.com/docs/structured-outputs ; https://console.groq.com/docs/rate-limits ; https://huggingface.co/intfloat/multilingual-e5-small .
