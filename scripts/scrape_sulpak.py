"""Slow bounded public-page scraper. No authentication, private APIs or bypasses."""
import argparse, json, re, time, sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
import httpx
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
BASE='https://www.sulpak.kz'
OUT=ROOT/'data'/'sulpak_catalog.json'
CATEGORIES={'smartphones':'/f/smartfoniy','laptops':'/f/noutbuki','tv':'/f/led_oled_televizoriy'}
AGENT='SupportFlowEducationalCatalog/0.2'
PRICE=re.compile(r'(?<![\d.,])([1-9]\d{0,2}(?:[\s\u00a0\u202f]\d{3})+|[1-9]\d{2,7})\s*₸')
FIELDS=('Объем оперативной памяти','Объем встроенной памяти','Емкость аккумулятора','Тип матрицы','Диагональ дисплея','Диагональ экрана','Процессор','Разрешение экрана','Объем SSD','Видеокарта','Тип и объем накопителя','Модель видеоадаптера','Модель процессора','Разрешение','Smart TV')

class StopScrape(Exception): pass

def safe(url):
    p=urlsplit(url)
    return p.scheme=='https' and p.netloc=='www.sulpak.kz' and not p.username and not p.password

def product_urls(html):
    soup=BeautifulSoup(html,'html.parser'); found=[]
    for a in soup.select('a[href]'):
        u=urljoin(BASE,a['href']); p=urlsplit(u)
        if safe(u) and p.path.startswith('/g/') and len(p.path)>4:
            u=BASE+p.path
            if u not in found: found.append(u)
    return found

def parse_product(html,url,category):
    soup=BeautifulSoup(html,'html.parser'); h=soup.find('h1')
    if not h: return None
    name=h.get_text(' ',strip=True)
    if not name or len(name)>300: return None
    # The public product page shows main price after H1 and before main specs.
    # Avoid related-product cards, monthly installments and SEO price tables.
    after=[]
    for node in h.next_elements:
        if not isinstance(node,str) or node.parent.name in ('script','style','noscript'): continue
        s=' '.join(node.split())
        if not s: continue
        if re.fullmatch(r'Купить|Основные характеристики|Характеристики|Описание товара',s,re.I): break
        after.append(s)
        if len(after)>220: break
    block='\n'.join(after)
    prices=list(dict.fromkeys(int(re.sub(r'\s','',x)) for x in PRICE.findall(block)))
    # One price, or clearly marked old/new promotion. Ambiguous => skip.
    if len(prices)==1: price=prices[0]; old=None
    elif len(prices)==2 and prices[0]>prices[1] and re.search(r'-\s*\d{1,2}\s*%',block): old,price=prices
    else: return None
    if not 100<=price<=100000000: return None
    # Verify Almaty scope from visible location or document title. No fake city mapping.
    title=soup.title.get_text(' ',strip=True) if soup.title else ''
    if not re.search(r'Алматы',title+' '+block,re.I): return None
    m=re.search(r'Код товара\s*:\s*(\d+)',block,re.I)
    specs={}
    strings=list(soup.stripped_strings)
    for i,v in enumerate(strings[:-1]):
        k=' '.join(v.split())
        if k in FIELDS and k not in specs and 0<len(strings[i+1])<100 and strings[i+1] not in FIELDS: specs[k]=' '.join(strings[i+1].split())
    return {'name':name,'sku':m.group(1) if m else None,'category':category,'price_kzt':price,'old_price_kzt':old,'price_city':'Алматы','url':url,'observed_at':datetime.now(timezone.utc).isoformat(),'source':'official_product_page','specs':specs}

def save(rows):
    OUT.parent.mkdir(exist_ok=True); tmp=OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps({'price_currency':'KZT','price_city':'Алматы','stock_type':'simulated','products':list(rows.values())},ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(OUT)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--pages',type=int,default=1); p.add_argument('--limit',type=int,default=15,help='Max product requests per category'); p.add_argument('--delay',type=float,default=2.5); p.add_argument('--categories',nargs='+',choices=CATEGORIES,default=list(CATEGORIES)); a=p.parse_args()
    if not 1<=a.pages<=10 or not 1<=a.limit<=100 or a.delay<2: p.error('Use pages 1-10, limit 1-100, delay >=2 sec')
    rows={}
    source=OUT if OUT.exists() else OUT.with_name('sulpak_catalog_seed.json')
    if source.exists(): rows={r['url']:r for r in json.loads(source.read_text(encoding='utf-8-sig'))['products']}
    updated=0; skipped=0
    try:
        with httpx.Client(headers={'User-Agent':AGENT,'Accept-Language':'ru-KZ,ru;q=0.9'},timeout=25,follow_redirects=False) as c:
            robot=c.get(BASE+'/robots.txt')
            if robot.status_code!=200: raise StopScrape(f'robots.txt unavailable HTTP {robot.status_code}; stopped without scraping')
            rp=RobotFileParser(); rp.parse(robot.text.splitlines()); delay=max(a.delay,rp.crawl_delay(AGENT) or rp.crawl_delay('*') or 0)
            def get(url):
                if not safe(url) or not rp.can_fetch(AGENT,url): raise StopScrape('URL not allowed by robots.txt: '+url)
                time.sleep(delay); r=c.get(url)
                if r.status_code in (401,403,429) or 300<=r.status_code<400: raise StopScrape(f'HTTP {r.status_code}; stopped, no bypass: {url}')
                r.raise_for_status()
                if 'html' not in r.headers.get('content-type','').lower(): raise StopScrape('Expected HTML: '+url)
                return r.text
            for category in a.categories:
                urls=[]
                for n in range(1,a.pages+1):
                    url=BASE+CATEGORIES[category]+('' if n==1 else f'?page={n}')
                    html=get(url); found=product_urls(html)
                    if not found: raise StopScrape('No public /g/ links; site layout or access changed: '+url)
                    urls=list(dict.fromkeys(urls+found))
                print(category, 'links:',len(urls),flush=True)
                for url in urls[:a.limit]:
                    record=parse_product(get(url),url,category)
                    if not record: skipped+=1; print('SKIP (ambiguous price or layout):',url,flush=True); continue
                    rows[url]=record; updated+=1; save(rows); print(record['name'], record['price_kzt'], 'KZT',flush=True)
    except (StopScrape,httpx.HTTPError) as exc:
        print('STOP:',exc,file=sys.stderr); print(f'Updated {updated}; skipped {skipped}; preserved {len(rows)} records'); return 1
    print(f'Updated {updated}; skipped {skipped}; catalog {len(rows)} records: {OUT}')
    if updated==0: print('No prices imported; send parser logs.'); return 1
    return 0
if __name__=='__main__': sys.exit(main())
