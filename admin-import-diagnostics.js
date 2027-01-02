/* Research Navigator v12.14: diagnostic UI for owner-only admin preview.
 * Public metadata only; never displays or stores OAuth authorization headers. */
(() => {
  'use strict';
  const originalFetch = window.fetch.bind(window);
  let latest = null;
  const statusText = (x, found) => found ? 'Найдено' : 'Не найдено';
  function draw(data) {
    latest=data;
    let panel=document.getElementById('rn-import-diagnostics');
    if(!panel){
      panel=document.createElement('section'); panel.id='rn-import-diagnostics';panel.className='card';
      panel.style.marginTop='16px';
      const form=document.getElementById('publish');
      if(form)form.closest('.card')?.before(panel);
      else document.querySelector('main')?.append(panel);
    }
    panel.replaceChildren();
    const title=document.createElement('h2');title.textContent='Отчет об импорте';panel.append(title);
    const p=document.createElement('p');p.className='muted';p.textContent='Версия парсера: '+(data.metadata_version||'неизвестна')+'. Эти сведения показывают, что фактически вернул Worker, а не только что оказалось в форме.';panel.append(p);
    const table=document.createElement('table');table.style.width='100%';table.style.borderCollapse='collapse';
    const rows=[
      ['Дата подачи',data.deadline||'—',!!data.deadline],
      ['Начало / окончание',[data.start_date,data.end_date].filter(Boolean).join(' — ')||'—',!!(data.start_date&&data.end_date)],
      ['Тематики',String(data.sections?.length||0)+' тем, '+String(data.section_groups?.length||0)+' направлений',!!data.sections?.length],
      ['Язык проведения',(data.event_languages||data.languages||[]).join(', ')||'Не подтвержден',!!(data.event_languages||data.languages||[]).length],
      ['Язык принимаемых статей',(data.submission_languages||[]).join(', ')||'Не указан',!!data.submission_languages?.length],
      ['CFP',data.cfp_url||'Не обнаружен',!!data.cfp_found]
    ];
    for(const [label,val,found] of rows){const tr=document.createElement('tr');for(const value of [label,val, statusText(val,found)]){const td=document.createElement('td');td.style.padding='8px';td.style.borderBottom='1px solid #dce4eb';td.textContent=value;tr.append(td);}table.append(tr)}
    panel.append(table);
    const details=document.createElement('details');details.style.marginTop='12px';const summary=document.createElement('summary');summary.textContent='Прочитанные страницы и ошибки';details.append(summary);
    const ul=document.createElement('ul');
    for(const url of data.pages_checked||[]){const li=document.createElement('li');li.textContent='OK: '+url;ul.append(li)}
    for(const err of data.fetch_failures||[]){const li=document.createElement('li');li.textContent='Ошибка: '+err.url+' — '+err.error;ul.append(li)}
    if(!ul.children.length){const li=document.createElement('li');li.textContent='Worker не вернул перечень страниц. Нужна версия v12.14.';ul.append(li)}
    details.append(ul);panel.append(details);
    const btn=document.createElement('button');btn.type='button';btn.style.marginTop='12px';btn.textContent='Скопировать отчет без секретных ключей';btn.onclick=()=>{
      const sanitized={metadata_version:data.metadata_version||null,pages_checked:data.pages_checked||[],fetch_failures:data.fetch_failures||[],cfp_found:data.cfp_found||false,deadline:data.deadline||null,start_date:data.start_date||null,end_date:data.end_date||null,topics:data.topics||[],section_total:data.section_total||0,field_diagnostics:data.field_diagnostics||{},event_languages:data.event_languages||[],submission_languages:data.submission_languages||[]};
      navigator.clipboard.writeText(JSON.stringify(sanitized,null,2)).then(()=>btn.textContent='Отчет скопирован').catch(()=>btn.textContent='Копирование недоступно');
    };panel.append(btn);
  }
  window.fetch=async (...args)=>{
    const response=await originalFetch(...args);
    const url=String(args[0] instanceof Request?args[0].url:args[0]||'');
    if(url.includes('/api/admin/preview')&&response.ok){
      response.clone().json().then(draw).catch(()=>{});
    }
    return response;
  };
})();
