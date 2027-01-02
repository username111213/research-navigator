/* Progressive enhancement for v12.10: use authoritative Worker preview and warn on closed deadlines. */
(()=>{'use strict';
 const $=id=>document.getElementById(id), cfg=window.RN_ADMIN_CONFIG||{};
 const btn=$('metadata');if(!btn)return;
 const info=document.createElement('div'); info.id='importDetails';info.setAttribute('role','status');info.style.cssText='margin:12px 0;padding:12px;border-radius:9px;background:#eaf4f8;color:#183b50;line-height:1.6';info.hidden=true;btn.parentNode.insertAdjacentElement('afterend',info);
 const field=(id,v)=>{const e=$(id);if(!e||v===undefined||v===null||String(v).trim()===''||e.value.trim())return false;e.value=String(v).trim();e.dispatchEvent(new Event('change',{bubbles:true}));return true;};
 btn.onclick=async()=>{const source=$('source').value.trim();if(!source)return;btn.disabled=true;info.hidden=false;info.textContent='Проверяем официальный сайт и Call for Papers…';
  try{const r=await fetch(cfg.api+'/api/admin/preview',{method:'POST',headers:{Authorization:'Bearer '+(sessionStorage.getItem('rn_admin_session')||''),'Content-Type':'application/json'},body:JSON.stringify({url:source})});const d=await r.json();if(!r.ok)throw Error(d.error||'Ошибка '+r.status);
   const values={official:d.url,name:d.title,country:d.country,city:d.city,start:d.start_date,end:d.end_date,deadline:d.deadline,description:d.description,topic:(d.topics||[]).join(', '),sections:(d.sections||[]).join('\n')};
   let n=0;for(const [id,v]of Object.entries(values))if(field(id,v))n++;
   if(d.image){const img=$('remotePreview');if(img){img.src=d.image;img.hidden=false;}}
   info.replaceChildren();const line=t=>{const p=document.createElement('div');p.textContent=t;info.append(p);};
   line('Импорт: '+n+' новых полей · Тематик CFP: '+(d.section_total||d.sections?.length||0));
   if(d.cfp_url){const a=document.createElement('a');a.href=d.cfp_url;a.textContent='Открыть официальный Call for Papers';a.target='_blank';a.rel='noopener noreferrer';info.append(a);}
   if(d.deadline_expired){const b=document.createElement('strong');b.textContent=' ВНИМАНИЕ: дедлайн '+d.deadline+' уже прошел. Не публикуйте как открытый прием без подтвержденного продления.';b.style.color='#9a3f1d';info.append(b);}
   if(d.indexing_claims?.length)line('Индексация: заявлена организатором, не подтверждена для конкретного выпуска.');
   if(!d.sections?.length)line('Тематики не извлечены. Проверьте CFP вручную.');
   // Do not guess languages from the language of the conference website.
  }catch(e){info.textContent='Ошибка импорта: '+e.message;}finally{btn.disabled=false;}
 };
})();
// Safety check: never silently add a past submission deadline to the active catalog.
(()=>{const form=document.getElementById('publish'),deadline=document.getElementById('deadline');if(!form||!deadline)return;form.addEventListener('submit',e=>{const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Almaty',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());if(deadline.value&&deadline.value<today){e.preventDefault();e.stopImmediatePropagation();window.alert('Дедлайн '+deadline.value+' прошел. Проверьте официальное продление или оставьте конференцию в архиве. Публикация в актуальный каталог отменена.');}},true);})();

// Resume an archive login initiated on the separate archive page.
(()=>{if(sessionStorage.getItem('rn_archive_after_login')==='1' && sessionStorage.getItem('rn_admin_session')){sessionStorage.removeItem('rn_archive_after_login');location.replace('archive.html');}})();
