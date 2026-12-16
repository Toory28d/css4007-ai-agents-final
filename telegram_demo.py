"""Private-chat Telegram demo with optional public access using the official Bot API. No public webhook."""
import argparse
import os
import logging
import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timezone
import httpx
from dotenv import load_dotenv

CHANNEL = 'telegram-demo'
COMPANY_DEMO = os.getenv('SUPPORTFLOW_PREVIEW') == '1'
DISCLAIMER = '\n\nDEMO SupportFlow AI — не официальный бот Sulpak. Остатки и заказы вымышлены. / Sulpak ресми боты емес. / Not an official Sulpak bot; stock and orders are simulated.'
if COMPANY_DEMO:
    DISCLAIMER = '\n\n🌿 Демо SupportFlow · Заказы не оформляются.'
STATUS = {'state': 'disabled'}
_pair_code = None
_pair_until = 0
_paired_chat = None
_pair_lock = threading.Lock()


def pairing():
    return COMPANY_DEMO and os.getenv('TELEGRAM_PAIRING') == 'true'


def pairing_status():
    global _pair_code, _pair_until
    if not pairing() or not enabled():
        return {}
    with _pair_lock:
        if _paired_chat:
            return {'paired': True}
        if STATUS.get('state') != 'polling' or not STATUS.get('username'):
            return {'paired': False}
        if not _pair_code or time.monotonic() >= _pair_until:
            _pair_code = secrets.token_urlsafe(24)
            _pair_until = time.monotonic() + 600
        return {'paired': False, 'pair_url': f"https://t.me/{STATUS['username']}?start={_pair_code}"}


def accept_pair(chat, text):
    global _pair_code, _paired_chat
    if not pairing() or not re.fullmatch(r'[1-9]\d*',chat):
        return False
    with _pair_lock:
        if not _pair_code or _paired_chat or time.monotonic() >= _pair_until:
            return False
        if not secrets.compare_digest(text.strip().encode(), ('/start '+_pair_code).encode()):
            return False
        _paired_chat, _pair_code = chat, None
        return True
# httpx INFO logs may include the credential-bearing request URL.
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)


def enabled():
    return os.getenv('MODE', 'demo') == 'demo' and os.getenv('TELEGRAM_DEMO_ENABLED', '').lower() == 'true'


def allowed():
    return {x.strip() for x in os.getenv('TELEGRAM_ALLOWED_CHAT_IDS', '').split(',') if re.fullmatch(r'[1-9]\d*', x.strip())}


def auto_enabled():
    return enabled() and os.getenv("TELEGRAM_AUTO_REPLY", "false").lower() == "true"


def public_mode():
    return os.getenv('TELEGRAM_PUBLIC_ACCESS', '').lower() == 'true'


def open_demo():
    return COMPANY_DEMO and public_mode() and not pairing()


def permitted(chat):
    if pairing():
        return _paired_chat is not None and chat == _paired_chat
    return bool(re.fullmatch(r'[1-9]\d*', chat)) and (public_mode() or chat in allowed())


def public_llm_enabled():
    if COMPANY_DEMO:
        import ai_chat
        return bool(enabled() and auto_enabled() and os.getenv('TELEGRAM_DEMO_ALLOW_LLM','').lower()=='true' and ai_chat.key())
    return (enabled() and public_mode()
            and os.getenv('TELEGRAM_DEMO_ALLOW_LLM', '').lower() == 'true'
            and os.getenv('ALLOW_EXTERNAL_LLM', '').lower() == 'true'
            and os.getenv('LLM_BASE_URL', 'https://api.groq.com/openai/v1').rstrip('/') == 'https://api.groq.com/openai/v1'
            and bool(os.getenv('LLM_API_KEY')) and bool(os.getenv('LLM_MODEL')))


WELCOME = (
    'Здравствуйте! Это независимый учебный бот SupportFlow AI. '
    'Не официальный сервис Sulpak. Цены сохранены из публичного каталога, '
    'остатки и заказы вымышлены. Сообщения и ID чата сохраняются локально '
    'и доступны оператору. По умолчанию вопросы обрабатываются локально. '
    'Не присылайте ФИО, телефоны, адреса, номера настоящих заказов и платежные данные. '
    'Для локального режима просто отправьте демонстрационный вопрос.'
)


CONSENT_NOTICE = (
    'Дополнительно доступна генерация через Groq: после /agree текст будущих '
    'вопросов и найденные публичные документы могут передаваться внешнему AI-провайдеру Groq. '
    'ID чата не включается в запрос к модели. Автоматическая маскировка не гарантирует '
    'полного обезличивания. Не отправляйте личные данные. /local — отключить AI и вернуться '
    'к локальному режиму. Разрешение действует до 24 часов или до перезапуска бота. '
    'Политика Groq: https://groq.com/privacy-policy/'
)


def token():
    t = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+', t):
        raise RuntimeError('Telegram token missing or invalid format')
    return t


class TelegramError(Exception):
    def __init__(self, code, retry_after=0):
        self.code = code
        self.retry_after = retry_after
        super().__init__(f'Telegram API error {code}')


def api(method, payload=None, timeout=15):
    # Never expose the URL, response body, or token in logs/errors.
    try:
        r = httpx.post(f'https://api.telegram.org/bot{token()}/{method}', json=payload or {}, timeout=timeout, follow_redirects=False)
        try:
            p = r.json()
        except ValueError:
            raise TelegramError(r.status_code) from None
        if not r.is_success or not p.get('ok'):
            raise TelegramError(p.get('error_code', r.status_code), p.get('parameters', {}).get('retry_after', 0))
        return p['result']
    except httpx.HTTPError:
        raise RuntimeError('Telegram network error') from None


def with_disclaimer(text):
    return text if text.endswith(DISCLAIMER) else text[:2000-len(DISCLAIMER)].rstrip() + DISCLAIMER


def send(recipient, text):
    if not enabled():
        raise RuntimeError('Telegram demo disabled')
    prefix, bot, chat = recipient.split(':')
    if prefix != 'tg' or bot != token().split(':')[0] or not permitted(chat):
        raise RuntimeError('Telegram recipient not authorized')
    if not text.endswith(DISCLAIMER):
        raise RuntimeError('Demo disclaimer required')
    api('sendMessage', {'chat_id': int(chat), 'text': text, 'link_preview_options': {'is_disabled': True}})
    return 'provider_accepted'


def worker(receive, stop, greeting=None):
    try:
        if not pairing() and not public_mode() and not allowed(): raise RuntimeError('Set TELEGRAM_ALLOWED_CHAT_IDS or TELEGRAM_PUBLIC_ACCESS=true first')
        me = api('getMe')
        bot = str(me['id'])
        STATUS.update(username=me.get('username', ''))
        if api('getWebhookInfo').get('url'):
            raise RuntimeError('Webhook already set; use a fresh demo bot')
    except Exception as e:
        STATUS.update(state='error', detail=str(e) if isinstance(e,(TelegramError,RuntimeError)) else type(e).__name__)
        print('Telegram demo:', STATUS['detail'], flush=True)
        return
    STATUS.update(state='connecting', detail='')
    offset = None
    recent = {}  # chat -> last accepted event (monotonic seconds)
    welcomed = {}  # chat -> time of welcome; reset on restart or after 24 hours
    global_events = deque()
    consent = {}  # Session start and context boundary per chat.
    local_only = set()
    llm_events = deque()

    def reserve_call():
        now = time.monotonic()
        while llm_events and now-llm_events[0] >= 60:
            llm_events.popleft()
        if len(llm_events)>=5:
            return False
        llm_events.append(now)
        return True
    while not stop.is_set():
        try:
            args = {'timeout': 10 if STATUS.get('state')=='polling' else 0, 'allowed_updates': ['message']}
            if offset is not None: args['offset'] = offset
            current_update = None
            updates = api('getUpdates', args, timeout=18)
            if stop.is_set():
                return
            STATUS.update(state='polling', detail='')
            for u in updates:
                current_update = int(u['update_id'])
                if stop.is_set(): return
                m = u.get('message') or {}; chat = str(m.get('chat', {}).get('id',''))
                text = m.get('text')
                if (m.get('chat', {}).get('type') == 'private' and isinstance(text,str)
                        and text.strip() and len(text)<=8000 and (permitted(chat) or accept_pair(chat,text))):
                    allow_llm = False
                    if public_mode() or COMPANY_DEMO:
                        now = time.monotonic()
                        while global_events and now - global_events[0] >= 60:
                            global_events.popleft()
                        # Bound memory; expired chats receive the welcome again.
                        if len(recent) >= 10000:
                            recent = {k:v for k,v in recent.items() if now-v < 60}
                        if len(welcomed) >= 10000:
                            welcomed = {k:v for k,v in welcomed.items() if now-v < 86400}
                        command = text.split()[0].split('@', 1)[0].lower()
                        # Revocation takes effect even when we cannot send an acknowledgement.
                        if command in ('/local', '/start'):
                            consent.pop(chat, None)
                        if open_demo() and command == '/local':
                            local_only.add(chat)
                        if len(global_events) >= 30 or (not COMPANY_DEMO and not command.startswith('/') and now - recent.get(chat, -1e10) < 5):
                            offset = int(u['update_id']) + 1
                            continue
                        global_events.append(now)
                        if not COMPANY_DEMO and not command.startswith('/'): recent[chat] = now
                        if command == '/start' or now - welcomed.get(chat, -1e10) >= 86400:
                            consent.pop(chat, None)
                            flow = ' Простые вопросы обрабатываются автоматически, сложные — оператором.' if auto_enabled() else ' Ответ поступит после проверки оператором.'
                            welcome, notice = WELCOME, CONSENT_NOTICE
                            if COMPANY_DEMO:
                                welcome = greeting() + '\n\nЭто демонстрация. Сообщения доступны оператору. Не присылайте личные данные.'
                                notice = ('/agree — включить ИИ. Ваши следующие вопросы и до четырёх последних пар реплик '
                                          'после согласия могут передаваться OpenAI. Согласие действует до 24 часов или перезапуска. '
                                          '/local — отключить ИИ. Без согласия доступны шаблоны и оператор.')
                                if open_demo():
                                    notice = ('ИИ отключён. /ai — включить.' if chat in local_only else
                                              'Можно сразу написать вопрос. OpenAI может обработать его и до четырёх последних пар реплик. '
                                              '/local — отключить ИИ до перезапуска бота.')
                            api('sendMessage', {'chat_id': int(chat), 'text': with_disclaimer(welcome + flow + ('\n\n' + notice if public_llm_enabled() else '')), 'link_preview_options': {'is_disabled': True}})
                            if len(welcomed) >= 10000:
                                welcomed.pop(next(iter(welcomed)))
                            welcomed[chat] = now
                            if command == '/start':
                                offset = int(u['update_id']) + 1
                                continue
                        if command == '/agree' or (open_demo() and command == '/ai'):
                            if public_llm_enabled():
                                local_only.discard(chat)
                                consent = {k:v for k,v in consent.items() if now-v[0] < 86400}
                                if len(consent) >= 10000 and chat not in consent:
                                    consent.pop(next(iter(consent)))
                                consent[chat] = (now, str(u['update_id']))
                                msg = 'AI-режим разрешён. Задайте демонстрационный вопрос без персональных данных. /local — отключить AI.'
                            else:
                                msg = 'AI-режим пока недоступен. Используется локальная обработка.'
                            api('sendMessage', {'chat_id': int(chat), 'text': with_disclaimer(msg), 'link_preview_options': {'is_disabled': True}})
                            offset = int(u['update_id']) + 1
                            continue
                        if command == '/local':
                            msg = ('ИИ отключён до перезапуска бота. /ai — включить снова.' if open_demo()
                                   else 'AI отключён для будущих сообщений. Используется локальная обработка.')
                            api('sendMessage', {'chat_id': int(chat), 'text': with_disclaimer(msg)})
                            offset = int(u['update_id']) + 1
                            continue
                        if command.startswith('/'):
                            offset = int(u['update_id']) + 1
                            continue
                        if open_demo() and chat not in local_only and (chat not in consent or now-consent[chat][0]>=86400):
                            if len(consent)>=10000:
                                consent.pop(next(iter(consent)))
                            consent[chat] = (now, str(current_update))
                        allow_llm = public_llm_enabled() and chat in consent and now-consent[chat][0] < 86400
                        if allow_llm and not COMPANY_DEMO:
                            allow_llm = reserve_call()
                    options = {'telegram_llm_consent': allow_llm}
                    if COMPANY_DEMO and allow_llm:
                        options['telegram_session'] = consent[chat][1]
                        options['reserve_call'] = reserve_call
                    receive(CHANNEL, f'{bot}:{chat}:{m["message_id"]}', f'tg:{bot}:{chat}', text, datetime.fromtimestamp(m['date'], timezone.utc).isoformat(), **options)
                offset = int(u['update_id']) + 1
        except TelegramError as e:
            # One visitor blocking the bot must not stop polling for everyone.
            if e.code == 403 and current_update is not None:
                offset = current_update + 1
                continue
            STATUS.update(state='error' if e.code in (401,403,409) else 'retrying', detail=str(e))
            if e.code in (401,403,409): return
            stop.wait(max(3, min(300, int(e.retry_after or 0))))
        except Exception as e:
            STATUS.update(state='retrying', detail=type(e).__name__)
            print('Telegram demo: retrying:',type(e).__name__,flush=True)
            stop.wait(5)


def start(receive, greeting=None):
    stop = threading.Event()
    if not enabled(): return stop, None
    STATUS.update(state='connecting', detail='')
    thread = threading.Thread(target=worker, args=(receive,stop,greeting), daemon=True, name='telegram-demo')
    thread.start()
    return stop, thread


def discover():
    """Inspect only private /start updates; does not acknowledge/consume them."""
    load_dotenv()
    me=api('getMe')
    if api('getWebhookInfo').get('url'): raise RuntimeError('Webhook already set; use a fresh demo bot')
    print('Bot:', '@'+me.get('username',''))
    updates=api('getUpdates', {'timeout':0,'allowed_updates':['message']})
    ids=sorted({str(m['chat']['id']) for u in updates if (m:=u.get('message',{})).get('chat',{}).get('type')=='private' and (m.get('text') or '').split(' ',1)[0]=='/start'})
    print('Private /start chat IDs:', ','.join(ids) if ids else 'None; send /start to your bot, then run again.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--discover',action='store_true'); args=parser.parse_args()
    if args.discover:
        try: discover()
        except Exception as e:
            print(str(e) if isinstance(e,(TelegramError,RuntimeError)) else type(e).__name__); raise SystemExit(1) from None
    else: parser.error('Use --discover, or run start_sulpak.py to start polling')
