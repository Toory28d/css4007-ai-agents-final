# SupportFlow AI — MVP 0.1
**Автор проекта: Essaulov Denis.** Самостоятельный учебный MVP, не production SaaS.

## 1. Что делает проект
Единая очередь текстовых обращений Telegram/WhatsApp, классификация, поиск по базе знаний, черновик, ручное подтверждение/отклонение и аудит. В демо отправка симулируется, правила принадлежат вымышленному магазину. Реальные API реализованы отдельными адаптерами; проверки выполнены с имитацией провайдеров. Реальные аккаунты не подключались.

Стек: Python/FastAPI, SQLite, HTML/CSS/JS, httpx. Поиск по ключевым словам и частичному совпадению слов (не pgvector/semantic search), опциональная LLM через OpenAI-compatible Chat Completions. Оркестрация простыми Python-функциями, не LangGraph. Для одного разработчика выбран небольшой стек; PostgreSQL, React и LangGraph остаются вариантами следующей итерации.

## 2. Запуск Windows PowerShell
Распакуй ZIP, открой папку `SupportFlow_MVP` в PyCharm или PowerShell. Python 3.11–3.13.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Открой http://127.0.0.1:8000 . API: http://127.0.0.1:8000/docs .

В демо введите «Как вернуть товар?» или «Тапсырысым қайда?». Выберите канал. Откройте заявку, разверните источники, проверьте/измените ответ. Подтвердите: статус `simulated`, сообщение НЕ отправляется. Создайте ещё одну заявку и отклоните её. Добавьте документ через форму или загрузите TXT/MD/PDF (текстовый PDF, до 3 MB/30 страниц, без OCR). При отключённой LLM новые документы находятся, но черновик без заранее заданного ответа будет общим уточнением: оператор использует показанный источник.

Docker — альтернатива (не проверен сборкой здесь):
```powershell
Copy-Item .env.example .env
 docker compose up --build
```

## 3. Подключение LLM (необязательно)
В `.env` укажите `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `ALLOW_EXTERNAL_LLM=true`. Выберите модель, которая доступна вашему провайдеру и поддерживает Chat Completions. Например, для Groq base URL `https://api.groq.com/openai/v1`; модель выберите в консоли Groq. Не публикуйте ключи. При ошибке API или невалидном JSON система возвращается к правиловому черновику и показывает ошибку. Для расчёта стоимости задайте актуальные цены на 1 млн входных/выходных токенов в `LLM_INPUT_USD_PER_M`, `LLM_OUTPUT_USD_PER_M`. Стоимость считается по usage ответа API, не по придуманным числам. У некоторых провайдеров/моделей расход может включать и другие компоненты; это оценка.

LLM получает текст заявки и найденные документы; примитивная маскировка длинных номеров и e-mail не гарантирует обезличивание. Используйте только синтетические или разрешённые данные. Проверяйте договоры, законодательство, место хранения/обработки и права доступа до работы с реальными данными. Любой сгенерированный ответ требует проверки человеком; наличие ID источника не доказывает фактическую корректность.

## 4. Данные
- `data/knowledge.json`: 6 вымышленных правил магазина с RU/KK/EN ответами.
- `data/evaluation.jsonl`: 21 оригинальный синтетический тест. Эти случаи составлены вместе с правилами, поэтому не являются независимым benchmark.
- `data/SOURCES.md`: внешние источники, статус лицензий и происхождения.
- `scripts/download_datasets.py`: загрузка до 200 записей из каждого набора (можно изменить лимит). Нужны интернет и `datasets`.

```powershell
.\.venv\Scripts\python.exe -m pip install datasets
.\.venv\Scripts\python.exe scripts/download_datasets.py --limit 200
```
Файлы будут в `data/external/`. В этой среде загрузка не удалась (DNS недоступен), скрипт не проверен на реальных датасетах. Перед использованием проверьте схему, лицензию и персональные данные. Исторические обращения не следует импортировать в фактическую базу знаний магазина. Реальные документы бизнеса загружайте после согласия. Не выдавайте публичные правила других компаний за партнёрство.

## 5. Проверки
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluate.py
# после подключения LLM:
.\.venv\Scripts\python.exe evaluate.py --llm
```
Результаты `data/evaluation_results.csv`: эталонная категория, прогноз, язык, источники, машинная задержка, токены и стоимость, если задана. Внешний LLM-режим не проверялся. В тестах реальный вызов мессенджеров заменён заглушками.

Для оценки бизнеса используйте `data/pilot_log.csv` и `PILOT.md`. Не путайте задержку алгоритма с временем оператора.

## 6. Реальные каналы (только после локального теста)
Нужны согласованный тестовый аккаунт, HTTPS endpoint и секреты. Не публикуйте приложение в интернет как production: это учебный single-workspace MVP. Для отдельной компании используйте отдельный экземпляр и отдельную базу.

1. Остановите демо. Укажите `MODE=live`, новый `OPERATOR_PASSWORD` длиной >=16 (логин `operator`), оставьте `DB_PATH` unset для отдельной live DB. Заполните только необходимые секреты. Не используйте демо-документы в live. Загрузите разрешённые документы через панель. По умолчанию LLM отключена. Для внешних вебхуков требуется публичный HTTPS (reverse proxy с TLS; webhook paths only публичны, панель под HTTPS/auth, желательно VPN). Обычный localhost Meta/Telegram не достигнут.
2. Telegram: создайте бота через @BotFather, положите токен и случайный `TELEGRAM_WEBHOOK_SECRET` в `.env`, разрешённые символы A–Z, a–z, 0–9, `_` и `-`. После запуска HTTPS сервера зарегистрируйте webhook (в PowerShell подставьте свои значения локально):
```powershell
$token = 'YOUR_BOT_TOKEN'
$secret = 'YOUR_RANDOM_WEBHOOK_SECRET'
$url = 'https://YOUR_HOST/webhooks/telegram'
Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$token/setWebhook" -ContentType 'application/json' -Body (@{url=$url;secret_token=$secret;allowed_updates=@('message')} | ConvertTo-Json)
```
Откройте бота в личном чате, отправьте текст, подтвердите ответ в панели. Webhook проверяет `X-Telegram-Bot-Api-Secret-Token`. Токен не вставляйте в публичные логи.
3. WhatsApp: создайте приложение в Meta for Developers с WhatsApp Business Platform. Используйте тестовый номер и разрешённый тестовый телефон получателя. В `.env` заполните `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_VERIFY_TOKEN` (собственный случайный), `META_APP_SECRET` и `META_GRAPH_VERSION` (актуальная версия из панели Meta, например формат vXX.0). Настройте Callback URL `https://YOUR_HOST/webhooks/whatsapp` и Verify token, подпишитесь на `messages`, подключите приложение к WABA. Вебхук проверяет HMAC-SHA256 и phone number ID. Отправьте текст на тестовый номер; подтвердите в панели. Используются только обычные текстовые ответы внутри 24-часового окна обслуживания; шаблоны/платёжные функции не реализованы. Статус `provider_accepted` означает принятие API, а не гарантированную доставку.
4. При ошибке отправки статус `send_uncertain`; повторно автоматически не отправляем. Проверьте, дошло ли сообщение у провайдера. Учет фактической доставки, очередь повторов, восстановление зависших задач и шаблоны — следующий этап.

Официальная документация:
- Telegram: https://core.telegram.org/bots/api
- Meta: https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/
- Подписи: https://developers.facebook.com/docs/graph-api/webhooks/getting-started/
- OpenAI Chat Completions: https://platform.openai.com/docs/api-reference/chat/create

## 7. Что пока не реализовано
Регистрация организаций, изоляция нескольких организаций в одном процессе, отдельные роли операторов, платежи, масштабирование/фоновые очереди, история диалога по клиенту (каждое сообщение — отдельная заявка), вложения мессенджеров, CRM, семантический поиск, обработка сканов, полноценная защита PII, retention/deletion policies, доставка/повтор после сбоя. Live webhooks обрабатываются синхронно; LLM может задерживать ответ webhook, поэтому для production необходим durable queue. Не разворачивайте без доработок безопасности. Это рабочая локальная демонстрация, а не готовый коммерческий продукт.


### Windows UTF-8 fix / Groq

All bundled text files are read explicitly as UTF-8. If the old demo database contains garbled text, stop the server and rename `data/supportflow_demo.sqlite3` to a backup name before restarting. Do not reset a live database. New demo tickets will use the fresh database. Existing tickets remain in the backup. Preserve your `.env` and set `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-120b`, your own `LLM_API_KEY`, and `ALLOW_EXTERNAL_LLM=true` only for synthetic demo data or after a data-processing review. The demo mode simulates outgoing messages but can call a configured external LLM when a knowledge source is found.
