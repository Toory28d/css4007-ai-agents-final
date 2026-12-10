import json,csv,statistics,argparse
from pathlib import Path
from dotenv import load_dotenv
from agent import draft,lang
load_dotenv()
p=argparse.ArgumentParser();p.add_argument('--llm',action='store_true',help='Use configured external LLM; synthetic test only'); args=p.parse_args()
root=Path(__file__).parent; docs=[dict(d,id=i+1) for i,d in enumerate(json.loads((root/'data/knowledge.json').read_text(encoding='utf-8')))]
rows=[]
for line in (root/'data/evaluation.jsonl').read_text(encoding='utf-8').splitlines():
    x=json.loads(line); r=draft(x['text'],docs,use_llm=args.llm); rows.append({**x,'predicted':r['category'],'correct':r['category']==x['expected'],'detected_language':lang(x['text']),'source_count':len(r['sources']),'machine_ms':r['latency_ms'],'mode':r['mode'],'input_tokens':r['input_tokens'],'output_tokens':r['output_tokens'],'cost_usd':r['cost_usd'],'draft':r['draft']})
with (root/'data/evaluation_results.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
print(f"Classification: {sum(r['correct'] for r in rows)}/{len(rows)}; median machine latency {statistics.median(r['machine_ms'] for r in rows):.2f} ms")
print('Synthetic examples only; not independent benchmark or operator productivity. Rules mode is not LLM performance.')
for r in rows:
    if not r['correct']: print('MISS',r['text'],r['expected'],r['predicted'])
