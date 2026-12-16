# SupportFlow AI — Sulpak public-policy demo

Independent educational prototype. No affiliation or customer relationship with Sulpak is claimed. All documents are concise paraphrases of publicly published information, not internal files or customer conversations. Check original pages before any actual customer use and obtain the necessary rights and permission. Sources accessed 2026-12-10. Rules may change; conflicting delivery schedules and varying tariff thresholds were intentionally omitted. No live stock, order status, customer identity, CRM or payments are available. Do not collect card details, SMS codes or IDs in chat. The existing credit-related scope guard in MVP 0.2 may escalate instalment-related questions; we do not change it in this pack.

## Run (PowerShell, from SupportFlow root)
Extract this archive into the project root alongside app.py and agent.py. Existing .env and SQLite files remain unchanged. Stop any running server using Ctrl+C, then:

```powershell
.\.venv\Scripts\python.exe start_sulpak.py
```

Open http://127.0.0.1:8000 . The launcher forces demo mode and seeds a separate `data/supportflow_sulpak_demo.sqlite3` on first run. On subsequent runs, it keeps existing documents and tickets. It does not replace `data/knowledge.json`. To restore the original demo, stop this process and launch uvicorn as before. Keep the separate SQLite file out of Git. `.env` controls Groq and RAG settings as before. No new dependencies.

The twelve short passages contain source URLs in their bodies and multilingual search keywords; the factual passages are mainly in Russian, not full bilingual copies. The LLM can generate Kazakh responses; quality is not verified. No automated evaluation was run for this pack at the user's request.

## Source pages
- https://www.sulpak.kz/Article/225/dostavka_i_oplata
- https://www.sulpak.kz/kz/Article/225/dostavka_i_oplata
- https://www.sulpak.kz/Article/200/garantiya_i_vozvrat
- https://www.sulpak.kz/Article/11808/gid_pokupatelya
- https://www.sulpak.kz/kz/Article/327/gid_pokupatelya

## Example messages (illustrative only)
- Сколько стоит доставка в Актобе?
- Как долго хранится заказ при самовывозе?
- Можно ли вернуть исправный смартфон через 10 дней?
- Ноутбук перестал включаться. Что делать?
- Тауарды қалай қайтарамын?
- Где сейчас мой заказ? (the agent cannot know the live status)
