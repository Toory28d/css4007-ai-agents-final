# SupportFlow AI 0.5 — Telegram autopilot

Install over the **Telegram Groq Update** (MVP 0.4) in the project root. Stop the current server, back up the local SQLite file, and replace only the files in this ZIP. This archive contains no token, `.env`, SQLite database or catalog. No new dependencies.

Add or change the following settings in the existing `.env` (do not duplicate keys):

```dotenv
TELEGRAM_DEMO_ENABLED=true
TELEGRAM_PUBLIC_ACCESS=true
TELEGRAM_DEMO_ALLOW_LLM=true
TELEGRAM_AUTO_REPLY=true
ALLOW_EXTERNAL_LLM=true
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
```

Retain `TELEGRAM_BOT_TOKEN`, `LLM_API_KEY` and existing RAG configuration. Start with:

```powershell
.\.venv\Scripts\python.exe start_sulpak.py
```

Open http://localhost:8000/ and send `/start`, then `/agree` (optional for consent to Groq). Try:

- `Посоветуйте игровой ноутбук до 600 000 тенге.` — structured catalog answer, automatic if found. Discrete GPU filter; not a gaming-performance benchmark.
- `А есть в Актобе?` — previous delivered catalog context, simulated stock.
- `Сколько стоит доставка?` — general FAQ, automatic only when the selected source matches the shipped public-policy snapshot. Groq can draft with consent, but the final automatic text is a fixed source-grounded template. Free-form model text is visible to the operator and is not automatically published.
- `Какие условия возврата товара?` — pending notice and manual review.
- `Где заказ DEMO-1001?` — read-only simulated order lookup.

If no trustworthy source is found, a model call fails, the result is ambiguous, the text matches risk markers, or a reply is too long, the ticket remains in `review` and the bot attempts to send a handoff notification. Auto-sent tickets use the existing `provider_accepted` status, with `auto_approved` in audit and an `auto_reason` in metrics. `provider_accepted` means Telegram accepted the API request, not proof of reading. If a send is uncertain, check Telegram before any manual resend; no automatic retry of uncertain delivery. Existing pending tickets are NOT sent automatically on upgrade. Only new Telegram demo messages are eligible. Disable auto-reply with `TELEGRAM_AUTO_REPLY=false` and restart.

Consent remains per chat and expires after 24 hours or restart. `/local` revokes it. Public Telegram sends only exact shipped public-policy documents to Groq, not operator-uploaded documents. Sensitive-text detection is heuristic, not complete anonymization. No real orders, transactions, inventory or official Sulpak affiliation. Operator panel remains bound to localhost. Public rate limits are unchanged (30 accepted events/min total, 5 seconds per chat for ordinary messages; up to 5 public AI candidates/min, excluding retries). Rate-limited messages can be dropped; this demo is not a production queue.

Verification: Python compilation, JavaScript syntax check, and local mocked integration checks of catalog budget+GPU, follow-up stock, refund review, delivery FAQ in model/local modes, disputed charge, unknown query, user isolation, and duplicate suppression. Real Groq/Telegram calls and embedding weights were not exercised. No full benchmark was run.
