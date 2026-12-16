"""One business per SQLite database. Only explicitly published replies can leave automatically."""
from collections import deque
import hashlib
import re
import threading
import time
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

import autopilot
from retrieval import lang

CHANNELS = ('web', 'telegram', 'whatsapp')
SCHEMA = """
CREATE TABLE IF NOT EXISTS business(id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS conversation_idx ON tickets(channel,recipient,id);
CREATE INDEX IF NOT EXISTS audit_ticket_idx ON audit(ticket_id,id);
"""


class Answer(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=15)
    reply: str = Field(min_length=1, max_length=1800)


class Product(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: int = Field(gt=0, le=999_999_999)


class Profile(BaseModel):
    florist: bool = False
    conversational_ai: bool = False
    name: str = Field(default='SupportFlow', min_length=1, max_length=80)
    greeting: str = Field(default='Здравствуйте! Чем можем помочь?', max_length=400)
    channels: list[Literal['web','telegram','whatsapp']] = Field(default_factory=list)
    answers: list[Answer] = Field(default_factory=list, max_length=100)
    products: list[Product] = Field(default_factory=list, max_length=500)


def normalize(text):
    return ' '.join(text.casefold().replace('ё','е').split()).rstrip(' .!?')


def risky(text):
    return any(p.search(text) for p in (autopilot.URGENT, autopilot.RISK, autopilot.SENSITIVE)) or re.search(
        r'достав|курьер|жеткіз|delivery|плат[её]ж|спор|төлем|payment|адрес|address|отказ|refund|charge', text, re.I)


def validate(profile):
    if not profile.name.strip() or not profile.greeting.strip():
        raise HTTPException(422, 'Укажите название и приветствие')
    seen = set()
    for product in profile.products:
        if not product.name.strip() or '\n' in product.name or '|' in product.name:
            raise HTTPException(422, 'Проверьте названия товаров')
    for item in profile.answers:
        if not item.reply.strip():
            raise HTTPException(422, 'Пустой текст ответа')
        for phrase in item.questions:
            key = normalize(phrase)
            if not key or len(phrase)>200 or risky(phrase):
                raise HTTPException(422, 'Пустой, слишком длинный или требующий оператора вопрос')
            if key in seen:
                raise HTTPException(422, 'Вопрос повторяется в правилах')
            if '{budget}' in key and (not profile.products or key.count('{budget}') != 1
                                      or len(key.replace('{budget}','').strip()) < 3
                                      or len(item.reply)>1300):
                raise HTTPException(422, 'Для подбора нужны товары, вопрос с одним {budget} и ответ до 1300 символов')
            seen.add(key)


def load(conn):
    row = conn.execute('SELECT config FROM business WHERE id=1').fetchone()
    return Profile.model_validate_json(row['config']) if row else Profile()


FLOWERS = {
    'rose': r'\b(?:роз(?:а|ы|у|е|ой|ами|ах)?|раушан\w*|roses?)\b',
    'tulip': r'\b(?:тюльпан\w*|қызғалдақ\w*|tulips?)\b',
}
SHOP_TOPIC = re.compile(
    r'\b(?:букет|цвет(?:ы|ок|ов|оч|ам|а)|флорист|композиц|пион|ромаш|лили|хризантем|орхиде|'
    r'подар|дарить|мам|девуш|жен[аеы]|свад|рождени|свидани|юбиле|повод|открытк|упаков|'
    r'магазин|самовывоз|открыт|режим|работае|график|заказ|оформ|купить|наличи|ассортимент|'
    r'каталог|вариант|выбрать|подбер|подобр|посовет|рекоменд|стоит|цен[аыу]|бюджет|дешев|дороже|'
    r'недорог|скидк|тенге|красн|белы|розов|нежн|шт[у.]|гүл|шоқ|тапсырыс|арзан|сыйлық|баға|'
    r'қанша|ұсын|таңда|теңге|анаға|bouquet|flower|price|cost|budget|gift|order|buy|recommend|cheapest)'
    r'|₸|^(?:до |за |от )?\d{1,6}(?: \d{3})?(?:к| тг| тыс)?$')


FLOWER_REDIRECT = {
        'ru':'Я помогаю выбрать букет и оформить заказ. Напишите, какие цветы вам нравятся или на какую сумму подобрать букет.',
        'kk':'Гүл шоғын таңдауға және тапсырыс беруге көмектесемін. Қандай гүл ұнайды немесе бюджетіңіз қанша?',
        'en':'I can help you choose a bouquet or place an order. Which flowers or budget do you have in mind?',
}


def flower_reply(profile, key):
    """Keep unrelated messages outside the model in the florist demo."""
    language = lang(key)
    redirect = FLOWER_REDIRECT[language]
    if re.search(r'\b(?:погод|прогноз|гороскоп|анекдот|футбол|политик|биткоин|курс валют|weather|ауа[ -]?рай)',key):
        return redirect
    if re.fullmatch(r'(?:спасибо|благодарю|рахмет|thanks|thank you)',key):
        return {'ru':'Пожалуйста! 🌿','kk':'Оқасы жоқ! 🌿','en':'You’re welcome! 🌿'}[language]
    for pattern in FLOWERS.values():
        if not re.search(pattern,key):
            continue
        if re.fullmatch(r'(?:(?:привет|здравствуйте)[.,! ]+)?(?:(?:а|у вас|есть|какие|сколько|стоят|цена на|покажи|ли) )*'
                        + pattern + r'(?: (?:есть|у вас|в наличии|стоят|бар ма|бар))*',key):
            items = [p for p in profile.products if re.search(pattern,normalize(p.name))]
            if items:
                title = {'ru':'В каталоге','kk':'Каталогта','en':'In our catalog'}[language]
                return '\n'.join([title]+[f"• {p.name} — {p.price:,} ₸".replace(',', ' ') for p in items[:3]])
        return None
    if SHOP_TOPIC.search(key) or any(normalize(p.name.split('·')[0]) in key
                                    for p in profile.products if len(p.name.split('·')[0].strip())>=3):
        return None
    return redirect


OFF_TOPIC_QUESTION = re.compile(
    r'\b(?:погод(?:а|у|е|ой|ы)|прогноз погод\w*|гороскоп\w*|анекдот\w*|'
    r'weather|tell me a joke|ауа[ -]?рай\w*)\b'
)
SUPPORT_CONTEXT = re.compile(
    r'\b(?:заказ|товар|купить|цен[аыу]|стоимост|наличи|работае|гаранти|'
    r'order|product|buy|price|stock|тапсырыс|баға|тауар)\w*'
)
TOPIC_REDIRECT = {
    'ru': 'Я помогаю с вопросами о товарах, услугах и заказах.',
    'kk': 'Мен тауарлар, қызметтер және тапсырыстар туралы сұрақтарға жауап беремін.',
    'en': 'I can help with questions about products, services and orders.',
}


def match(profile, channel, text):
    if channel not in profile.channels or risky(text):
        return None
    key = normalize(text)
    if channel == 'telegram' and key == '/start':
        return profile.greeting
    for item in profile.answers:
        if any(normalize(phrase) == key and '{budget}' not in phrase.lower() for phrase in item.questions):
            return item.reply
    for item in profile.answers:
        for phrase in item.questions:
            left, marker, right = normalize(phrase).partition('{budget}')
            if not marker:
                continue
            amount = re.fullmatch(re.escape(left) + r'([1-9]\d{0,2}(?: ?\d{3}){0,2})' + re.escape(right), key)
            if amount:
                limit = int(amount[1].replace(' ', ''))
                options = sorted((p for p in profile.products if p.price <= limit),
                                 key=lambda p: p.price, reverse=True)[:3]
                if not options:
                    return None
                lines = [f"• {p.name} — {format(p.price, ',').replace(',', ' ')} ₸" for p in options]
                return item.reply + '\n' + '\n'.join(lines)
    if profile.florist:
        return flower_reply(profile,key)
    if (profile.conversational_ai and OFF_TOPIC_QUESTION.search(key)
            and not SUPPORT_CONTEXT.search(key)
            and not any(normalize(p.name) in key for p in profile.products)):
        return TOPIC_REDIRECT.get(lang(key), TOPIC_REDIRECT['ru'])
    return None


def metrics(conn):
    seconds = ("greatest(0,extract(epoch FROM (sent_at::timestamptz-created_at::timestamptz)))"
               if getattr(conn,'postgres',False) else "max(0,(julianday(sent_at)-julianday(created_at))*86400)")
    rows = conn.execute(f"""
        SELECT channel, count(*) AS total, sum(CASE WHEN status='review' THEN 1 ELSE 0 END) AS waiting,
          sum(CASE WHEN priority='high' AND status='review' THEN 1 ELSE 0 END) AS urgent,
          sum(CASE WHEN status='provider_accepted' AND approved_at IS NULL THEN 1 ELSE 0 END) AS automatic,
          sum(CASE WHEN status='send_uncertain' THEN 1 ELSE 0 END) AS uncertain,
          sum(CASE WHEN status='provider_accepted' THEN 1 ELSE 0 END) AS answered,
          sum(CASE WHEN status='provider_accepted' AND sent_at IS NOT NULL THEN
             {seconds} ELSE 0 END) AS seconds
        FROM tickets GROUP BY channel ORDER BY total DESC""").fetchall()
    totals = {k:sum(r[k] or 0 for r in rows) for k in
              ('total','waiting','urgent','automatic','uncertain','answered','seconds')}
    totals['avg_seconds'] = round(totals.pop('seconds')/totals['answered']) if totals['answered'] else None
    return dict(**totals, channels=[dict(channel=r['channel'], total=r['total']) for r in rows])


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    request_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{16,64}$')


_events = {}
_lock = threading.Lock()


def visitor(request: Request, writing=False):
    key = request.headers.get('x-chat-key','')
    if not re.fullmatch('[a-f0-9]{64}',key):
        raise HTTPException(401,'Missing chat key')
    now = time.monotonic()
    bucket = (request.path_params.get('shop'),request.client.host if request.client else '', writing)
    with _lock:
        if len(_events)>=4096:
            for k in list(_events):
                if _events[k][-1] <= now-60:
                    del _events[k]
            if len(_events)>=4096 and bucket not in _events:
                raise HTTPException(429,'Busy')
        events = _events.setdefault(bucket, deque())
        while events and events[0]<=now-60:
            events.popleft()
        if len(events)>=(15 if writing else 180):
            raise HTTPException(429,'Too many requests')
        events.append(now)
    return 'web:'+hashlib.sha256(key.encode()).hexdigest()
