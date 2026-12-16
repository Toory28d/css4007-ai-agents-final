# SupportFlow AI 0.2 — Sulpak public catalog and demo inventory

Independent educational demonstration. Not affiliated with Sulpak. The five seed product snapshots were manually compiled from the publicly indexed official product/category pages observed on 2026-12-10. Actual prices can change. No private stock data is retrieved; the cities and stock quantities are simulated. No orders or stock reservations are created. Do not use this demo with real customers.

## Update in the existing project

Stop uvicorn. Extract this update into the project root (requires MVP 0.2 + Sulpak Knowledge update). It replaces `app.py`, `agent.py`, `start_sulpak.py`, `static/app.js`, and adds the catalog module and UI. It does not contain your .env, SQLite DB, or downloaded datasets. Keep these. For production use, obtain permission for the data and an official integration.

PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-catalog.txt
.\.venv\Scripts\python.exe scripts/scrape_sulpak.py --pages 1 --limit 15
.\.venv\Scripts\python.exe start_sulpak.py
```

Open http://localhost:8000/catalog and http://localhost:8000/. First run seeds the five records if a scrape has not created the catalog. An existing snapshot is never overwritten by the seed.

The scraper first reads robots.txt, checks permission for every public URL, throttles requests (at least 2 seconds), and stops for HTTP 401/403/429, redirects, unavailable robots.txt, or missing product links. It does not bypass anti-bot mechanisms. Inspect applicable site terms before running. The HTML parser was written from visible public page structure, not verified against raw live HTML here (network inaccessible). It skips ambiguous prices rather than guessing. When it skips or stops, send the terminal output. If collection is not permitted, use the seed or obtain a permitted data feed.

To expand once the small scrape succeeds:

```powershell
.\.venv\Scripts\python.exe scripts/scrape_sulpak.py --pages 3 --limit 60 --delay 3
```

`--limit` is max product page requests per category, not guaranteed record count. Existing rows are retained with their own observation timestamps; successfully re-read URLs are updated atomically. Run again for a new price snapshot. Older rows may be stale. Do not interpret the snapshot as complete current assortment.

Categories: smartphones, laptops, tv. Public sources:
- https://www.sulpak.kz/f/smartfoniy
- https://www.sulpak.kz/f/noutbuki
- https://www.sulpak.kz/f/led_oled_televizoriy

Price city: Almaty only. No inference about actual prices in other cities. Demo quantities in Almaty, Astana, Aktobe, Shymkent, Karaganda are reproducible pseudo-random integers between 0 and 35 derived from product URL and city; they do not change on refresh. About 22% probability of zero by construction, not observed business data.

## Agent

Product price, stock and specification requests use deterministic structured lookup (mode `catalog`), not Groq. This avoids invented prices and does not consume LLM tokens. Product/variant must match distinctive tokens, otherwise request clarification. If several products match, returns up to 5 candidates. General support questions still use existing RAG and Groq. Search is token-based; natural-language paraphrases, complex budgets and fuzzy product comparisons are not fully supported. Confirm drafts manually as before. Demo inventory lookup is enabled only through the Sulpak launcher, only in demo mode. Live mode is not supported by this data module.

Example: `Сколько стоит Samsung Galaxy S26 Ultra 512GB?` and `Есть ли iPhone 17 Pro Max в Актобе?`.

Catalog stored in `data/sulpak_catalog.json` (generated); starter in `data/sulpak_catalog_seed.json`. Do not publish scraped bulk snapshots without checking usage rights. Add generated catalog to .gitignore if necessary. No tests requested or performed against live Sulpak. No changes to messenger adapters.
