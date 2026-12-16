"""Public price snapshots and explicitly simulated inventory for the Sulpak demo."""
import hashlib, json, os, random, re, time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from retrieval import lang

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / 'data' / 'sulpak_catalog.json'
CITIES = {'Алматы':r'алмат\w*|almaty','Астана':r'астан\w*|astana','Актобе':r'актоб\w*|ақтөб\w*|aktobe','Шымкент':r'шымкент\w*|shymkent','Караганда':r'караганд\w*|қарағанд\w*|karaganda'}
ALIASES = {'айфон':'iphone','самсунг':'samsung','галакси':'galaxy','ультра':'ultra','про':'pro','макс':'max','леново':'lenovo','сяоми':'xiaomi','хуавей':'huawei','асус':'asus','хонор':'honor','черный':'black','белый':'white','бордовый':'burgundy','оранжевый':'orange'}
CATEGORY = {'smartphones':r'смартфон\w*|телефон\w*|smartphone\w*|phone\w*','laptops':r'ноутбук\w*|laptop\w*','tv':r'телевизор\w*|теледидар\w*|\btv\b'}
INTENT = r'цен[аыуеой]|стоимост|сколько стоит|почем|баға|қанша|канша|\bprice\b|how much|налич|на склад|остат|есть ли|\bесть\b|қойма|бар ма|барма|in stock|available|характеристик|спецификац|сипаттама|\bspecs?\b|подбер|покаж|\bshow\b|выбрат|каталог'
STOCK = r'налич|на склад|остат|есть ли|\bесть\b|қойма|бар ма|барма|in stock|available|сколько\s+(?:штук|единиц)'
EXCLUDE = r'возврат|вернуть|обмен|қайтар|refund|return policy|гаранти|кепіл|warranty|сломал|ремонт|repair|достав|жеткіз|delivery|shipping|отмен|cancel|статус заказа|номер заказа|двойн|списал|charged twice'
NOISE = set('сколько стоит стоимость цена цены ценой цену почем есть ли наличии наличие наличия в на по для у вас вы мне подскажите пожалуйста здравствуйте какие какой какая сколько штук единиц склад склада складах остатки показать покажи выбери выбрать подбери подобрать нужен нужна хочу купить товар товары характеристики характеристика спецификация каталог смартфон смартфоны смартфона телефон телефоны ноутбук ноутбуки телевизор телевизоры price prices how much is are in stock available please show specs specification what a the do you have of for me can i want buy теңге тенге kzt тг gb гб гигов гигабайт баға бағасы қанша канша бар ма барма қойма қоймада қандай сипаттама сәлеметсіз бе сатып алу керек телефонды алматы алмате астана астане актобе ақтөбе шымкент караганда қарағанды almaty astana aktobe shymkent karaganda'.split())

def tokens(s):
    return [ALIASES.get(t,t) for t in re.findall(r'[a-zа-яёәғқңөұүһі0-9]+',s.casefold().replace('ё','е')) if t not in NOISE]

def stock_for(url, city):
    # Stable pseudorandom simulation. Never reads actual stock.
    seed = int.from_bytes(hashlib.sha256(('supportflow-stock-v1|'+url+'|'+city).encode()).digest()[:8], 'big')
    rng = random.Random(seed)
    return 0 if rng.random() < .22 else rng.randint(1,35)

def load_catalog():
    try:
        obj=json.loads(CATALOG.read_text(encoding='utf-8-sig'))
        return [r for r in obj['products'] if type(r.get('price_kzt')) is int and r['price_kzt']>0 and urlsplit(r['url']).hostname=='www.sulpak.kz' and urlsplit(r['url']).scheme=='https']
    except (OSError,ValueError,KeyError,TypeError): return []

def search(query, category=None, limit=20):
    rows=load_catalog(); q=tokens(query)
    if category: rows=[r for r in rows if r['category']==category]
    # Require all distinctive tokens, including model numbers and storage capacity.
    if q:
        def match(r):
            t=set(tokens(r['name']+' '+str(r.get('sku') or '')))
            return all(x in t or (x.isdigit() and x+'gb' in t) or (len(x)>1 and x.endswith('gb') and x[:-2] in t) for x in q)
        rows=[r for r in rows if match(r)]
    return sorted(rows,key=lambda r:(r['price_kzt'],r['name']))[:limit]

def catalog_reply(text):
    if os.getenv('MODE','demo')!='demo' or os.getenv('SULPAK_CATALOG','false').lower()!='true': return None
    if not re.search(INTENT,text,re.I) or re.search(EXCLUDE,text,re.I): return None
    # Keep policy questions in RAG unless a product/category is mentioned.
    if re.search(r"оплат|рассроч|кредит|төлем|payment|installment",text,re.I) and not re.search(r"iphone|samsung|galaxy|айфон|самсунг|ноутбук|смартфон|телевизор|laptop|smartphone",text,re.I): return None
    start=time.perf_counter(); language=lang(text); category=next((k for k,p in CATEGORY.items() if re.search(p,text,re.I)),None)
    q=tokens(text); cities=[c for c,p in CITIES.items() if re.search(p,text,re.I)]
    # Remove city declensions and common polite words from query.
    query=' '.join(t for t in q if not any(re.fullmatch(p,t,re.I) for p in CITIES.values()))
    matches=search(query,category,limit=5) if query or category else []
    # Avoid arbitrary matches for unspecified products, and don't claim missing stock.
    if not matches:
        reply={'ru':'В локальном каталоге не найден точный товар. Уточните модель или код товара. Цены и реальные остатки нужно проверить на официальном сайте.', 'kk':'Жергілікті каталогтан нақты тауар табылмады. Моделін немесе тауар кодын нақтылаңыз. Баға мен нақты қалдықты ресми сайттан тексеру қажет.', 'en':'No exact product was found in the local catalog. Please specify the model or SKU. Verify prices and actual inventory on the official website.'}[language]
    else:
        lead={'ru':'Найденные позиции. Цены из публичного каталога (Алматы, дата снимка указана); могут измениться.', 'kk':'Табылған тауарлар. Бағалар Алматының ашық каталогынан алынған (суреттеме күні көрсетілген); өзгеруі мүмкін.', 'en':'Matching products. Public catalog price snapshots for Almaty (date shown); prices may change.'}[language]
        lines=[lead]
        for r in matches:
            lines.append(f"{r['name']} — {format(r['price_kzt'], ',').replace(',', ' ')} ₸ ({r['observed_at'][:10]})\n{r['url']}")
            if re.search(r'характеристик|спецификац|сипаттама|\bspecs?\b',text,re.I) and r.get('specs'):
                lines.append('; '.join(f'{k}: {v}' for k,v in r['specs'].items()))
            if re.search(STOCK,text,re.I):
                cset=cities or list(CITIES)
                lines.append({'ru':'СИМУЛЯЦИЯ остатков (не реальные): ','kk':'Қойма қалдығы СИМУЛЯЦИЯСЫ (нақты емес): ','en':'SIMULATED inventory (not real): '}[language]+', '.join(f'{c}: {stock_for(r["url"],c)}' for c in cset))
        if len(matches)>1: lines.append({'ru':'Уточните нужную модификацию.','kk':'Қажетті нұсқаны нақтылаңыз.','en':'Please specify the variant.'}[language])
        reply='\n'.join(lines)
    return {'category':'availability','priority':'normal','draft':reply,'sources':[{'id':-(i+1),'title':r['name'],'excerpt':f"{r['price_kzt']} KZT; Алматы; {r['observed_at']}; {r['url']}; остатки только демонстрационные.", 'url':r['url']} for i,r in enumerate(matches)],'mode':'catalog','needs_review':True,'input_tokens':0,'output_tokens':0,'cost_usd':0,'error':None,'language':language,'api_attempts':0,'http_status':None,'provider_error_code':None,'llm_outcome':'not_requested','retrieval_mode':'catalog','retrieval_reason':'exact_product_tokens' if matches else 'no_exact_match','latency_ms':round((time.perf_counter()-start)*1000,2)}
