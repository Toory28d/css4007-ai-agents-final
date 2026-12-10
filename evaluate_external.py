"""External evaluation for SupportFlow MVP UTF8 Fix. No changes to agent.py.
Run from project root; default is local rules only. --llm sends synthetic
inputs (never real_it) to configured provider, after agent's own redaction.
"""
import argparse
import csv
import json
import os
import random
import statistics
import time
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from agent import draft, lang

ROOT = Path(__file__).resolve().parent
DATASETS = ('real_it', 'bitext', 'kazakh', 'russian')
# Frozen before evaluation: coarse topic crosswalk, not original label accuracy.
KK_MAP = {
    'order_status': 'order', 'order_cancel': 'order',
    'change_address': 'delivery', 'delivery_time': 'delivery',
    'delivery_missed': 'delivery', 'pickup_point': 'delivery',
    'return_policy': 'returns', 'return_process': 'returns', 'exchange': 'returns',
    'warranty_scope': 'warranty', 'out_of_warranty': 'warranty',
    'lost_receipt': 'warranty', 'liquid_damage': 'warranty',
    'double_charge': 'payment', 'payment_failed': 'payment',
    'out_of_scope': 'other',
}
RU_MAP = {'refund': 'returns', 'billing': 'payment'}


def read_jsonl(path):
    with path.open(encoding='utf-8-sig') as f:
        return [json.loads(line) for line in f if line.strip()]


def normalize(dataset, r, i):
    if dataset == 'real_it':
        # Historical thread, not a clean first-turn message. No label mapping.
        text, label, expected, language = r['text'], r['issue_type'], None, None
        ident = r['issue_id']
    elif dataset == 'bitext':
        text, label = r['instruction'], r['intent']
        expected = 'order' if label == 'cancel_order' else None
        language, ident = 'en', i
    elif dataset == 'kazakh':
        text, label = r['question'], r['intent']
        expected, language, ident = KK_MAP.get(label), 'kk', r['id']
    elif dataset == 'russian':
        text, label = r['message'], r['category']
        expected, language, ident = RU_MAP.get(label), 'ru', r['id']
    else:
        raise ValueError(dataset)
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f'Empty input: {dataset}/{ident}')
    return dict(dataset=dataset, record_id=str(ident), input=text, original_label=label,
                expected_category=expected, expected_language=language)


def percentile(values, p):
    if not values:
        return None
    v = sorted(values)
    pos = (len(v) - 1) * p
    low = int(pos)
    high = min(low + 1, len(v) - 1)
    return round(v[low] + (v[high] - v[low]) * (pos - low), 2)


def summarize(rows):
    scored = [r for r in rows if r['expected_category'] is not None]
    languages = [r for r in rows if r['expected_language'] is not None]
    llm = [r for r in rows if r['mode'] == 'llm']
    ok = [r for r in rows if r['mode'] in ('llm', 'rules')]
    source_candidates = [r for r in rows if r['llm_eligible']]
    def times(rs):
        a = [r['machine_ms'] for r in rs if r['machine_ms'] is not None]
        return dict(mean=round(statistics.mean(a), 2) if a else None,
                    median=percentile(a, .5), p95=percentile(a, .95),
                    max=max(a) if a else None)
    known_costs = [r['cost_usd'] for r in rows if r['cost_usd'] is not None]
    return dict(
        records=len(rows), mapped=len(scored), unmapped=len(rows)-len(scored),
        correct=sum(r['category_correct'] is True for r in scored),
        coarse_accuracy=round(sum(r['category_correct'] is True for r in scored)/len(scored),4) if scored else None,
        language_scored=len(languages), language_correct=sum(r['language_correct'] is True for r in languages),
        mode_counts=dict(Counter(r['mode'] for r in rows)),
        outcome_counts=dict(Counter(r['outcome'] for r in rows)),
        with_sources=sum(r['source_count']>0 for r in rows),
        without_sources=sum(r['source_count']==0 for r in ok),
        llm_eligible=len(source_candidates), llm_success=len(llm),
        llm_failure_or_invalid=sum(r['outcome']=='llm_failed_or_invalid' for r in rows),
        runner_errors=sum(r['outcome']=='runner_error' for r in rows),
        latency_ms_all_completed=times(ok), latency_ms_llm=times(llm),
        input_tokens=sum(r['input_tokens'] for r in rows),
        output_tokens=sum(r['output_tokens'] for r in rows),
        llm_mean_input_tokens=round(statistics.mean(r['input_tokens'] for r in llm),2) if llm else None,
        llm_mean_output_tokens=round(statistics.mean(r['output_tokens'] for r in llm),2) if llm else None,
        configured_cost_usd_sum=round(sum(known_costs),8) if known_costs else None,
        rows_with_cost=len(known_costs),
        confusion={e:dict(Counter(r['predicted'] for r in scored if r['expected_category']==e))
                   for e in sorted({r['expected_category'] for r in scored})},
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--llm', action='store_true', help='Opt in to external API for synthetic datasets only')
    p.add_argument('--limit', type=int, help='Max per dataset; default 20 with --llm, all without')
    p.add_argument('--dataset', choices=(*DATASETS, 'all'), default='all')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--pause', type=float, default=3.0, help='Seconds after eligible API attempt; not a rate-limit guarantee')
    args = p.parse_args()
    if args.limit is not None and args.limit < 1 or args.pause < 0:
        p.error('limit must be positive and pause nonnegative')
    load_dotenv(ROOT/'.env')
    if args.llm and (os.getenv('ALLOW_EXTERNAL_LLM','').lower()!='true' or not os.getenv('LLM_MODEL') or not os.getenv('LLM_API_KEY')):
        p.error('Set ALLOW_EXTERNAL_LLM=true, LLM_MODEL and LLM_API_KEY in .env')
    limit = args.limit if args.limit is not None else (20 if args.llm else None)
    docs = [dict(d,id=i+1) for i,d in enumerate(json.loads((ROOT/'data/knowledge.json').read_text(encoding='utf-8-sig')))]
    # All cases use the original fictional retail KB. No reference answers or policies injected.
    names = DATASETS if args.dataset=='all' else (args.dataset,)
    items=[]; inventory={}
    for ds in names:
        path=ROOT/'data'/'external'/f'{ds}.jsonl'
        raw=read_jsonl(path)
        normal=[normalize(ds,r,i+1) for i,r in enumerate(raw)]
        inventory[ds]={'available':len(normal),'unique_input':len({r['input'] for r in normal}),
                       'original_label_counts':dict(Counter(r['original_label'] for r in normal)),
                       'mapped_available':sum(r['expected_category'] is not None for r in normal)}
        if limit is not None and limit<len(normal):
            normal=random.Random(args.seed).sample(normal,limit)
        items.extend(normal)
    suffix='llm' if args.llm else 'rules'
    out=ROOT/'data'/f'external_results_{suffix}.csv'
    summary_path=ROOT/'data'/f'external_summary_{suffix}.json'
    rows=[]
    print(f'{len(items)} records; mode={suffix}. Real IT always local. Synthetic KB only.',flush=True)
    for i,x in enumerate(items,1):
        real=x['dataset']=='real_it'
        text=x['input'][:2000] if real else x['input']
        allowed=args.llm and not real
        try:
            r=draft(text,docs,use_llm=allowed)
            mode=r['mode']; sources=len(r['sources']); err=r.get('error') or ''
            eligible=allowed and (mode=='llm' or sources>0)
            if mode=='llm': outcome='llm_success'
            elif not allowed: outcome='real_it_local_only' if real else 'rules_baseline'
            elif not sources: outcome='no_source_no_llm'
            else: outcome='llm_failed_or_invalid'
        except Exception as e:
            r={}; mode='error'; sources=0; err=type(e).__name__; eligible=False; outcome='runner_error'
        expected=x['expected_category']; actual=r.get('category','')
        detected=lang(text)
        row=dict(dataset=x['dataset'],record_id=x['record_id'],original_label=x['original_label'],
                 expected_category=expected,predicted=actual or 'ERROR',
                 category_correct=(expected==actual) if expected is not None else None,
                 expected_language=x['expected_language'],detected_language=detected,
                 language_correct=(x['expected_language']==detected) if x['expected_language'] is not None else None,
                 mode=mode,outcome=outcome,llm_eligible=eligible,source_count=sources,
                 machine_ms=r.get('latency_ms'),input_tokens=r.get('input_tokens',0),
                 output_tokens=r.get('output_tokens',0),cost_usd=r.get('cost_usd'),
                 input_chars=len(x['input']),truncated=len(text)<len(x['input']),
                 needs_review=r.get('needs_review'),error=err,
                 # No raw historical ticket text in shareable results.
                 input_text='' if real else text,draft='' if real else r.get('draft',''))
        rows.append(row)
        # Persist incrementally so interruption doesn't destroy completed results.
        with out.open('a' if i>1 else 'w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(row));
            if i==1: w.writeheader()
            w.writerow(row)
        if i%10==0 or i==len(items): print(f'{i}/{len(items)} | {x["dataset"]} | {outcome}',flush=True)
        if eligible and i<len(items): time.sleep(args.pause)
    summary=dict(mode=suffix,model=os.getenv('LLM_MODEL') if args.llm else None,seed=args.seed,
                 limit_per_dataset=limit,inventory=inventory,
                 notes=['Coarse topic mapping only; accuracy is not original dataset accuracy.',
                        'No pooled accuracy across heterogeneous datasets; no priority or reply quality ground truth.',
                        'Real IT is local-only and uses at most the first 2000 characters of historical threads.',
                        'Bitext slice contains one intent; Russian records have company-specific policies not used here.',
                        'No source is a coverage observation, not proof of a safe refusal.',
                        'Language is heuristic detection, not response quality; cost uses configured rates, not invoice.',
                        'Latency excludes operator time; not proof of productivity.'],
                 datasets={ds:summarize([r for r in rows if r['dataset']==ds]) for ds in names})
    summary_path.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    for ds,s in summary['datasets'].items():
        score=f'{s["correct"]}/{s["mapped"]}' if s['mapped'] else 'N/A'
        print(f'{ds}: n={s["records"]}; coarse topic={score}; modes={s["mode_counts"]}; sources={s["with_sources"]}; median={s["latency_ms_all_completed"]["median"]} ms')
    print('Saved:',out,summary_path)


if __name__=='__main__':
    main()
