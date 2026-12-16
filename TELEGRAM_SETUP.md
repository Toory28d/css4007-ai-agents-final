# SupportFlow AI MVP 0.4 — private Telegram demo

Overlay for MVP 0.3 (including the previous Sulpak knowledge/catalog upgrades).
Stop the server, back up SQLite, unzip into the existing project. No new dependencies.
No .env, database, catalog or customer records in this archive.

## Set up a NEW demo bot
1. In Telegram open https://t.me/BotFather, send `/newbot`, select a name and unique username ending in `bot`. Do not impersonate Sulpak. Keep its token secret.
2. In the existing `.env` add/replace:

```
TELEGRAM_BOT_TOKEN=YOUR_TOKEN
TELEGRAM_DEMO_ENABLED=false
TELEGRAM_ALLOWED_CHAT_IDS=
TELEGRAM_DEMO_ALLOW_LLM=false
```

3. Open your own bot and send `/start`. Stop other polling instances before discovery.
4. Run ` .\.venv\Scripts\python.exe telegram_demo.py --discover ` from the project root (without backticks). Copy your own private chat ID only into `TELEGRAM_ALLOWED_CHAT_IDS`. Multiple consenting demo testers can be separated by commas. Discovery does not acknowledge messages. Never share your token.
5. Set `TELEGRAM_DEMO_ENABLED=true`. Keep `TELEGRAM_DEMO_ALLOW_LLM=false` for local-only policy drafting. For synthetic test messages only, you can opt in with `TELEGRAM_DEMO_ALLOW_LLM=true` (also requires existing ALLOW_EXTERNAL_LLM=true and Groq settings). Do not send personal data; the demo stores messages and chat IDs in SQLite; Groq redaction is not a guarantee of anonymization. Test participants should be told about the demo and any external processing in advance.
6. ` .\.venv\Scripts\python.exe start_sulpak.py ` (without backticks). Open http://127.0.0.1:8000. Use a single process, no reload, no multiple workers. Keep the operator interface on localhost; optionally set OPERATOR_PASSWORD in .env (operator username `operator`).
7. Send a question to the bot. Select the ticket with channel `telegram-demo`, verify text and source, retain the DEMO disclaimer, approve. The real Telegram API is called only after approval. `provider_accepted` means accepted by API, not read by recipient. `send_uncertain` means check Telegram manually; never blindly retry. Reject sends nothing.

Suggested examples: `Посоветуйте смартфон до 300 тысяч тенге`, `А у второго какая батарея?`, `Есть в Актобе?`, `Где заказ DEMO-1001?`, `Как вернуть товар?`. Approve unchanged answers before the next turn to retain structured context. Stock and orders are fictional, prices are saved snapshots for Almaty. No real Sulpak integration.

## Troubleshooting
- No tickets: check allowed ID, send private text, look at Telegram status in header or `/api/telegram/status`. Unknown chat IDs and group/media messages are ignored.
- 401: check token, never paste it into logs/chat/GitHub. 409: stop other polling clients. Existing webhook: use a fresh demo bot; this software does not delete webhooks.
- `retrying`: network/provider error; rate limits honored up to 300s per wait. Restart if startup connection fails.
- No public server, webhook or ngrok needed. The bot stops when the Python process stops. Telegram may redeliver unacknowledged updates; SQLite deduplicates by bot/chat/message ID. Long polling offset kept in memory.
- `telegram-demo` is distinct from simulated `demo-telegram` and live webhook `telegram`. Live-mode WhatsApp and Telegram webhooks unchanged. No customer support production deployment in this release.

## Verification
Python compilation and a local FastAPI smoke check with mocked Telegram API passed: duplicate message suppression, no send before approval, disclaimer validation, exact recipient, repeat approval blocked, conversation memory. No real API calls made; no bot token available. No full regression or LLM benchmark run.

Official API: https://core.telegram.org/bots/api ; bot creation: https://core.telegram.org/bots/tutorial
