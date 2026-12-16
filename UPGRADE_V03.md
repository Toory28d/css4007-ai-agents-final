# SupportFlow AI 0.3 — independent retail demonstration

Requires the previous 0.2 + Sulpak knowledge and catalog updates. Unpack into the project root. No .env, SQLite, catalogue or external dataset is included or overwritten. Stop the server and back up the SQLite file first. Keep the existing dependencies and settings. Start with `python start_sulpak.py` as before. Health reports 0.3.0.

## Demo workflow
Use the same channel and customer ID in the operator form. Submit a question, inspect the draft, approve unchanged, then submit the follow-up. Changing the customer ID or channel isolates the conversation. Click New conversation to start from scratch. Context expires after 24 hours and is derived from the latest approved simulated reply, not an unapproved or rejected draft. Editing the answer invalidates structured product memory (we cannot infer which products the edited reply actually mentioned). History remains visible. This is bounded product memory, not unrestricted conversational memory across arbitrary topics. Only enabled for the independent Sulpak demo. Live webhook behavior remains unchanged; no real CRM or stock access.

Suggested sequence:
1. Посоветуйте смартфон до 300 тысяч тенге
2. А у второго какая батарея?
3. Есть в Актобе?
4. Сравни 650688 и 650684
5. Где мой заказ DEMO-1001?

Approve each answer before continuing. Catalog tools use local structured values directly. They support explicit product names/SKUs, basic price budgets and numbered references in Russian, Kazakh and English (pattern-based; not exhaustive). Recommendation is price-based, not a validated quality ranking. Comparison works for unambiguous exact variants or SKUs. Prices are dated snapshots for Almaty; no guarantees of current prices in other cities. SKU 653431 is flagged for manual review due to a suspicious snapshot price and excluded from budget recommendations only. The original price is not altered. Inventory is simulated and labelled. `DEMO-1001` through `DEMO-1004` are fictional orders accessible at /orders. There are no real customer records, refunds, reservations or order changes. Do not use this demonstration to represent Sulpak or send fictional stock/order details as real information.

## Limitations
This patch is based on the previous update archives, not any unshared local modifications. It does not enable live messenger integration. The existing policy RAG/Groq path is retained; general conversation and arbitrary references beyond product and order lookup are not implemented. No full automated benchmark was run at the user's request. Local smoke checks do not demonstrate commercial effectiveness.
