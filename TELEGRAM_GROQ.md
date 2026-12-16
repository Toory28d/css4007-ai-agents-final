# Public Telegram + Groq (MVP 0.4 update)
Overlay these two Python files on the public Telegram version. Keep existing database, catalog, environment and static assets. No new packages.

Set or replace keys in `.env` (keep existing secret values):
```
TELEGRAM_DEMO_ENABLED=true
TELEGRAM_PUBLIC_ACCESS=true
TELEGRAM_DEMO_ALLOW_LLM=true
ALLOW_EXTERNAL_LLM=true
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
```
`LLM_API_KEY` must be set to your existing Groq key; `TELEGRAM_BOT_TOKEN` must be set. Run `start_sulpak.py`. The operator panel remains on 127.0.0.1. In Telegram send `/start`, then `/agree`, then a synthetic policy question, waiting at least 5 seconds between events. `/local` revokes permission for future messages. Permission is per chat, in memory, expires within 24 hours or at restart; `/start` resets it. Without opt-in the public bot stays local. Chat IDs are not sent to Groq by the existing agent; text and retrieved documents are, with best-effort masking (not full anonymization). Never send personal data or secrets. Local SQLite still stores messages and chat IDs; no automatic deletion workflow. Keep the operator panel private. This is an independent demo, not official Sulpak support.

Catalog/CRM/dialogue lookups stay deterministic; Groq is called only if a policy question reaches `draft()` with relevant RAG sources and the provider is configured. Every substantive reply still requires operator approval. In ticket metrics inspect `mode`, `llm_outcome`, `http_status`, `api_attempts` and `telegram_llm_allowed`. Five public AI-eligible messages per minute globally (including local lookups that qualify; retries may increase actual API calls); beyond this the bot falls back to local processing. Existing public event limits still apply. Actual Groq/Telegram network calls have not been verified. Python syntax and mocked polling opt-in/isolation/revocation verified.
