const pages = ['inbox','company','knowledge'];
const channels = ['web','telegram','whatsapp'];
for (const tab of document.querySelectorAll('nav button[data-page]')) {
  tab.onclick=()=>{
    for(const id of pages) $(id).hidden=id!==tab.dataset.page;
    document.querySelectorAll('nav button[data-page]').forEach(b=>b.classList.toggle('active',b===tab));
    notice('');
  };
}
function rule(item={questions:[],reply:''}){
  const block=document.createElement('fieldset');
  block.innerHTML='<label>Вопросы<textarea required placeholder="Как оформить заказ?"></textarea></label><label>Утверждённый ответ<textarea required maxlength="1800" placeholder="Укажите проверенную инструкцию для клиента"></textarea></label><button type="button" class="secondary">Удалить правило</button>';
  const [questions,reply]=block.querySelectorAll('textarea');
  questions.value=item.questions.join('\n');
  reply.value=item.reply;
  block.querySelector('button').onclick=()=>block.remove();
  $('rules').append(block);
}
$('addRule').onclick=()=>rule();
const shop=document.body.dataset.shop;
const publicBase=location.origin+(shop?'/c/'+shop:'');
$('snippet').value='<script defer src="'+publicBase+'/widget.js"></script>';
$('openChat').href=publicBase+'/chat';
$('snippet').onclick=()=>$('snippet').select();
$('settings').onsubmit=e=>{
  e.preventDefault();
  run(async()=>{
    const answers=Array.from($('rules').children,block=>{
      const [q,r]=block.querySelectorAll('textarea');
      return {questions:q.value.split('\n').map(v=>v.trim()).filter(Boolean),reply:r.value.trim()};
    });
    const products=$('products').value.split('\n').filter(line=>line.trim()).map(line=>{
      const parts=line.split('|');
      if(parts.length!==2||!/^\d+$/.test(parts[1].trim()))throw Error('Укажите название и цену через |');
      return {name:parts[0].trim(),price:Number(parts[1])};
    });
    const profile={products,florist:$('flowers').checked,conversational_ai:$('conversational').checked,name:$('businessName').value.trim(),greeting:$('greeting').value.trim(),
      channels:channels.filter(k=>$(k+'Auto').checked),answers};
    if(profile.channels.length&&!confirm('Включить автоответы для каналов '+profile.channels.join(', ')+'? '+(profile.conversational_ai?'При наличии ключа клиентам будут автоматически отправляться и ответы OpenAI.':'Клиенты увидят утверждённый текст.')))return;
    $('saveProfile').disabled=true;
    try{
      const saved=await api('/api/business','PUT',profile);
      $('brand').textContent=saved.name;
      notice('Настройки сохранены');
    }finally{$('saveProfile').disabled=false}
  });
};
run(async()=>{
  const profile=await api('/api/business');
  $('flowers').checked=profile.florist;
  $('businessName').value=$('brand').textContent=profile.name;
  $('greeting').value=profile.greeting;
  $('conversational').checked=profile.conversational_ai;
  $('products').value=profile.products.map(p=>p.name+' | '+p.price).join('\n');
  channels.forEach(k=>$(k+'Auto').checked=profile.channels.includes(k));
  profile.answers.forEach(rule);
  $('saveProfile').disabled=false;
});
async function dashboard(){
  const m=await api('/api/analytics');
  const avg=m.avg_seconds;
  const duration=avg===null?'—':avg<60?avg+' с':avg<3600?Math.round(avg/60)+' мин':(avg/3600).toFixed(1)+' ч';
  $('dashboard').innerHTML=[['Всего',m.total],['На проверке',m.waiting],['Срочно',m.urgent],
    ['Автоответы',m.automatic],['Проверить отправку',m.uncertain],['Среднее до ответа',duration]]
    .map(([label,value])=>`<div><small>${label}</small><strong>${value}</strong></div>`).join('')+
    '<small>За всё время · Симуляции включены в общее число. Среднее время учитывает отправленные ответы и чат сайта. '+
    m.channels.map(x=>esc(labels[x.channel]||x.channel)+' · '+x.total).join(' / ')+'</small>';
}
run(dashboard);
setInterval(()=>run(dashboard),15000);

if(shop){
  $('exit').hidden=false;
  $('exit').onclick=()=>run(async()=>{await api('/logout','POST');location.replace('/')});
  $('whatsappAuto').closest('label').hidden=true;
  $('connection').hidden=false;
  $('connect').onsubmit=e=>{
    e.preventDefault();
    const token=$('botKey').value;
    $('botKey').value='';
    run(async()=>{await api('/api/bot','PUT',{token});await tgStatus();notice('Бот подключён')});
  };
  $('disconnect').onclick=()=>run(async()=>{
    if(confirm('Отключить бота от этой компании?')){await api('/api/bot','DELETE');await tgStatus()}
  });
  async function account(){
    const m=await api('/api/account');
    $('plan').hidden=false;
    $('plan').textContent=m.email+'  ·  '+(m.active?'Доступ до '+m.expires:'Доступ приостановлен. Свяжитесь с владельцем сервиса.')+
      '  ·  '+(m.ai_ready&&m.token_limit?'Токены за месяц — '+m.tokens+' из '+m.token_limit:'ИИ отключён · доступны правила и оператор');
    $('conversational').disabled=!m.ai_ready||!m.token_limit;
    if(!m.active)for(const id of ['inbox','company','knowledge','dashboard','openChat'])$(id).hidden=true;
  }
  run(account);setInterval(()=>run(account),30000);
}
