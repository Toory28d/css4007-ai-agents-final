"""Download bounded sample for research; requires internet and pip install datasets.
Keep third-party records OUT of company knowledge. Inspect licenses, PII and schema before use.
"""
import argparse,json
from pathlib import Path
from datasets import load_dataset,get_dataset_config_names
SOURCES={'real_it':'tasksource/help-desk-tickets','bitext':'bitext/Bitext-customer-support-llm-chatbot-training-dataset','kazakh':'mangi-llm/kazakh-customer-support-qa','russian':'A11Sunday/support-json-ru'}
p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=200);p.add_argument('--source',choices=[*SOURCES,'all'],default='all'); a=p.parse_args();out=Path(__file__).resolve().parents[1]/'data'/'external';out.mkdir(exist_ok=True)
for name,repo in SOURCES.items():
    if a.source not in (name,'all'):continue
    try:
        configs=get_dataset_config_names(repo);config='selected' if 'selected' in configs else configs[0];d=load_dataset(repo,config,streaming=True);split='train' if 'train' in d else next(iter(d));path=out/(name+'.jsonl');count=0
        with path.open('w',encoding='utf-8') as f:
            for record in d[split].take(max(1,min(a.limit,10000))):f.write(json.dumps(record,ensure_ascii=False,default=str)+'\n');count+=1
        print(f'{name}: {count} records; config={config}; split={split}; {path}')
    except Exception as e: print(f'{name}: FAILED {type(e).__name__}: {e}')
