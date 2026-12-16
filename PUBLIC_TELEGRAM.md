# Public Telegram demo (MVP 0.4)
Stop server. Overlay app.py and telegram_demo.py on existing MVP 0.4. Back up current files first. No new dependencies. Keep existing .env and database.
Set (replace existing entries; keep token secret):
TELEGRAM_DEMO_ENABLED=true
TELEGRAM_PUBLIC_ACCESS=true
TELEGRAM_ALLOWED_CHAT_IDS=
TELEGRAM_DEMO_ALLOW_LLM=false
Run start_sulpak.py normally. It binds to 127.0.0.1.
Anyone can open the bot in a private Telegram chat. First message or /start triggers an automatic educational/privacy notice, not an AI answer. Send a demo question at least five seconds later. Operator approves substantive responses, with DEMO disclaimer. Public-mode Telegram messages never go to Groq via draft(). No group support. Rate limits: one event per chat per five seconds, 30 accepted events per minute globally; excess messages are ignored, not queued. Welcome state and rate limits are in memory; a restart resets them. Telegram and local SQLite still process/store chat IDs and ticket messages. Do not expose operator panel or SQLite publicly. Turn off public access with TELEGRAM_PUBLIC_ACCESS=false and restore allowed IDs. Public demo is not production support; no automatic deletion workflow. No live Telegram calls verified. Python compilation and authorization helper checks only.
