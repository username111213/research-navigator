(() => {
const cfg=window.RN_ADMIN_CONFIG||{},get=id=>document.getElementById(id),status=get('status'),login=get('login'),logout=get('logout'),ws=get('workspace');
let token=sessionStorage.getItem('rn_admin_session')||'',issueNumber=null,imageData=null,remoteImageURL='';
function message(t,bad=false){status.hidden=false;status.className='status '+(bad?'error':'ok');status.textContent=t;}
function clearMessage(){status.hidden=true;}
async function api(path,method='GET',payload){if(!cfg.api)throw Error('Адрес Worker не настроен в config.js');let response=await fetch(cfg.api+path,{method,headers:{Authorization:'Bearer '+token,...(payload?{'Content-Type':'application/json'}:{})},...(payload?{body:JSON.stringify(payload)}:{})});let data=await response.json();if(!response.ok)throw Error(data.error||('Ошибка API '+response.status));return data;}
function authState(ok){ws.hidden=!ok;login.hidden=ok;logout.hidden=!ok;get('identity').textContent=ok?'Вы вошли как администратор':'Вход не выполнен';}
async function verify(){if(!token)return authState(false);try{await api('/api/admin/me');authState(true);await loadIssues();}catch(e){sessionStorage.removeItem('rn_admin_session');token='';authState(false);message('Авторизация истекла. Войдите снова.',true);}}
if(location.hash.startsWith('#session=')){token=location.hash.slice(9);sessionStorage.setItem('rn_admin_session',token);history.replaceState(null,'',location.pathname);}
login.onclick=()=>{if(!cfg.api)return message('Впишите адрес Cloudflare Worker в config.js',true);location.href=cfg.api+'/auth/login';};
logout.onclick=()=>{token='';sessionStorage.removeItem('rn_admin_session');authState(false);clearMessage();};
get('refresh').onclick=loadIssues;
async function loadIssues(){const container=get('issues');container.replaceChildren();try{const {items}=await api('/api/admin/suggestions');if(!items.length){let p=document.createElement('p');p.className='muted';p.textContent='Новых предложений пока нет.';container.append(p);return;}for(const item of items){const box=document.createElement('div');box.className='issue';const title=document.createElement('strong');title.textContent='Заявка #'+item.number+' · '+item.title;const paragraph=document.createElement('p');paragraph.textContent=item.body||'';const row=document.createElement('div');row.className='row';const open=document.createElement('button');open.textContent='Открыть в карточке';open.onclick=()=>{const url=(item.body||'').match(/^URL:\s*(https:\/\/\S+)/m)?.[1];if(!url)return message('URL в заявке не найден',true);get('source').value=url;get('official').value=url;issueNumber=item.number;message('Заявка #'+issueNumber+' загружена. Проверьте данные перед публикацией.');get('source').scrollIntoView({behavior:'smooth',block:'center'});};const reject=document.createElement('button');reject.textContent='Отклонить';reject.onclick=async()=>{if(!confirm('Отклонить заявку #'+item.number+'?'))return;try{await api('/api/admin/reject','POST',{issue_number:item.number});message('Заявка отклонена');loadIssues();}catch(e){message(e.message,true);}};row.append(open,reject);box.append(title,paragraph,row);container.append(box);}}catch(e){message(e.message,true);}}
// Directly consume structured information returned by /api/admin/preview.
function fillField(id, value) {
  const field=get(id);
  if (!field || value===undefined || value===null || !String(value).trim()) return false;
  // Keep corrections already made by the administrator.
  if (field.value.trim()) return false;
  field.value=String(value).trim();
  field.dispatchEvent(new Event('change', {bubbles:true}));
  return true;
}
function isValidISO(value) { return /^20\d{2}-\d{2}-\d{2}$/.test(String(value||'')) && !Number.isNaN(Date.parse(value)); }
function fillPreview(data) {
  const changed=[];
  const values={official:data.url,name:data.title,country:data.country,city:data.city,
    description:data.description,languages:Array.isArray(data.languages)?data.languages.join(', '):data.languages,
    topic:Array.isArray(data.topics)?data.topics.join(', '):data.topic,
    sections:Array.isArray(data.sections)?data.sections.join('\n'):data.sections};
  for (const [id,value] of Object.entries(values)) if(fillField(id,value))changed.push(id);
  for(const [id,value] of [['deadline',data.deadline],['start',data.start_date],['end',data.end_date]]) {
    if(isValidISO(value)&&fillField(id,value)) changed.push(id);
  }
  return changed;
}
get('metadata').onclick=async()=>{
  const button=get('metadata'); button.disabled=true;clearMessage();
  try{
    const data=await api('/api/admin/preview','POST',{url:get('source').value.trim()});
    // Also override stale autofill hooks: only this handler writes official preview fields.
    const fieldsChanged=fillPreview(data);
    remoteImageURL=data.image||'';
    const preview=get('remotePreview');preview.hidden=!remoteImageURL;
    if(remoteImageURL)preview.src=remoteImageURL;
    const found=(data.sections||[]).length;
    const cfp=data.cfp_found?'CFP прочитан':(data.cfp_url?'CFP недоступен':'CFP не обнаружен');
    message('Импорт выполнен. Заполнено полей: '+fieldsChanged.length+'. Тематик: '+found+'. '+cfp+'.'+
      (data.cfp_error?' Ошибка CFP: '+data.cfp_error+'.':'')+
      ' Проверьте сведения по официальному источнику; неподтвержденные поля остаются пустыми.');
    if(data.cfp_url){
      let link=get('cfpReference');
      if(!link){link=document.createElement('a');link.id='cfpReference';link.target='_blank';link.rel='noopener noreferrer';link.style.display='block';link.style.marginTop='10px';get('metadata').parentNode.insertAdjacentElement('afterend',link);}
      link.href=data.cfp_url;link.textContent='Открыть найденный Call for Papers';
    }
  }catch(e){message('Не удалось импортировать: '+e.message,true);}finally{button.disabled=false;}
};
get('picture').onchange=async e=>{imageData=null;const file=e.target.files?.[0];if(!file)return;if(!/^image\/(jpeg|png|webp)$/.test(file.type)||file.size>1_500_000)return message('Нужен JPG, PNG или WebP размером до 1,5 МБ',true);imageData=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file);});const preview=get('localPreview');preview.src=imageData;preview.hidden=false;message('Изображение готово к публикации.');};
get('ocr').onclick=async()=>{if(!imageData)return message('Сначала загрузите изображение',true);const b=get('ocr'),st=get('ocrStatus');b.disabled=true;st.textContent='Загружаем распознавание…';try{if(!window.Tesseract){await new Promise((resolve,reject)=>{let script=document.createElement('script');script.src='https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js';script.onload=resolve;script.onerror=()=>reject(Error('Библиотека OCR недоступна'));document.head.append(script);});}st.textContent='Распознаем текст…';const result=await Tesseract.recognize(imageData,'eng+rus');get('rawText').value=result.data.text;st.textContent='Текст извлечен. Проверьте ошибки OCR.';}catch(e){st.textContent='OCR не выполнен: '+e.message;}finally{b.disabled=false;}};
get('extract').onclick=()=>{const t=get('rawText').value.trim();if(!t)return message('Сначала вставьте или распознайте текст',true);const lines=t.split(/\n+/).map(s=>s.trim()).filter(Boolean);const names=lines.filter(s=>s.length>18&&/conference|symposium|конференц|congress/i.test(s));if(names.length&&!get('name').value)get('name').value=names[0].slice(0,240);const u=t.match(/https?:\/\/[^\s<>"']+/i);if(u&&!get('official').value)get('official').value=u[0];const topics=lines.filter(s=>/machine learning|deep learning|natural language|computer vision|data mining|cybersecurity|искусственн|машинн|лингвистик/i.test(s)).slice(0,12);if(topics.length&&!get('topic').value)get('topic').value=topics.join(', ').slice(0,600);const d=t.match(/(?:submission deadline|abstract deadline|paper deadline|дедлайн|прием статей)[^\n:]*[:\s]+(\d{1,2})[.\/ -](\d{1,2})[.\/ -](20\d\d)/i);if(d&&!get('deadline').value)get('deadline').value=d[3]+'-'+d[2].padStart(2,'0')+'-'+d[1].padStart(2,'0');message('Поля заполнены предварительно. Уточните все сведения по официальному сайту.');};
const fields={name:'name',country:'country',city:'city',url:'official',deadline:'deadline',start_date:'start',end_date:'end',languages:'languages',topic:'topic',description:'description',sections:'sections'};

const mergePanel=get('mergePanel'), mergeRows=get('mergeRows');
let mergeContext=null;
const formatDiff=v=>v==null||v===''?'—':typeof v==='object'?JSON.stringify(v,null,2):String(v);
function closeMerge(){mergeContext=null;mergePanel.hidden=true;mergeRows.replaceChildren();}
function renderMerge(data,payload){
 closeMerge();mergeContext={data,payload};mergePanel.hidden=false;
 get('mergeExisting').textContent=data.name+' · ID: '+data.id;
 get('mergeProtected').checked=false;
 const table=document.createElement('table');table.className='mergeTable';
 const head=document.createElement('tr');for(const txt of ['Выбрать','Поле','Сейчас','Предлагается']){const th=document.createElement('th');th.textContent=txt;head.append(th);}table.append(head);
 for(const d of data.diffs){const tr=document.createElement('tr');const select=document.createElement('td');const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.dataset.field=d.key;checkbox.checked=d.kind==='fill'||d.kind==='append';select.append(checkbox);const c1=document.createElement('td');c1.textContent=d.label+(d.protected?' · заполнено':'');const old=document.createElement('td');old.textContent=formatDiff(d.old);const fresh=document.createElement('td');fresh.textContent=formatDiff(d.newValue);tr.append(select,c1,old,fresh);table.append(tr);}
 mergeRows.append(table);mergePanel.scrollIntoView({behavior:'smooth',block:'center'});
 message('Найдена существующая конференция. Просмотрите различия, отметьте поля и подтвердите обновление.');
}
get('mergeCancel').onclick=()=>{closeMerge();message('Изменения отменены. Данные каталога не затронуты.');};
get('mergeApply').onclick=async()=>{
 if(!mergeContext)return;
 const selected=[...mergeRows.querySelectorAll('input[type=checkbox]:checked')].map(el=>el.dataset.field);
 if(!selected.length)return message('Выберите хотя бы одно поле',true);
 const changingProtected=mergeContext.data.diffs.some(d=>selected.includes(d.key)&&d.protected);
 if(changingProtected&&!get('mergeProtected').checked)return message('Подтвердите замену уже заполненных полей',true);
 if(!confirm('Обновить '+selected.length+' поле(й) существующей конференции? Ее ID и остальные сведения сохранятся.'))return;
 const button=get('mergeApply');button.disabled=true;
 try{const result=await api('/api/admin/merge-commit','POST',{...mergeContext.payload,revision:mergeContext.data.revision,existing_id:mergeContext.data.id,selected,confirm_verified_overwrite:changingProtected&&get('mergeProtected').checked});
 closeMerge();message('Обновлена существующая конференция «'+result.name+'». Изменено полей: '+result.count+'. Дубликат не создан.');}
 catch(e){message('Обновление не выполнено: '+e.message,true);}
 finally{button.disabled=false;}
};
get('publish').onsubmit=async(ev)=>{
 ev.preventDefault();clearMessage();closeMerge();const v={};for(const [key,id] of Object.entries(fields))v[key]=get(id).value.trim();
 v.image_data=imageData||null;v.image_url=imageData?'':remoteImageURL;v.issue_number=issueNumber;
 const btn=get('publishButton');btn.disabled=true;
 try{const preview=await api('/api/admin/merge-preview','POST',v);
  if(preview.exists){renderMerge(preview,v);return;}
  if(!confirm('Совпадений нет. Создать новую конференцию «'+v.name+'»? Проверьте данные и права на изображение.'))return;
  const out=await api('/api/admin/publish','POST',v);
  message('Опубликована новая конференция: '+out.name+'.');issueNumber=null;HTMLFormElement.prototype.reset.call(get('publish'));imageData=null;remoteImageURL='';get('remotePreview').hidden=true;get('localPreview').hidden=true;await loadIssues();
 }catch(e){message('Публикация не завершена: '+e.message,true);}finally{btn.disabled=false;}
};
get('reset').onclick=()=>{closeMerge();HTMLFormElement.prototype.reset.call(get('publish'));issueNumber=null;imageData=null;remoteImageURL='';get('source').value='';get('rawText').value='';get('picture').value='';get('remotePreview').hidden=true;get('localPreview').hidden=true;clearMessage();};
verify();
})();
