import json
from pathlib import Path
import httpx
import agent, retrieval

DOCS=[dict(d,id=i+1) for i,d in enumerate(json.loads((Path(__file__).parents[1]/'data/knowledge.json').read_text(encoding='utf-8')))]

def setup(monkeypatch):
    monkeypatch.setenv('ALLOW_EXTERNAL_LLM','true');monkeypatch.setenv('LLM_MODEL','openai/gpt-oss-120b');monkeypatch.setenv('LLM_API_KEY','mock');monkeypatch.setenv('LLM_RETRIES','0');monkeypatch.setenv('RAG_MODE','lexical')

def response(data,status=200,headers=None):
    return httpx.Response(status,json=data,headers=headers,request=httpx.Request('POST','https://example.invalid'))

def valid(data): return response({'choices':[{'message':{'content':json.dumps(data)}}],'usage':{'prompt_tokens':100,'completion_tokens':20}})

def test_structured_output_and_stable_routing(monkeypatch):
    setup(monkeypatch)
    def post(url,**kw):
        assert kw['json']['response_format']['json_schema']['strict'] is True
        assert kw['json']['model']=='openai/gpt-oss-120b'
        return valid({'draft':'Please provide the order number.','source_ids':[4],'supported':True})
    monkeypatch.setattr(agent.httpx,'post',post)
    x=agent.draft('Cancel my order and refund my payment',DOCS)
    assert x['mode']=='llm' and x['category']=='order' and x['input_tokens']==100 and x['llm_outcome']=='supported'

def test_unknown_source_rejected(monkeypatch):
    setup(monkeypatch);monkeypatch.setattr(agent.httpx,'post',lambda *a,**k:valid({'draft':'Invalid','source_ids':[999],'supported':True}))
    x=agent.draft('Как вернуть товар?',DOCS);assert x['mode']=='rules' and x['llm_outcome']=='failed' and 'Invalid' not in x['draft']

def test_unsupported(monkeypatch):
    setup(monkeypatch);monkeypatch.setattr(agent.httpx,'post',lambda *a,**k:valid({'draft':'No support','source_ids':[],'supported':False}))
    x=agent.draft('Как вернуть товар?',DOCS);assert x['llm_outcome']=='unsupported' and not x['sources'] and x['needs_review']

def test_rate_limit_diagnostic(monkeypatch):
    setup(monkeypatch);monkeypatch.setenv('LLM_RETRIES','1');monkeypatch.setenv('LLM_MAX_RETRY_WAIT','1')
    monkeypatch.setattr(agent.httpx,'post',lambda *a,**k:response({'error':{'code':'rate_limit_exceeded','message':'secret'}},429,{'Retry-After':'120'}))
    x=agent.draft('Как вернуть товар?',DOCS);assert x['http_status']==429 and x['api_attempts']==1 and x['provider_error_code']=='rate_limit_exceeded' and 'secret' not in x['error']

def test_retry(monkeypatch):
    setup(monkeypatch);monkeypatch.setenv('LLM_RETRIES','1');monkeypatch.setattr(agent.time,'sleep',lambda *_:None)
    responses=iter([response({},503),valid({'draft':'Уточните номер заказа.','source_ids':[2],'supported':True})]);monkeypatch.setattr(agent.httpx,'post',lambda *a,**k:next(responses))
    x=agent.draft('Как вернуть товар?',DOCS);assert x['mode']=='llm' and x['api_attempts']==2 and x['http_status']==200

def test_no_external_call_outside_scope(monkeypatch):
    setup(monkeypatch);monkeypatch.setattr(agent.httpx,'post',lambda *a,**k: (_ for _ in ()).throw(AssertionError('external call')))
    x=agent.draft('Банк картам қашан дайын болады?',DOCS);assert not x['sources'] and x['api_attempts']==0

def test_hybrid_reranks_and_filters(monkeypatch):
    setup(monkeypatch);monkeypatch.setenv('RAG_MODE','hybrid');monkeypatch.setattr(retrieval,'semantic_scores',lambda q,d:[0.95]*len(d))
    x=agent.draft('Как вернуть товар?',DOCS,False);assert x['retrieval_mode']=='hybrid' and x['sources']
    monkeypatch.setattr(retrieval,'semantic_scores',lambda q,d:[0.1]*len(d));assert not agent.draft('Как вернуть товар?',DOCS,False)['sources']

def test_hybrid_unavailable(monkeypatch):
    setup(monkeypatch);monkeypatch.setenv('RAG_MODE','hybrid');monkeypatch.setattr(retrieval,'semantic_scores',lambda *a: (_ for _ in ()).throw(RuntimeError('secret')))
    x=agent.draft('Как вернуть товар?',DOCS,False);assert x['retrieval_mode']=='lexical_fallback' and x['retrieval_warning']=='embedding_unavailable:RuntimeError'

def test_late_chunk(monkeypatch):
    setup(monkeypatch);doc={'id':1,'title':'Policy','category':'other','keywords':'','body':'unrelated '*500+'uniquefoobar replacement eligibility'}
    r=agent.draft('uniquefoobar eligibility', [doc],False);assert r['sources'] and r['sources'][0]['chunk_offset']>0
