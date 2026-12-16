const $=id=>document.getElementById(id); let selected=null, data=[]; const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
async function api(path,method='GET',body){
  const opts={method,headers:{}};
  const tenant=document.body?.dataset.shop;
  if(tenant)opts.headers['X-Company']=tenant;
  if(body instanceof FormData)opts.body=body;
  else if(body!==undefined){opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(body)}
  const r=await fetch(path,opts);
  if(!r.ok){
    if(tenant&&r.status===401)location.replace('/');
    const msg=await r.text();
    let reason;
    try{reason=JSON.parse(msg).detail}catch{}
    throw Error(typeof reason==='string'?reason:'Ошибка запроса '+r.status);
  }
  return r.json();
}
function notice(x){$('notice').textContent=x} async function run(fn){try{await fn()}catch(e){notice(e.message)}}
// Keep edits in this tab only, including an intentionally cleared draft.
const edits = new Map();
function replyText(t) {
  if (t.status !== 'review') edits.delete(t.id);
  return edits.get(t.id) ?? t.final_reply ?? t.draft ?? '';
}
function watchReply(t) {
  const box = $('reply');
  if (!box || t.status !== 'review') return;
  box.value = replyText(t);
  box.oninput = () => {
    if (box.value === (t.draft ?? '')) edits.delete(t.id);
    else edits.set(t.id, box.value);
  };
}
const labels={'telegram-demo':'Telegram · демо',web:'Сайт',telegram:'Telegram',whatsapp:'WhatsApp',returns:'Возврат',delivery:'Доставка',availability:'Товары',payment:'Оплата',order:'Заказ',warranty:'Гарантия',other:'Общий вопрос'};
const statuses={review:'На проверке',simulated:'Симуляция',rejected:'Отклонено',processing:'Обработка',sending:'Отправка',provider_accepted:'Отправлено',send_uncertain:'Проверить отправку'};
function list(){
  const filter=$('filter').value;
  const q=($('query').value||'').toLowerCase().trim();
  const rows=data.filter(t=>(!filter||filter===t.status||
    (filter==='urgent'&&t.priority==='high'&&t.status==='review'))&&
    (!q||('#'+t.id+' '+t.message+' '+t.channel).toLowerCase().includes(q)));
  $('stats').textContent='В списке '+rows.length+' из '+data.length+' · до 300 заявок';
  $('list').innerHTML=rows.map(t=>`<button class="${selected===t.id?'active':''}" data-id="${t.id}">
    <small>#${t.id} · ${esc(labels[t.channel]||t.channel)} · ${esc(statuses[t.status]||t.status)}</small>
    ${t.priority==='high'&&t.status==='review'?'<b class="urgent">Срочно</b>':''}
    <div>${esc(t.message.slice(0,100))}</div></button>`).join('')||'<p class="muted">Нет обращений</p>';
  $('list').querySelectorAll('button').forEach(b=>b.onclick=()=>{selected=Number(b.dataset.id);list();detail()});
}
$('query').oninput=list;
function detail(){const t=data.find(t=>t.id===selected);if(!t){
  if(selected!==null) $('detail').textContent='Заявка больше не в текущем списке.';
  return;
}
const m=t.metrics||{};$('detail').innerHTML=`<h2>Заявка #${t.id}</h2><p class="row"><span class="chip">${esc(labels[t.channel]||t.channel)}</span><span class="chip">${esc(labels[t.category]||t.category)}</span><span class="chip">${t.priority==='high'?'Высокий приоритет':'Обычный приоритет'}</span><span class="chip">${esc(statuses[t.status]||t.status)}</span></p><div class="message">${esc(t.message)}</div><h3 style="margin-top:20px">Источники</h3><p>${t.sources.map(s=>`<details><summary>${esc(s.title)} (#${s.id})</summary><div class="message">${esc(s.excerpt||'')}</div></details>`).join('')||'Нет подходящего источника'}</p><details><summary>История диалога</summary><div id="conversation"></div></details><h3>${t.status==='provider_accepted'?'Отправленный ответ':'Черновик ответа'}</h3><p class="muted">${esc(m.auto_reason==='approved_answer'?'Утверждённый ответ':m.auto_reason||'')} ${t.status==='provider_accepted'&&m.needs_review===false&&!t.approved_at?' · Отправлен автоматически':''}</p>${m.model_draft_before_policy?`<details><summary>Исходный черновик Groq</summary><div class="message">${esc(m.model_draft_before_policy)}</div></details>`:''}${t.status==='send_uncertain'?'<p class="urgent">Проверьте отправку у провайдера перед повторным ответом.</p>':''}<textarea id="reply" maxlength="2000"  ${t.status!=='review'?'disabled':''}>${esc(replyText(t))}</textarea><details><summary>Диагностика</summary><p class="muted">Режим: ${esc(m.mode)} · Машинная задержка: ${esc(m.latency_ms??'—')} мс · API токены: ${esc(m.input_tokens??0)} / ${esc(m.output_tokens??0)} · USD: ${esc(m.cost_usd??'не рассчитано')}</p><p class="muted">${esc(m.error||t.error||'')} Поиск: ${esc(m.retrieval_mode||'—')} / ${esc(m.retrieval_reason||'—')} · LLM: ${esc(m.llm_outcome||'—')} · HTTP: ${esc(m.http_status??'—')} · попытки: ${esc(m.api_attempts??'—')} · ${esc(m.retrieval_warning||'')}</p></details>${t.status==='review'?'<div class="row"><button id="approve">Подтвердить и отправить</button><button class="secondary" id="reject">Отклонить</button></div>':''}<p class="muted">${esc(new Date(t.created_at).toLocaleString('ru-RU'))}</p>`;watchReply(t);api(`/api/tickets/${t.id}/conversation`).then(h=>{if(selected===t.id&&$('conversation'))$('conversation').innerHTML=h.map(x=>`<p><strong>#${x.id} · ${esc(statuses[x.status]||x.status)}</strong></p><div class="message">${esc(x.message)}</div>${x.final_reply&&['simulated','provider_accepted'].includes(x.status)?`<div class="message">${esc(x.final_reply)}</div>`:''}`).join('')}).catch(()=>{});if($('approve'))$('approve').onclick=()=>run(async()=>{if(!confirm(t.channel==='web'?'Показать ответ посетителю сайта?':t.channel==='telegram-demo'&&!t.draft?'Отправить ответ в Telegram? Пометка DEMO добавится автоматически.':t.channel==='telegram-demo'?'Отправить этот текст в настоящий Telegram? Сохраните пометку DEMO.':'Подтвердить этот текст? В live режиме сообщение уйдёт клиенту.'))return;const reply=$('reply').value;$('approve').disabled=true;try{const r=await api(`/api/tickets/${t.id}/approve`,'POST',{reply});notice(statuses[r.status]||r.status);await refresh()}finally{if($('approve'))$('approve').disabled=false}});if($('reject'))$('reject').onclick=()=>run(async()=>{await api(`/api/tickets/${t.id}/reject`,'POST');await refresh()})}
async function refresh(){data=await api('/api/tickets');list();detail()}async function docs(){const d=await api('/api/docs');$('docs').innerHTML=d.map(x=>`<div class="doc"><strong>${esc(x.title)}</strong> <small>${esc(x.category)}</small><p>${esc(x.body.slice(0,180))}…</p><button data-id="${x.id}">Удалить</button></div>`).join('');$('docs').querySelectorAll('button').forEach(b=>b.onclick=()=>run(async()=>{if(confirm('Удалить документ?')){await api('/api/docs/'+b.dataset.id,'DELETE');await docs()}}))}
$('filter').onchange=list;$('demo').onsubmit=e=>{e.preventDefault();run(async()=>{const r=await api('/api/demo','POST',{channel:$('channel').value,message:$('message').value,session_id:$('session').value});selected=r.id;await refresh();$('message').value='';notice('Черновик подготовлен')})};$('kb').onsubmit=e=>{e.preventDefault();run(async()=>{await api('/api/docs','POST',{title:$('title').value,category:$('cat').value,keywords:$('keywords').value,body:$('body').value});await docs();e.target.reset()})};$('upload').onsubmit=e=>{e.preventDefault();run(async()=>{const f=new FormData();f.append('file',$('file').files[0]);f.append('category',$('upcat').value);await api('/api/docs/upload','POST',f);await docs();e.target.reset()})};run(async()=>{const h=await api('/health');$('mode').textContent=h.mode==='demo'?'DEMO · чат сайта активен':'LIVE · реальные сообщения';$('simulator').hidden=h.mode!=='demo';if(h.mode!=='demo')$('demo').style.display='none';await refresh();await docs()});setInterval(()=>run(async()=>{data=await api('/api/tickets');list();if(document.activeElement?.id!=='reply'||data.find(t=>t.id===selected)?.status!=='review')detail()}),8000);

fetch('/api/catalog').then(r=>{if(r.ok){const a=document.createElement('a');a.href='/catalog';a.textContent='Каталог и DEMO-склады';a.style.cssText='display:block;margin:12px;color:#0d9488;font-weight:bold';document.body.prepend(a)}}).catch(()=>{});

$('newsession').onclick=()=>{$('session').value='customer-'+crypto.randomUUID().slice(0,8);notice('Новый изолированный демо-диалог')};
fetch('/api/demo/orders').then(r=>{if(r.ok){const a=document.createElement('a');a.href='/orders';a.textContent='DEMO CRM · заказы';a.style.cssText='display:block;margin:12px;color:#0d9488;font-weight:bold';document.body.prepend(a)}}).catch(()=>{});

async function tgStatus(){
  try {
    const t=await api('/api/telegram/status');
    const link=$('pairTelegram');
    link.hidden=!t.pair_url;
    if(t.pair_url) link.href=t.pair_url;
    else link.removeAttribute('href');
    if(document.body?.dataset.shop){
      $('botLabel').textContent=t.enabled?'@'+t.username+' · '+({polling:'подключён',connecting:'подключается',retrying:'повтор подключения'}[t.state]||'ожидание'):'Бот не подключён';
      $('disconnect').hidden=!t.enabled;
      return;
    }
    if(!t.enabled)return;
    const state={polling:t.paired===false?'ожидает привязки':'подключён',
                 connecting:'подключение',retrying:'повтор подключения',error:'ошибка'};
    $('mode').textContent='DEMO · Telegram '+(t.username?'@'+t.username+' · ':'')+
      (state[t.state]||t.state)+(t.detail?' · '+t.detail:'')+
      (t.public?' · открыт для всех':t.paired?' · личный чат':'')+(t.autopilot?' · автоответы + оператор':' · отправка после подтверждения');
  } catch(e){notice(e.message)}
}
tgStatus();setInterval(tgStatus,8000);
