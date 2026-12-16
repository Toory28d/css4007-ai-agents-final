"""Demo-only conversation tools. No real Sulpak inventory or CRM access."""
import os, re, time
from catalog import load_catalog, search, stock_for, CITIES, CATEGORY, ALIASES, tokens
from retrieval import lang

ORDERS = {
    'DEMO-1001': {'status_ru':'Передан в доставку','status_kk':'Жеткізуге берілді','status_en':'Handed to delivery','sku':'650688','city':'Алматы'},
    'DEMO-1002': {'status_ru':'Готов к самовывозу','status_kk':'Алып кетуге дайын','status_en':'Ready for pickup','sku':'641886','city':'Актобе'},
    'DEMO-1003': {'status_ru':'Ожидает оплаты','status_kk':'Төлем күтілуде','status_en':'Awaiting payment','sku':'635882','city':'Астана'},
    'DEMO-1004': {'status_ru':'Отменён','status_kk':'Бас тартылды','status_en':'Cancelled','sku':'656302','city':'Шымкент'},
}
ORDER_ID = re.compile(r'\bDEMO[- ](\d{4})\b',re.I)
ORDER_INTENT = r'статус\s+заказ|где\s+(?:мой\s+)?заказ|отслед|номер\s+заказ|тапсырыс\w*\s+(?:қайда|күйі)|order\s+(?:status|number)|track\s+(?:my\s+)?order'
ACTION = r'отмен\w*|возврат|вернуть|обмен|измен\w*\s+адрес|cancel|refund|return|қайтар|бас\s+тарт'
POLICY = r'возврат|вернуть|обмен|гаранти|гарант|сломал|ремонт|қайтар|кепіл|warranty|refund|return|repair|достав|жеткіз|delivery|shipping|отмен|cancel|оплат|payment|списал'
STOCK = r'налич|склад|остат|\bесть\b|қойма|бар\s*ма|in stock|available'
PRICE = r'цен[ауыое]|стоимост|сколько\s+стоит|почем|баға|қанша|price|how much'
SPEC = r'характерист|батаре|аккумулятор|памят|процессор|экран|диагонал|видеокарт|разрешен|сипаттама|жады|батарея|экран|specs?|battery|ram|storage|display|processor|gpu|resolution'
RECOMMEND = r'подбер|посовет|рекоменд|предлож|выбрат|вариант|ұсын|таңда|recommend|suggest|options|which'
COMPARE = r'сравн|отлича|разниц|лучше|салыстыр|айырмаш|compare|difference|versus|\bvs\b'
FOLLOW = r'\b(?:он|она|его|ее|её|него|нее|неё|этот|эта|этого|этой|перв\w*|втор\w*|треть\w*|четверт\w*|пят\w*|it|its|first|second|third|fourth|fifth|that|this|бірінші|екінші|үшінші|төртінші|бесінші|оның|сол)\b'
ORDINALS = [r'\b(?:перв\w*|first|бірінші)\b',r'\b(?:втор\w*|second|екінші)\b',r'\b(?:треть\w*|third|үшінші)\b',r'\b(?:четверт\w*|fourth|төртінші)\b',r'\b(?:пят\w*|fifth|бесінші)\b']
BRAND = r'iphone|apple|samsung|galaxy|huawei|honor|xiaomi|redmi|lenovo|acer|asus|philips|haier|macbook|\blg\b|айфон|самсунг|галакси|хуавей|хонор|леново|сяоми|асус|айфон'
EXTRA = set('посоветуй посоветуйте порекомендуй порекомендуйте предложи предложите сравни сравните сравнить разница между лучше какой какую каких до бюджет тысяч тыс тыщ тг тенге дешевле дороже рублей бюджетом пределах какой какая какие сколько стоит у второго первый первой третьего compare recommend suggest under budget between and vs up to less than max thousand батарея батареи аккумулятор экран память оперативная диагональ какая видеокарта процессор разрешение какой характеристики есть ли бар ма бағасы қандай ұсын ұсыныңыз дейін мың салыстыр'.split())

def has(p,t): return bool(re.search(p,t,re.I))
def localized(l,ru,kk,en): return {'ru':ru,'kk':kk,'en':en}.get(l,ru)
def money(n): return f'{n:,}'.replace(',',' ')+' ₸'
def enabled(): return os.getenv('MODE','demo')=='demo' and os.getenv('SULPAK_CATALOG','false').lower()=='true'
def budget(text):
    m=re.search(r'(?:до|не дороже|бюджет(?:ом)?|under|up to|не более)\s*[: ]?\s*(\d[\d ]{0,12}(?:[.,]\d+)?)\s*(тыс\w*|тыщ\w*|мың|thousand|k|к|млн|million)?',text,re.I)
    if not m: m=re.search(r'(\d[\d ]{0,12}(?:[.,]\d+)?)\s*(мың|тыс\w*|thousand)?\s*(?:теңге|тенге|тг|₸|kzt)?\s*дейін',text,re.I)
    if not m:return None
    n=float(m[1].replace(' ','').replace(',','.')); unit=(m[2] or '').lower()
    return int(n*(1000000 if unit in ('млн','million') else 1000 if unit else 1))

def source(p,i):return {'id':-i,'title':p['name'],'url':p['url'],'excerpt':f"SKU {p['sku']}; {money(p['price_kzt'])}; Алматы; {p['observed_at']}; {p['url']}"}
def result(text,reply,category,mode,state,sources=(),start=None,reason='structured_lookup'):
    return {'category':category,'priority':'normal','draft':reply[:2000],'sources':list(sources),'mode':mode,'needs_review':True,'input_tokens':0,'output_tokens':0,'cost_usd':0,'error':None,'language':lang(text),'api_attempts':0,'http_status':None,'llm_outcome':'not_requested','retrieval_mode':mode,'retrieval_reason':reason,'latency_ms':round((time.perf_counter()-start)*1000,2) if start is not None else 0,'dialog_state':state}

def clean_query(text):
    text=re.sub(r'(?:до|не дороже|бюджет(?:ом)?|under|up to|не более)\s*[: ]?\s*\d[\d ]{0,12}(?:[.,]\d+)?\s*(?:тыс\w*|тыщ\w*|мың|thousand|млн|million|k\b|к\b)?',' ',text,flags=re.I)
    text=re.sub(r'\d[\d ]{0,12}\s*(?:мың|тыс\w*)?\s*(?:теңге|тенге|тг|₸|kzt)?\s*дейін',' ',text,flags=re.I)
    for p in CITIES.values():text=re.sub(p,' ',text,flags=re.I)
    text=re.sub(r'\b(?:айфон|самсунг|галакси|хуавей|хонор|леново|сяоми|асус)\w*\b',lambda m: next((v for k,v in ALIASES.items() if m[0].lower().startswith(k)),m[0]),text,flags=re.I)
    return ' '.join(t for t in tokens(text) if t not in EXTRA)

def by_sku(rows,skus):
    index={str(p['sku']):p for p in rows}; return [index[s] for s in skus if s in index]

def handle(text,prior=None):
    if not enabled():return None
    start=time.perf_counter(); prior=prior or {}; l=lang(text); rows=load_catalog(); order=ORDER_ID.search(text)
    if order or has(ORDER_INTENT,text):
        code='DEMO-'+order[1] if order else prior.get('order_id') if has(FOLLOW,text) else None
        if has(ACTION,text): reply=localized(l,'DEMO: изменение или отмена заказа только через оператора. Действие не выполнено.','DEMO: тапсырысты тек оператор өзгерте алады.','DEMO: only an operator can change an order; no action taken.')
        elif code in ORDERS:
            o=ORDERS[code]; p=by_sku(rows,[o['sku']]); name=p[0]['name'] if p else 'SKU '+o['sku']
            reply=f"DEMO — {code}\n{localized(l,'Статус','Күйі','Status')}: {o['status_'+l]}\n{name}\n{o['city']}\n"+localized(l,'Вымышленный заказ; не данные Sulpak.','Ойдан шығарылған тапсырыс; Sulpak дерегі емес.','Fictional order; not Sulpak data.')
        elif code:reply=localized(l,'Демонстрационный заказ не найден. Проверьте номер; реальные заказы недоступны.','DEMO тапсырыс табылмады. Нөмірді тексеріңіз.','Demo order not found. Verify the number; real orders are unavailable.')
        else:reply=localized(l,'Введите демонстрационный номер в формате DEMO-1001. Реальные заказы недоступны.','DEMO-1001 үлгісіндегі нөмірді енгізіңіз. Нақты тапсырыстар қолжетімсіз.','Enter a demo order number such as DEMO-1001. Real orders are unavailable.')
        return result(text,reply,'order','demo_crm',{'order_id':code} if code in ORDERS else {},start=start)
    if has(POLICY,text):return None
    category=next((k for k,p in CATEGORY.items() if has(p,text)),None)
    city=next((c for c,p in CITIES.items() if has(p,text)),None)
    cap=budget(text); is_compare=has(COMPARE,text); recommend=has(RECOMMEND,text) or cap is not None
    stock=has(STOCK,text); specs=has(SPEC,text); price=has(PRICE,text)
    explicit=has(BRAND,text) or any(re.search(r'\b'+re.escape(str(p['sku']))+r'\b',text) for p in rows)
    follow=has(FOLLOW,text) or ((stock or specs or price or city or is_compare) and not explicit and not category and cap is None)
    if not (explicit or category or (prior.get('products') and follow) or recommend):return None
    if not (stock or specs or price or recommend or is_compare or explicit or follow):return None
    candidates=[]; selected=None
    if follow and not explicit and not category and cap is None:
        previous=prior.get('products',[]); old=by_sku(rows,previous)
        ix=[i for i,pat in enumerate(ORDINALS) if has(pat,text)]
        if ix:
            candidates=[p for i in ix if i<len(previous) for p in by_sku(rows,[previous[i]])]
        elif is_compare: candidates=old[:3]
        elif prior.get('selected'): candidates=by_sku(rows,[prior['selected']])
        elif len(old)==1:candidates=old
        if not candidates:
            return result(text,localized(l,'Уточните модель или номер варианта из предыдущего ответа.','Модельді немесе алдыңғы нұсқа нөмірін нақтылаңыз.','Specify a model or a numbered option from the previous reply.'),'availability','catalog',prior,start=start,reason='ambiguous_reference')
    elif is_compare and explicit:
        parts=re.split(r'\s+(?:и|с|vs\.?|versus|and|және|мен)\s+',text,flags=re.I)
        groups=[search(clean_query(p),category,limit=10) for p in parts if clean_query(p)]
        if len(groups)>=2 and all(len(g)==1 for g in groups): candidates=[g[0] for g in groups]
        else:
            return result(text,localized(l,'Для точного сравнения укажите две конкретные модели с памятью и цветом или два SKU через «и».','Салыстыру үшін екі нақты модельді немесе екі SKU көрсетіңіз.','Specify two exact variants or two SKUs separated by “and”.'),'availability','catalog',{},start=start,reason='ambiguous_comparison')
    else:
        gaming=category=='laptops' and bool(re.search(r'игров\w*|gaming|гейминг\w*|ойын\w*',text,re.I))
        q=clean_query(re.sub(r'игров\w*|gaming|гейминг\w*|ойын\w*',' ',text,flags=re.I) if gaming else text)
        if not q and not category and not recommend:return None
        candidates=search(q,category,limit=300)
        if gaming: candidates=[p for p in candidates if re.search(r'\b(?:RTX|GTX|Radeon RX)\b',str(p.get('specs',{}).get('Модель видеоадаптера','')),re.I)]
        if cap is not None:candidates=[p for p in candidates if p['price_kzt']<=cap]
        if recommend:
            candidates=[p for p in candidates if str(p['sku'])!='653431'] # flagged snapshot; excluded from recommendations only
            if not category and not explicit:
                return result(text,localized(l,'Какую категорию подобрать: смартфон, ноутбук или телевизор?','Қай санат керек: смартфон, ноутбук немесе теледидар?','Which category: smartphone, laptop or TV?'),'availability','catalog',{},start=start)
            # Distinct model families where possible (not five colors of one device).
            unique=[]; seen=set()
            for p in candidates:
                key=re.split(r'\s+\d+\s*/\s*\d+|\s+\d+GB|\s+AMD|\s+Intel',p['name'],maxsplit=1,flags=re.I)[0].casefold()
                if key not in seen:seen.add(key);unique.append(p)
            # Offer a low, middle and high price option, not an unsupported quality ranking.
            candidates=[unique[i] for i in sorted({0,len(unique)//2,len(unique)-1})] if unique else []
        else:candidates=candidates[:4]
    if not candidates:
        return result(text,localized(l,'Подходящих товаров в локальном снимке каталога не найдено. Уточните модель или бюджет.','Каталогтан сәйкес тауар табылмады. Модельді немесе бюджетті нақтылаңыз.','No matching product in the catalog snapshot. Specify the model or budget.'),'availability','catalog',{},start=start,reason='no_match')
    if len(candidates)==1:selected=str(candidates[0]['sku'])
    city=city or (prior.get('city') if follow else None)
    lead=localized(l,'Снимок цен для Алматы; цены могут измениться.','Алматы бағаларының суреттемесі; баға өзгеруі мүмкін.','Almaty price snapshot; prices may change.')
    lines=[lead]
    if category=='laptops' and re.search(r'игров\w*|gaming|гейминг\w*|ойын\w*',text,re.I):
        lines.append(localized(l,'Отбор по дискретной видеокарте; производительность в конкретных играх не проверена.','Дискретті бейнекарта бойынша таңдау; ойындардағы өнімділік тексерілмеген.','Filtered by discrete GPU; game performance has not been benchmarked.'))
    for i,p in enumerate(candidates,1):
        number=prior['products'].index(str(p['sku']))+1 if follow and prior.get('products') and str(p['sku']) in prior['products'] else i
        line=f"{number}. {p['name']} — {money(p['price_kzt'])} ({p['observed_at'][:10]}). SKU {p['sku']}"
        if str(p['sku'])=='653431':line+=' '+localized(l,'Цена требует ручной проверки.','Бағаны қолмен тексеріңіз.','Price needs manual verification.')
        if specs or is_compare:
            sp=p.get('specs',{}); picks=[(k,v) for k,v in sp.items() if v not in ('Производитель процессора',None,'')]
            if not is_compare:
                specific=next((pat for pat in [r'батаре|аккумулятор|battery',r'экран|диспле|display|диагонал',r'процессор|processor',r'памят|storage|ram|жады',r'видеокарт|gpu',r'разрешен|resolution'] if has(pat,text)),None)
                if specific:
                    keys={'батаре|аккумулятор|battery':'аккумулятор','экран|диспле|display|диагонал':'экран|диспле|диагонал','процессор|processor':'процессор','памят|storage|ram|жады':'памят|накопител','видеокарт|gpu':'видеоадаптер','разрешен|resolution':'разрешен'}[specific]
                    picks=[(k,v) for k,v in picks if has(keys,k)]
            line+='\n'+('; '.join(f'{k}: {v}' for k,v in picks[:5]) or localized(l,'Характеристика отсутствует в снимке.','Сипаттама жоқ.','Specification not in snapshot.'))
        if stock:
            if city: line+='\n'+localized(l,'DEMO-остаток (не реальный)','DEMO қалдық (нақты емес)','DEMO stock (not real)')+f': {city} — {stock_for(p["url"],city)}.'
            else:line+='\n'+localized(l,'Уточните город для DEMO-остатков.','DEMO қалдық үшін қаланы нақтылаңыз.','Specify a city for simulated stock.')
        lines.append(line)
    if len(candidates)>1:lines.append(localized(l,'Уточните номер варианта.','Нұсқа нөмірін нақтылаңыз.','Specify the option number.'))
    # Keep the original numbered options when selecting one in a follow-up.
    state={'products':prior['products'] if follow and prior.get('products') else [str(p['sku']) for p in candidates],'selected':selected,'city':city}
    return result(text,'\n'.join(lines),'availability','catalog',state,[source(p,i) for i,p in enumerate(candidates,1)],start=start)
