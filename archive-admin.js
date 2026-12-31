/* Research Navigator v12.6 — archive administration; owner-only Worker endpoints */
(()=>{
'use strict';
const $=id=>document.getElementById(id),cfg=window.RN_ADMIN_CONFIG||{};
const list=$('archiveList'),notice=$('archiveNotice'),counter=$('archiveCount');
if(!list)return;
let records=[],busy=false;
function show(message,error=false){notice.hidden=false;notice.className='status '+(error?'error':'ok');notice.textContent=message;}
function clear(){notice.hidden=true;}
function token(){return sessionStorage.getItem('rn_admin_session')||'';}
async function call(path,method='GET',payload){
 if(!cfg.api)throw Error('Адрес Worker отсутствует в config.js');
 const res=await fetch(cfg.api+path,{method,headers:{Authorization:'Bearer '+token(),...(payload?{'Content-Type':'application/json'}:{})},...(payload?{body:JSON.stringify(payload)}:{})});
 const data=await res.json();if(!res.ok)throw Error(data.error||('HTTP '+res.status));return data;
}
const fmt=s=>s?String(s):'Не указан';
function el(tag,text,cls){const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x;}
function row(parent,label,value){const p=el('p');const b=el('strong',label+': ');p.append(b,document.createTextNode(fmt(value)));parent.append(p);}
function display(){
 list.replaceChildren();const query=$('archiveSearch').value.toLocaleLowerCase('ru').trim();
 const matches=records.filter(c=>[c.name,c.country,c.city,c.id].join(' ').toLocaleLowerCase('ru').includes(query));
 counter.textContent='В архиве: '+records.length+' · показано: '+matches.length;
 if(!matches.length){list.append(el('p',records.length?'По вашему запросу ничего не найдено.':'Архив пуст.','muted'));return;}
 for(const c of matches.slice(0,100)){
  const card=el('div',null,'issue');card.style.marginTop='12px';
  card.append(el('strong',c.name||c.id));row(card,'Страна и город',[c.country,c.city].filter(Boolean).join(', '));row(card,'Дедлайн',c.deadline);row(card,'Дата архивирования',c.archived_on);row(card,'Причина',c.reason==='submission_deadline_passed'?'Срок подачи материалов прошел':c.reason);
  if(c.url){const a=el('a','Официальный источник');a.href=c.url;a.target='_blank';a.rel='noopener noreferrer';card.append(a);}
  const controls=el('div',null,'row');controls.style.marginTop='12px';
  const input=el('input');input.type='date';input.title='Новый дедлайн приема статей';input.setAttribute('aria-label','Новый дедлайн '+c.name);
  const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Almaty',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());input.min=today;
  const source=el('input');source.type='url';source.placeholder='HTTPS-ссылка, подтверждающая новый дедлайн';source.title='Официальный источник продления';source.style.minWidth='250px';source.value=c.url||'';
  const button=el('button','Восстановить');button.type='button';button.className='primary';
  button.onclick=async()=>{
    if(busy)return;
    const deadline=input.value;
    if(!deadline||deadline<today)return show('Укажите новый подтвержденный дедлайн (сегодня или позднее).',true);
    if(!source.value.startsWith('https://'))return show('Укажите HTTPS-ссылку на подтверждение срока подачи.',true);
    if(!confirm('Восстановить «'+c.name+'» с дедлайном '+deadline+'? Запись снова появится в актуальном каталоге.'))return;
    busy=true;button.disabled=true;clear();
    try{await call('/api/admin/archive/restore','POST',{id:c.id,new_deadline:deadline,source_url:source.value.trim(),confirm_source:true});show('Конференция «'+c.name+'» восстановлена. Новый дедлайн: '+deadline+'.');await refresh(true);}
    catch(err){show('Не удалось восстановить: '+err.message,true);}finally{busy=false;button.disabled=false;}
  };
  controls.append(input,source,button);card.append(controls);list.append(card);
 }
 if(matches.length>100)list.append(el('p','Показаны первые 100 записей. Уточните поиск.','muted'));
}
async function refresh(preserveNotice=false){if(!token())return;if(!preserveNotice)clear();
 try{const data=await call('/api/admin/archive');records=Array.isArray(data.items)?data.items:[];display();}
 catch(err){show('Не удалось загрузить архив: '+err.message,true);}
}
$('archiveRefresh').onclick=()=>refresh();$('archiveSearch').oninput=display;
$('logout')?.addEventListener('click',()=>{records=[];list.replaceChildren();counter.textContent='';clear();});
// The base admin.js loads its session before this deferred module runs.
if(token())refresh();
$('login')?.addEventListener('click',()=>setTimeout(()=>{if(token())refresh();},300));
})();
