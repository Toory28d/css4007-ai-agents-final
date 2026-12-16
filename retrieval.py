"""Conservative retail retrieval: lexical routing, optional local E5 reranking.
Scores are heuristics, not probabilities. No external embedding service.
"""
import os, re, unicodedata, threading
from functools import lru_cache

CATEGORIES=('delivery','returns','payment','order','warranty','availability','other')
STOP=set('и в на по с за из у мне мой как что это ли не номер хочу можно пожалуйста the a to is my i can please do of for and in you мне қай қалай мен бұл ма ме үшін және демо demo оператор сотрудник customer support магазин товар item product'.split())

def words(s):
    s=unicodedata.normalize('NFKC',s).casefold().replace('ё','е')
    return [w for w in re.findall(r'[^\W\d_]+',s,re.UNICODE) if w not in STOP and len(w)>1]

def lang(s):
    s=s.casefold()
    if re.search('[әғқңөұүһі]',s) or re.search(r'\b(тапсырыс\w*|тауар\w*|телефонды|болама|болады|барма|калай|канша|кайда|керек|беруге|алуга|жане|сиз|салем)\b',s): return 'kk'
    return 'ru' if re.search('[а-яё]',s) else 'en'

# Strong retail actions outweigh generic payment/order vocabulary.
PATTERNS={
 'returns':r'возврат|вернут|вернуть|возвращ|обмен|қайтар|айырбас|\brefund\w*|\breturn\w*|\bexchange\w*',
 'order':r'отмен\w*\s+заказ|cancel\w*\b.{0,60}\border|\border\b.{0,35}\bcancel|тапсырыс\w*.{0,35}(?:жою|бас тарт)|статус\w*\s+заказ|отслед|отслеж|где.{0,30}заказ|тапсырыс\w*.{0,30}қайда|\btrack\w*|\bparcel\b|\border status\b|where.{0,35}\border',
 'delivery':r'достав|курьер|самовывоз|жеткіз|тасымал|\bshipping\b|\bdelivery\b|\bcourier\b',
 'payment':r'оплат|платеж|платёж|списал|списан|двойн|төлем|ақша.{0,20}алын|\bpayment\w*|\bcharged\b|\bbilling\b|\bpay\b',
 'warranty':r'гарант|ремонт|сломал|неисправ|кепіл|жөндеу|бұзыл|\bwarranty\b|\brepair\w*|\bbroken\b|\bdefect\w*',
 'availability':r'наличи|в наличии|қолда бар|қоймада|\bin stock\b|\bavailable\b',
}
# Scope guard for the retail demo, not a general banking/telecom classifier.
OUTSIDE=r'банковск\w*\s+карт\w*|кредит\w*|депозит\w*|ипотек\w*|роуминг\w*|сим.карт\w*|bank account|credit score|\bloan\w*|\bdeposit\b|\b(?:roaming|esim|sim card)\b|несие|депозит|банк\w*\s+карт\w*|картам.{0,30}(?:дайын|шығар)|карта\w*.{0,25}дайын|роуминг|\bжсн\b'
CANCEL=r'отмен\w*\s+заказ|cancel\w*\b.{0,60}\border|\border\b.{0,35}\bcancel|тапсырыс\w*.{0,35}(?:жою|бас тарт)'

def category_hint(text):
    s=text.casefold()
    if re.search(CANCEL,s): return 'order'
    for cat,pat in PATTERNS.items():
        if re.search(pat,s): return cat
    return None

def chunks(doc):
    body=doc['body']; step=1000
    # Preserve a bounded passage and exact document ID for citation.
    for i in range(0,len(body),step):
        yield dict(doc,body=body[max(0,i-150):i+step],chunk_offset=max(0,i-150))

_model_lock=threading.RLock()
@lru_cache(maxsize=1)
def _model(name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name,device=os.getenv('RAG_DEVICE','cpu'),trust_remote_code=False)

@lru_cache(maxsize=8)
def _vectors(name, passages):
    return _model(name).encode(list(passages),normalize_embeddings=True,show_progress_bar=False)

def semantic_scores(query,docs):
    name=os.getenv('RAG_EMBEDDING_MODEL','intfloat/multilingual-e5-small')
    passages=tuple('passage: '+d['title']+' '+d['body'] for d in docs)
    with _model_lock:
        matrix=_vectors(name,passages)
        vector=_model(name).encode(['query: '+query],normalize_embeddings=True,show_progress_bar=False)[0]
        return [float(x) for x in matrix @ vector]

def retrieve_detailed(text,docs):
    hint=category_hint(text); q=set(words(text)); mode='lexical'; warning=None
    if os.getenv('RAG_SCOPE','retail')=='retail' and re.search(OUTSIDE,text.casefold()):
        return [],dict(retrieval_mode=mode,retrieval_reason='outside_retail_scope',retrieval_warning=None)
    candidates=[]
    for doc in docs:
        if hint and doc['category'] not in (hint,'other'): continue
        key=set(words(doc.get('keywords','')+' '+doc['title']))
        exact=q & key - {'есть','бар','ма','карта','карт','card','buy','model','модель','номер','заказ','order','тапсырыс','тауар','ақша','money'}
        prefix={x for x in q-exact if len(x)>=5 and any(len(y)>=5 and y[:5]==x[:5] for y in key)}
        for d in chunks(doc):
            overlap=q & set(words(d['body']))
            lexical=3*len(exact)+2*len(prefix)+min(len(overlap),4)
            # A topic anchor or two distinct lexical hits is required; generic body words alone are insufficient.
            anchored=(hint==doc['category'] and hint is not None) or bool(exact or prefix) or len(overlap)>=2
            if anchored and (lexical>=3 or len(overlap)>=2 or (hint==doc['category'] and len(doc['body'])<=1150)):
                candidates.append((lexical+(4 if hint==doc['category'] else 0),d))
    candidates.sort(key=lambda x:(-x[0],x[1]['id'],x[1]['chunk_offset']))
    candidates=candidates[:24]
    if candidates and os.getenv('RAG_MODE','lexical')=='hybrid':
        try:
            sims=semantic_scores(text,[d for _,d in candidates]); threshold=float(os.getenv('RAG_MIN_SIMILARITY','0.75'))
            candidates=[(0.45*min(s/12,1)+0.55*v,dict(d,similarity=round(v,4))) for (s,d),v in zip(candidates,sims) if v>=threshold]
            candidates.sort(key=lambda x:-x[0]); mode='hybrid'
        except Exception as e:
            warning='embedding_unavailable:'+type(e).__name__; mode='lexical_fallback'
    chosen=[]; seen=set()
    for score,d in candidates:
        if d['id'] in seen: continue
        seen.add(d['id']); chosen.append(dict(d,retrieval_score=round(score,4)))
        if len(chosen)==3: break
    return chosen,dict(retrieval_mode=mode,retrieval_reason='matched' if chosen else 'no_relevant_passage',retrieval_warning=warning)

def retrieve(text,docs): return retrieve_detailed(text,docs)[0]
