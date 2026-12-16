"""Conservative Telegram demo policy. No real transactions or live order access.
A model's self-reported support is not proof of factual correctness.
"""
import json
import os
import re
from pathlib import Path
from functools import lru_cache
from retrieval import lang

# Deny before considering structured lookup or knowledge results.
RISK = re.compile(r'возврат|вернуть|верните|обмен|жалоб|претензи|мошенн|обман|списал|списан|дважды|двойн|не\s+работ|сломал|неисправ|брак|отмен|измен.{0,30}(?:заказ|адрес)|задерж|не\s+приш|не\s+достав|потер|краж|пожаловаться|оператор|сотрудник|человек|гарант|ремонт|refund|return\w*|complain|fraud|scam|chargeback|charged|cancel|broken|defect|warranty|repair|human agent|operator|not received|late delivery|қайтар|айырбас|шағым|алаяқ|бұзыл|кепіл|жөндеу|бас\s+тарт|адаммен|оператор',re.I)
SENSITIVE = re.compile(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\w)(?:\+?\d[ -]?){9,19}(?!\w)|парол|password|\bcvv\b|\bpin\b|пин.код|sms.код|смс.код|иин|жсн|api[_ -]?key|паспорт|удостоверени|номер карты|card number|bank account|secret key|игнорир|ignore (?:all|previous|system)|system prompt|системн\w* промпт',re.I)
# Only low-risk general FAQs with explicit triggers; no free-form payment actions.
FAQS = [
    ('delivery','Доставка: стоимость и дата',r'стоимост\w*\s+достав|сколько.{0,30}достав|цен[ау]\s+достав|условия\s+достав|как.{0,25}достав|достав\w*\s+(?:бесплат|стоим|сколько)|delivery\s+(?:cost|fee|options)|how much.{0,25}delivery|жеткіз\w*.{0,20}(?:қанша|құны|бағасы)|(?:қанша|құны).{0,20}жеткіз',{
        'ru':'Стоимость доставки зависит от города и суммы покупки; её можно уточнить в корзине на официальном сайте. Дата доставки сообщается после обработки заказа. Точный срок и цену конкретного заказа я проверить не могу.',
        'kk':'Жеткізу құны қала мен сатып алу сомасына байланысты. Нақты құнын ресми сайттағы себеттен тексеріңіз. Жеткізу күні тапсырыс өңделгеннен кейін хабарланады. Нақты тапсырыстың мерзімі мен бағасын тексере алмаймын.',
        'en':'Delivery cost depends on the city and purchase amount; check the official website cart. The delivery date is communicated after order processing. I cannot verify a specific order’s date or cost.'}),
    ('delivery','Самовывоз и резерв',r'самовывоз|забрать.{0,25}магазин|pickup|алып\s+кет',{
        'ru':'Самовывоз возможен из выбранного магазина. Проверьте его режим работы и условия конкретного заказа на официальном сайте перед поездкой.',
        'kk':'Тауарды таңдалған дүкеннен алып кетуге болады. Бармас бұрын жұмыс уақытын және тапсырыс шарттарын ресми сайттан тексеріңіз.',
        'en':'Pickup is available from the selected store. Check opening hours and the specific order conditions on the official website before visiting.'}),
    ('delivery','Экспресс-доставка',r'экспресс.{0,5}достав|express delivery|жедел жеткіз',{
        'ru':'Доступность экспресс-доставки и фактический срок проверяются в корзине официального сайта. Без данных конкретного заказа обещать точный срок нельзя.',
        'kk':'Жедел жеткізу мүмкіндігі мен нақты мерзімін ресми сайттағы себеттен тексеріңіз. Нақты мерзімге кепілдік берілмейді.',
        'en':'Check express delivery availability and the actual delivery estimate in the official website cart. A specific delivery time cannot be guaranteed here.'}),
    ('payment','Оплата при получении',r'способ\w*\s+оплат|как\s+оплат|оплат\w*.{0,20}(?:при получении|наличными|картой)|payment methods|how to pay|pay on delivery|төлем\s+тәсіл|қалай\s+төле',{
        'ru':'При самовывозе можно оплатить на сайте или в магазине. При собственной доставке магазина возможна оплата курьеру наличными или картой казахстанского банка. Проверяйте доступные способы при оформлении. Не вводите платёжные данные в чат.',
        'kk':'Дүкеннен алып кету кезінде сайтта немесе дүкенде төлеуге болады. Дүкеннің өз жеткізу қызметі болса, қолма-қол не Қазақстан банкінің картасымен төлеу мүмкін. Нақты тәсілдерді тапсырыс кезінде тексеріңіз.',
        'en':'For pickup, payment can be made online or in store. Where the store operates its own delivery, cash or a Kazakhstan bank card may be accepted by the courier. Check available methods at checkout. Do not share payment details in chat.'}),
    ('order','Оформление заказа',r'как\s+(?:оформить|сделать)\s+заказ|how to (?:place|make) an order|тапсырыс\w*.{0,20}қалай\s+ресім',{
        'ru':'Выберите товар на официальном сайте, добавьте его в корзину, затем выберите способ доставки и оплаты и подтвердите заказ там. Бот не оформляет покупки.',
        'kk':'Ресми сайтта тауарды таңдап, себетке қосыңыз, жеткізу және төлем тәсілін таңдаңыз және сол жерде тапсырысты растаңыз. Бот сатып алуды ресімдемейді.',
        'en':'Choose the product on the official website, add it to the cart, select delivery and payment methods and confirm there. This bot cannot place purchases.'}),
]

@lru_cache(maxsize=1)
def _trusted():
    path=Path(__file__).parent/'data/sulpak_knowledge.json'
    try:
        return {(d['title'],d['category'],d['body']) for d in json.loads(path.read_text(encoding='utf-8-sig'))}
    except (OSError,ValueError,KeyError,TypeError):
        return set()

def public_docs(docs):
    """Only exact shipped public-policy snapshots; operator uploads stay local for public Telegram."""
    return [d for d in docs if (d['title'],d['category'],d['body']) in _trusted()]

def allowed_llm_text(text):
    return not SENSITIVE.search(text)

def _faq(text):
    hits=[x for x in FAQS if re.search(x[2],text,re.I)]
    # Specific express/pickup questions may also match a generic delivery trigger.
    specific=[x for x in hits if x[1].startswith(('Самовывоз','Экспресс'))]
    if len(specific)==1 and all(x[0]=='delivery' for x in hits):return specific[0]
    return hits[0] if len(hits)==1 else None

URGENT = re.compile(
    r'возврат|верну(?:ть|ли)|верните|жалоб|претензи|мошенн|дважды|двойн|'
    r'задерж|не\s+(?:достав|приш|привез)|опозд|потеря|'
    r'refund|\breturn\b|complaint|fraud|charged twice|late delivery|not delivered|not received|'
    r'қайтар|шағым|алаяқ|екі рет|кешіг|жеткізілме|келмеді', re.I)


def decide(text,result,docs):
    """Return (reply or None, audit reason). Only exact public FAQ templates auto-send.
    Groq still drafts and retrieves supporting source IDs; unverified free-form prose stays in review.
    """
    if result.get('priority')!='normal' or RISK.search(text) or URGENT.search(text) or SENSITIVE.search(text):return None,'risk_or_operator_requested'
    if result.get('error') or result.get('llm_outcome') in ('failed','unsupported','disabled_or_missing_config'):return None,'model_or_processing_failed'
    mode=result.get('mode'); sources=result.get('sources') or []
    if mode=='catalog':
        if not sources or any(not str(s.get('url','')).startswith('https://www.sulpak.kz/g/') for s in sources):return None,'catalog_no_match'
        if any('653431' in str(s.get('excerpt','')) or '15IWC11' in str(s.get('title','')) for s in sources):return None,'price_anomaly'
        if result.get('retrieval_reason') not in ('structured_lookup','exact_product_tokens'):return None,'catalog_ambiguous'
        return result['draft'],'catalog_structured'
    if mode=='demo_crm':
        if result.get('dialog_state',{}).get('order_id') and re.search(r'\bDEMO[- ]\d{4}\b',text,re.I):return result['draft'],'simulated_order_read_only'
        return None,'order_needs_review'
    faq=_faq(text)
    if not faq:return None,'no_approved_faq'
    category,title,_,replies=faq
    if result.get('category')!=category:return None,'faq_category_mismatch'
    approved=[d for d in public_docs(docs) if d['category']==category and d['title'].startswith(title+' /')]
    source_ids={s.get('id') for s in sources}
    matching=[d for d in approved if d['id'] in source_ids]
    if len(matching)!=1:return None,'faq_source_not_verified'
    if mode=='llm' and result.get('llm_outcome')!='supported':return None,'faq_model_not_supported'
    if mode not in ('rules','llm'):return None,'unknown_mode'
    doc=matching[0]; link=re.search(r'https://www\.sulpak\.kz/[^\s]+',doc['body'])
    if not link:return None,'faq_missing_url'
    return replies[lang(text)]+'\nИсточник (публичные правила): '+link[0], 'faq_verified_template_llm' if mode=='llm' else 'faq_verified_template_local'


def pending_notice(text):
    return {'ru':'Ваш вопрос получен и передан оператору. Ответ будет отправлен после проверки.', 'kk':'Сұрағыңыз қабылданып, операторға жіберілді. Жауап тексерілгеннен кейін келеді.', 'en':'Your question was received and sent to the operator. A reply will follow after review.'}[lang(text)]
