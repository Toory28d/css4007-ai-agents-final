# SupportFlow AI — MVP 0.6

**Looking for the CSS 4007 project?** Open the [Python triage agent on main](https://github.com/Toory28d/css4007-ai-agents-final/blob/main/README.md) for the code, tests and English defense materials. This branch contains the original SupportFlow application.

**Author:** Essaulov Denis. This educational prototype includes a [multi-company setup with PostgreSQL and registration](SAAS.md). Open the [local application](http://localhost:8140/) or the [owner dashboard](http://localhost:8140/owner). The instructions below cover the separate single-company demo.

## Quick demo

Install the dependencies in section 2, then run `python preview.py`. A temporary database contains a sample flower shop, a catalog and replies in Russian and Kazakh. The [dashboard](http://127.0.0.1:8137/) and [customer chat](http://127.0.0.1:8137/chat) stay available until you stop the process. Messaging integrations are off by default.

### Telegram demo

**Public mode.** Run `python preview.py --port 8138 --public-telegram` to answer anyone who messages the bot privately. Users can start without linking a chat or sending a consent command. If automatic replies and AI are enabled, the first question may incur OpenAI charges. Use `/local` to disable AI for that chat until restart and `/ai` to re-enable it. The bot ignores groups. All chats share limits of 30 messages and five OpenAI attempts per minute. Only one process should use the token.

The flower shop uses the `florist` filter. Simple questions about roses and tulips get catalog prices. Weather questions and unrelated messages receive a local prompt. These replies use no OpenAI tokens. To restore demo history, add `--resume backups/backup-name.sqlite3`. The preview loads its catalog and settings from `preview.py`.

**Private mode for one chat**

Run `python preview.py --port 8138 --telegram`. Long polling delivers **real replies** to a private chat without a public server URL. Use a token with no active webhook or other polling process. Open the [dashboard](http://127.0.0.1:8138/). The database is temporary. Omit both Telegram flags to keep messaging disabled.

Set `TELEGRAM_BOT_TOKEN` in `.env`. Select **Connect my Telegram** in the dashboard, then **Start** in Telegram. Keep the single-use link private. It expires after ten minutes. Only the linked private chat receives replies, regardless of `TELEGRAM_PUBLIC_ACCESS`. Link again after a restart. Automatic replies require `TELEGRAM_AUTO_REPLY=true` and Telegram enabled in company settings. Luna also requires `TELEGRAM_DEMO_ALLOW_LLM=true`, an OpenAI key and AI chat enabled.

After linking, send `/agree` to enable OpenAI. Until then, templates and human support remain available. Consent expires after 24 hours and resets on `/local`, a new `/start` or restart. Only messages from the current session enter the model request. After five eligible requests per minute, the bot handles further questions locally. It skips messages beyond the shared 30-message limit. Use synthetic data in the demo.

### OpenAI chat

Set `OPENAI_MODEL` in `.env` according to project access. The demo accepts `gpt-6-luna`, `gpt-5-nano` or `gpt-5.4-nano` and defaults to `gpt-6-luna`. Changing the model is a manual decision that can affect costs.

For the local preview, set `OPENAI_API_KEY` in `.env` and refresh the chat page. **A nonempty key enables paid requests in the preview regardless of `ALLOW_EXTERNAL_LLM`.** The preview reads the key without a restart. Try “Help me choose a gift for my mother,” then “Up to 15,000 tenge.” Exact rule matches stay local. Without a key or when the API fails, open-ended questions go to an operator.

For a standard launch, configure `OPENAI_API_KEY` and `ALLOW_EXTERNAL_LLM=true`, enable GPT-6 Luna and select the channel in company settings. Restart after editing environment variables. Keep the Groq key in `LLM_API_KEY`. Draft mode outside selected channels keeps its existing configuration.

[Pilot setup and deployment](DEPLOY.md)

## 1. What SupportFlow does
SupportFlow receives text tickets through Telegram and WhatsApp webhooks. Operators see the category, priority, sources and a draft response. They can edit and approve a reply or reject the ticket. The application logs their actions.

- In `demo` mode, the operator form simulates outbound messages. Customers use the separate `/chat` page, which can be embedded through `/widget.js`. Chat visitors can see operator replies even during a demo.
- The [Telegram demo](TELEGRAM_SETUP.md) sends **real messages** when `TELEGRAM_DEMO_ENABLED` is on. The [Sulpak rules](AUTOPILOT_V05.md) apply only to this demo. Configure your own rules under **Company and automatic replies**.
- In `live` mode, an operator approves replies unless the company explicitly enables an automatic rule. Run one process per SQLite file. After a restart, in-progress tickets return to manual review. Unfinished sends receive `send_uncertain`. Check the provider before retrying.
- Recognized returns, complaints and delivery delays go to the front of the review queue. Text matching can miss unusual wording.
- The browser tab retains edits during automatic refreshes and ticket changes. Reloading the page or closing the tab discards unsaved changes.

The application uses Python, FastAPI, SQLite, HTML, CSS, JavaScript and httpx. An optional external model connects through an OpenAI-compatible API.

## 2. Windows PowerShell setup
Extract the ZIP and open the project directory in PyCharm or PowerShell. Use Python 3.11–3.13.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open the [application](http://127.0.0.1:8000) or [API documentation](http://127.0.0.1:8000/docs).

Try “How do I return an item?” or “Where is my order?” in the demo form. Select a channel, open the ticket, expand the sources and review the draft. Approval sets the status to `simulated` without sending a message. Create another ticket and reject it. Add a document through the form or upload TXT, Markdown or a text-based PDF. The PDF limit is 3 MB and 30 pages. Scanned pages require separate OCR. With the model disabled, the system can retrieve a new document but may draft a generic clarification if no predefined answer exists. Use the displayed source to compose the reply.

Alternatively, use Docker. This setup has not been verified here.
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
```

## 3. Optional language model
Set `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` and `ALLOW_EXTERNAL_LLM=true` in `.env`. Select a model that supports Chat Completions. For Groq, use `https://api.groq.com/openai/v1` and choose a model in the provider console. Keep keys private. API failures or invalid JSON trigger a rule-based draft and an error notice. For cost estimates, set `LLM_INPUT_USD_PER_M` and `LLM_OUTPUT_USD_PER_M` to the provider’s prices per million tokens. The estimate uses reported token usage and may exclude other charges.

The model receives ticket text and retrieved documents. Basic masking of long numbers and email addresses cannot guarantee anonymity. Use synthetic or authorized data only. Review agreements, legal requirements, processing locations and access controls before using real records. Have a human verify generated replies, including those with source IDs.

## 4. Data
- `data/knowledge.json` contains six fictional shop policies with Russian, Kazakh and English replies.
- `data/evaluation.jsonl` contains 21 synthetic cases written alongside the rules. They cannot serve as an independent benchmark.
- `data/SOURCES.md` documents external sources, license status and provenance.
- `scripts/download_datasets.py` downloads up to 200 records per dataset by default. It requires internet access and the `datasets` package.

```powershell
.\.venv\Scripts\python.exe -m pip install datasets
.\.venv\Scripts\python.exe scripts/download_datasets.py --limit 200
```
Downloads go to `data/external/`. A previous DNS failure prevented verification on real datasets. Check the schema, license and personal information before use. Keep historical tickets out of the shop’s actual knowledge base. Obtain permission before uploading business documents. Public policies from other companies do not imply a partnership.

## 5. Tests and evaluation
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluate.py
# After configuring the model
.\.venv\Scripts\python.exe evaluate.py --llm
```
`data/evaluation_results.csv` records expected and predicted categories, language, sources, processing latency, tokens and estimated cost when configured. The external model evaluation remains unverified. Tests use messaging stubs.

Use `data/pilot_log.csv` and `PILOT.md` for business evaluation. Measure operator time separately from processing latency.

## 6. Live channels after local testing
Use an authorized test account, an HTTPS endpoint and private credentials. This single-workspace demo needs additional safeguards before public deployment. Use a separate instance and database for each business.

1. Stop the demo. Set `MODE=live` and a fresh `OPERATOR_PASSWORD` of at least 16 characters for the `operator` login. Leave `DB_PATH` unset to use a separate live database. Configure only necessary secrets. Upload authorized documents through the dashboard and keep demo documents out of live mode. The model is disabled by default. External webhooks need public HTTPS. Use a reverse proxy with TLS, expose only webhook paths and protect the dashboard with authentication and preferably a VPN. Meta and Telegram cannot reach localhost directly.
2. Create a Telegram bot through @BotFather. Store the token and a random `TELEGRAM_WEBHOOK_SECRET` in `.env`. The secret may contain letters A–Z and a–z, digits, `_` and `-`. After starting the HTTPS server, register the webhook with your own values locally.
```powershell
$token = 'YOUR_BOT_TOKEN'
$secret = 'YOUR_RANDOM_WEBHOOK_SECRET'
$url = 'https://YOUR_HOST/webhooks/telegram'
Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$token/setWebhook" -ContentType 'application/json' -Body (@{url=$url;secret_token=$secret;allowed_updates=@('message')} | ConvertTo-Json)
```
Open the bot in a private chat, send a message and approve the response in the dashboard. The webhook checks `X-Telegram-Bot-Api-Secret-Token`. Keep the bot token out of public logs.
3. Create a WhatsApp Business Platform app in Meta for Developers. Use a test number and an approved recipient. Configure `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, a random `WHATSAPP_VERIFY_TOKEN`, `META_APP_SECRET` and `META_GRAPH_VERSION` in `.env`. Use the version shown in the Meta dashboard. Set the callback to `https://YOUR_HOST/webhooks/whatsapp`, provide the verification token, subscribe to `messages` and connect the app to the WhatsApp Business Account. The webhook checks HMAC-SHA256 and the phone number ID. Send text to the test number and approve the reply. The implementation supports ordinary text within the 24-hour service window. Templates and payments are unavailable. The `provider_accepted` status confirms API acceptance only.
4. If sending fails, the application records `send_uncertain` and skips automatic retries. Check delivery with the provider. Delivery tracking, retry queues, stalled task recovery and templates remain future work.

### Official documentation
- Telegram: https://core.telegram.org/bots/api
- Meta: https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/
- [Webhook signatures](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/)
- OpenAI Chat Completions: https://platform.openai.com/docs/api-reference/chat/create

## 7. Single-workspace demo limitations
The standalone demo lacks organization registration and isolation, separate operator roles, payments, background queues, per-customer conversation history, messaging attachments, CRM integration, semantic search and OCR. Each message creates a separate ticket. Personal data protection, retention, deletion and delivery recovery need further work. Live webhooks run synchronously, so a slow model can delay the response. Introduce a durable queue and complete a security review before production deployment.


### Windows UTF-8 fix / Groq

All bundled text files are read explicitly as UTF-8. If the old demo database contains garbled text, stop the server and rename `data/supportflow_demo.sqlite3` to a backup name before restarting. Do not reset a live database. New demo tickets will use the fresh database. Existing tickets remain in the backup. Preserve your `.env` and set `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-120b`, your own `LLM_API_KEY`, and `ALLOW_EXTERNAL_LLM=true` only for synthetic demo data or after a data-processing review. The web demo form simulates outgoing messages but can call a configured external LLM when a knowledge source is found.
