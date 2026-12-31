import {semanticRank} from './semantic.js';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const norm=s=>String(s||'').toLowerCase().replace(/ё/g,'е').replace(/[^a-zа-яәғқңөұүһі0-9]+/gi,' ').trim();
const stop=new Set('исследование исследование исследования методы метод разработка применение результаты результаты научный научная научные analysis method methods research studies study using based application new for the and from of in to with а для при про что это или как на по из со над над of'.split(' '));
const tok=s=>[...new Set(norm(s).split(/\s+/).filter(x=>x.length>2&&!stop.has(x)))];
const badSection=/(видео конференции|встречи участников|общее фото|участники конференции|к участию приглаша|докторанты, магистранты|вступительное слово|организационный комитет|зарубежные ученые|регистрация участников|video of|photos? of|conference participants|registration|contacts?)/i;
const fields=[['linguistics','Языки и лингвистика',/лингв|филолог|языкозн|языков|тюрколог|linguist|philolog|language|turkolog/i],['language_ed','Преподавание языков',/преподаван.{0,30}язык|иностранн.{0,15}язык|language teaching|language assessment|tesol|tefl|language education|письменн.{0,12}реч/i],['nlp','Компьютерная лингвистика / NLP',/nlp|языков.{0,12}модел|language model|computational linguist|естественн.{0,15}язык|natural language|text mining/i],['ai','Искусственный интеллект',/искусственн.{0,14}интеллект|artificial intelligence|машинн.{0,12}обучен|machine learning|deep learning|нейросет|neural|cnn|lstm/i],['it','Информационные системы',/информационн.{0,12}систем|information systems|software|компьютерн.{0,10}наук|computer science|cybersecurity|кибербезопас|программир|data science|cloud/i],['education','Педагогика и образование',/образован|педагог|education|teaching|учебн|дидакти|assessment|learning/i],['math','Математика и статистика',/математ|mathemat|статистик|statistic|алгебр|algebra|optimization|оптимизац/i],['economics','Экономика и финансы',/эконом|econom|финанс|financ|аудит|accounting/i],['management','Бизнес и управление',/менеджмент|management|business|предпринимател|entrepreneur|маркетинг|marketing/i],['law','Право',/правов|юрид|legal|\blaw\b|jurisprud/i],['social','Социальные и гуманитарные науки',/социолог|sociolog|humanities|гуманитар|философ|philosoph|истор|history/i],['engineering','Инженерия и энергетика',/инженер|engineering|энергет|energy|электротех|robotic|робототех|материаловед|nanomaterial/i],['geoscience','Геофизика',/геофиз|geophys|сейсм|seism|геолог|geolog|earthquake/i],['medicine','Медицина',/медицин|medicin|здоров|health|clinical|клинич/i],['biology','Биология и экология',/биолог|biolog|эколог|ecolog|environment|agricultur/i],['tourism','Туризм',/туризм|tourism|hospitality/i]];
const fieldMap=new Map(fields.map(([id,name,re])=>[id,{name,re}]));
const detect=text=>fields.filter(([, ,re])=>re.test(text)).map(([id])=>id);
const iso=v=>/^\d{4}-\d{2}-\d{2}$/.test(v||'')&&!Number.isNaN(Date.parse(v+'T00:00:00Z'));
const dt=v=>iso(v)?new Date(v+'T00:00:00Z'):null;
const dateText=v=>dt(v)?new Intl.DateTimeFormat('ru-RU',{timeZone:'UTC'}).format(dt(v)):'Не указан';
const today=()=>new Date().toISOString().slice(0,10);
const seoPageIds=new Set();fetch('seo-pages.json',{cache:'no-store'}).then(r=>r.ok?r.json():[]).then(ids=>{if(Array.isArray(ids)){ids.forEach(id=>seoPageIds.add(String(id)));if(typeof renderCatalog==='function')renderCatalog();}}).catch(()=>{});
const canonicalConfUrl=c=>{const id=String(c.id||'').trim();return /^[-_a-z0-9]+$/i.test(id)&&seoPageIds.has(id.toLowerCase())?`https://username111213.github.io/research-navigator/conferences/${id.toLowerCase()}/`:null;};
const safeUrl=url=>/^https:\/\//i.test(String(url||''))?String(url):null;
const money=(c,prefix='')=>{const amount=c[prefix+'fee_amount'],currency=c[prefix+'fee_currency']||'';if(!prefix&&Array.isArray(c.fee_options)&&c.fee_options.length){const authors=c.fee_options.filter(x=>/Автор|Студент|Доклад/.test(x.category||''));const vals=authors.map(x=>Number(x.early)).filter(Number.isFinite);if(vals.length)return 'От '+new Intl.NumberFormat('ru-RU').format(Math.min(...vals))+' '+currency+' · тарифы по категориям';}if(typeof amount==='number'&&Number.isFinite(amount))return new Intl.NumberFormat('ru-RU').format(amount)+' '+currency;if(c[prefix+'fee_status']==='free')return 'Бесплатно';if(c[prefix+'fee_status']==='paid')return 'Платно · сумма не указана';return 'Не указана';};
const seenKey=c=>{try{const u=new URL(c.url);return u.hostname.toLowerCase().replace(/^www\./,'')+u.pathname.replace(/\/$/,'').toLowerCase();}catch{return ''}};
function dedupeConferences(raw){const ids=new Set(),urls=new Set(),names=new Set(),out=[];let removed=0;for(const c of raw){const id=String(c.id||''),url=seenKey(c),name=norm(c.name).slice(0,120)+'|'+norm(c.city);if((id&&ids.has(id))||(name&&names.has(name))){removed++;continue;}if(id)ids.add(id);if(url)urls.add(url);if(name)names.add(name);out.push(c);}return {items:out,removed};}
function cleanSections(raw,confs){const ids=new Set(),keys=new Set(),out=[];let removed=0;for(const s of raw){const title=String(s.title||'').trim();const key=s.conference_id+'|'+norm(title);if(!confs.has(s.conference_id)||title.length<12||title.length>160||badSection.test(title)||ids.has(s.id)||keys.has(key)){removed++;continue;}if(s.id)ids.add(s.id);keys.add(key);out.push(s);}return{items:out,removed};}
const state={conferences:[],sections:[],catalogMeta:{},sectionsMeta:{},active:'ai',limit:8,favs:new Set(),catalogFiltered:[],calendarMonth:new Date(new Date().getFullYear(),new Date().getMonth(),1),calendarSelected:null};
try{state.favs=new Set(JSON.parse(localStorage.getItem('rn-favorites-v11')||'[]'));}catch{}
function favorite(id){if(state.favs.has(id))state.favs.delete(id);else state.favs.add(id);try{localStorage.setItem('rn-favorites-v11',JSON.stringify([...state.favs]));}catch{}renderCatalog();renderCalendar();}
function sectionsOf(id){return state.sections.filter(s=>s.conference_id===id);}
function tracksOf(c){return Array.isArray(c.tracks)?c.tracks.filter(t=>t&&t.title&&Array.isArray(t.topics)&&t.topics.length):[];}
function cleanCity(s){return String(s||'Не указан').trim().replace(/\s+/g,' ');}
/* RN-v12.8 dynamic geography */
let countryDefs=[['Казахстан','kz'],['Узбекистан','uz'],['Кыргызстан','kg'],['Азербайджан','az'],['Армения','am'],['Таджикистан','tj'],['Туркменистан','tm']];
const monitoredCountries=countryDefs.slice();
const cityToCountry={"алматы":"Казахстан","астана":"Казахстан","шымкент":"Казахстан","туркестан":"Казахстан","костанай":"Казахстан","павлодар":"Казахстан","караганда":"Казахстан","семей":"Казахстан","атырау":"Казахстан","тараз":"Казахстан","каскелен":"Казахстан","талдыкорган":"Казахстан","уральск":"Казахстан","петропавловск":"Казахстан","ташкент":"Узбекистан","tashkent":"Узбекистан","самарканд":"Узбекистан","samarkand":"Узбекистан","бухара":"Узбекистан","бишкек":"Кыргызстан","bishkek":"Кыргызстан","ош":"Кыргызстан","баку":"Азербайджан","baku":"Азербайджан","гянджа":"Азербайджан","ереван":"Армения","yerevan":"Армения","гюмри":"Армения","душанбе":"Таджикистан","dushanbe":"Таджикистан","худжанд":"Таджикистан","ашхабад":"Туркменистан","ashgabat":"Туркменистан","ashkhabad":"Туркменистан","москва":"Россия","moscow":"Россия","санкт петербург":"Россия","saint petersburg":"Россия"};
const normCountry=s=>{const val=norm(s);const found=countryDefs.find(([name])=>norm(name)===val);if(found)return found[0];if(['china','китай','prc','中国','кнр'].includes(val))return 'Китай';const alias={kazakhstan:'Казахстан',uzbekistan:'Узбекистан',kyrgyzstan:'Кыргызстан',azerbaijan:'Азербайджан',armenia:'Армения',tajikistan:'Таджикистан',turkmenistan:'Туркменистан',russia:'Россия',россия:'Россия'};return alias[val]||(String(s||'').trim()&&!['не указана','unknown','n/a','null'].includes(val)?String(s).trim():'');};
function countryOf(c){return normCountry(c.country)||cityToCountry[norm(cleanCity(c.city))]||'Не указана';}
function selectedCountries(){return new Set([...document.querySelectorAll('.country-option input:checked')].map(x=>x.value));}
function countryMatches(c){return selectedCountries().has(countryOf(c));}
function updateGeoSelection(){refreshCities();renderCatalog();updateCountryLabel();}
function setCountriesSelection(predicate){document.querySelectorAll('.country-option input').forEach(input=>{input.checked=predicate(input.value);});updateGeoSelection();}
function refreshCountryFilter(){
 const el=$('countryOptions'), previous=selectedCountries(), first=el.children.length===0;
// Find countries in published records, not only in the monitored regional list.
const found=new Set(state.conferences.map(countryOf).filter(c=>c&&c!=='Не указана'&&c!=='Россия'));
const extraCountries=[...found].filter(c=>!monitoredCountries.some(([name])=>name===c)).sort((a,b)=>a.localeCompare(b,'ru')).map(c=>[c,c==='Китай'?'cn':'']);
countryDefs=[...monitoredCountries,...extraCountries];
// Also synchronize the country selector in the AI search form.
const paper=$('paperCountry');
if(paper){const selected=paper.value;paper.replaceChildren(new Option('Все страны',''));for(const [name] of countryDefs)paper.append(new Option(name,name));paper.value=[...paper.options].some(o=>o.value===selected)?selected:'';}

 el.replaceChildren();
 const toolbar=document.createElement('div');toolbar.className='country-options-toolbar';
 const selectAll=document.createElement('button');selectAll.type='button';selectAll.textContent='Выбрать все';selectAll.className='geo-small-button';
 const clearAll=document.createElement('button');clearAll.type='button';clearAll.textContent='Снять все';clearAll.className='geo-small-button';
 toolbar.append(selectAll,clearAll);el.append(toolbar);
 selectAll.addEventListener('click',()=>setCountriesSelection(()=>true));
 clearAll.addEventListener('click',()=>setCountriesSelection(()=>false));
 for(const [country,code] of countryDefs){
  const n=state.conferences.filter(c=>countryOf(c)===country).length;
  const label=document.createElement('label');label.className='country-option';
  const input=document.createElement('input');input.type='checkbox';input.value=country;input.checked=first||previous.has(country);
  let flag;
if(code){flag=document.createElement('img');flag.src=`assets/flags/${code}.svg`;flag.alt='';flag.className='country-flag';flag.width=24;flag.height=16;flag.loading='lazy';}
else{flag=document.createElement('span');flag.textContent='🌐';flag.className='country-flag-fallback';flag.setAttribute('aria-hidden','true');}

  const span=document.createElement('span');span.textContent=`${country} (${n})`;
  label.append(input,flag,span);el.append(label);
  input.addEventListener('change',updateGeoSelection);
 }
 updateCountryLabel();
}
function updateCountryLabel(){const selected=selectedCountries();$('countrySelected').textContent=selected.size===countryDefs.length?`Все ${countryDefs.length} стран`:selected.size?`Выбрано стран: ${selected.size}`:'Страны не выбраны';}
function refreshCities(){const sel=$('catalogCity'), old=sel.value, grouped=new Map(), selected=selectedCountries();for(const c of state.conferences){if(!selected.has(countryOf(c)))continue;const city=cleanCity(c.city),key=norm(city);if(grouped.has(key))grouped.get(key).count++;else grouped.set(key,{city,count:1,key});}sel.replaceChildren(new Option(`Все города (${[...grouped.values()].reduce((a,x)=>a+x.count,0)})`,''));for(const x of [...grouped.values()].sort((a,b)=>a.city.localeCompare(b.city,'ru'))){sel.append(new Option(`${x.city} (${x.count})`,x.key));}sel.value=[...sel.options].some(o=>o.value===old)?old:'';}

function fillCities(){refreshCountryFilter();refreshCities();}

function searchable(c){return [c.name,c.country||countryOf(c),c.city,c.topic,c.description,sectionsOf(c.id).map(s=>s.title).join(' '),tracksOf(c).flatMap(t=>[t.title,...t.topics.map(p=>typeof p==='string'?p:p.title)]).join(' ')].join(' ');}
function areaOf(c){return detect(searchable(c));}
const compareDate=(a,b)=>String(a||'9999').localeCompare(String(b||'9999'));
function createCard(c){const node=document.createElement('article');node.className='card';const url=safeUrl(c.url);const badges=[];badges.push(`<span class="badge">${esc(countryOf(c))} · ${esc(c.city||'Город не указан')}</span>`);badges.push(`<span class="badge ${c.review_status==='verified'?'good':'warn'}">${c.review_status==='verified'?'Проверено редактором':'Требует проверки'}</span>`);if(c.review_status==='year_unconfirmed')badges.push('<span class="badge warn">Год не подтвержден</span>');if(c.indexing_status==='claimed')badges.push('<span class="badge warn">Индексация заявлена</span>');if(c.indexing_status==='confirmed')badges.push('<span class="badge good">Индексация подтверждена</span>');
 const sections=sectionsOf(c.id);node.innerHTML=`<div class="badges">${badges.join('')}</div><h3>${url?`<a target="_blank" rel="noopener noreferrer" href="${esc(canonicalConfUrl(c)||url)}">${esc(c.name||'Без названия')}</a>`:esc(c.name||'Без названия')}</h3><p>${esc(c.topic||c.description||'Тематика требует уточнения')}</p><div class="info"><div><b>Дедлайн:</b> ${dateText(c.deadline)}</div><div><b>Дата конференции:</b> ${dateText(c.start_date)}</div><div><b>Участие:</b> ${esc(money(c))}</div><div><b>Публикация:</b> ${esc(money(c,'publication_'))}</div><div><b>Языки:</b> ${esc((c.event_languages||[]).join(', ')||'Не указаны')}</div><div><b>Тематики:</b> ${tracksOf(c).reduce((n,t)=>n+t.topics.length,0)||sections.length} ${(tracksOf(c).length||sections.length)?'(предварительные, требуют сверки)':'(пока не извлечены)'}</div></div><div class="card-foot"><span>${url?`<a target="_blank" rel="noopener noreferrer" href="${esc(url)}">Первоисточник ↗</a>`:'Источник недоступен'}</span><button class="star ${state.favs.has(c.id)?'on':''}" type="button" aria-pressed="${state.favs.has(c.id)}">${state.favs.has(c.id)?'★ В избранном':'☆ Сохранить'}</button></div>`;
 const tracks=tracksOf(c);
 if(tracks.length||sections.length){
  const details=document.createElement('details');details.className='track-details';
  const summary=document.createElement('summary');
  const topicTotal=tracks.reduce((n,t)=>n+t.topics.length,0);
  summary.textContent=tracks.length
   ?`Посмотреть тематики: ${tracks.length} направл., ${topicTotal} тем`
   :`Посмотреть тематические секции (${sections.length})`;
  details.append(summary);
  const trackTopicTitles=new Set();
  for(const t of tracks){
   const group=document.createElement('div');group.className='track-group';
   const heading=document.createElement('strong');heading.textContent=t.title;group.append(heading);
   const list=document.createElement('ul');
   for(const raw of t.topics){const title=typeof raw==='string'?raw:raw.title;
    if(!title)continue;trackTopicTitles.add(norm(title));
    const li=document.createElement('li');li.textContent=title;list.append(li);}
   group.append(list);details.append(group);
  }
  const extra=sections.filter(s=>s.title&&!trackTopicTitles.has(norm(s.title)));
  if(extra.length){
   const group=document.createElement('div');group.className='track-group';
   const heading=document.createElement('strong');heading.textContent=tracks.length?'Дополнительные секции':'Тематические секции';group.append(heading);
   const list=document.createElement('ul');
   for(const s of extra){const li=document.createElement('li');li.textContent=s.title;
    const evidence=safeUrl(s.source_url);
    if(evidence){const a=document.createElement('a');a.href=evidence;a.target='_blank';a.rel='noopener noreferrer';a.textContent=' · источник ↗';li.append(a);}
    list.append(li);}
   group.append(list);details.append(group);
  }
  const note=document.createElement('p');note.className='theme-note';
  note.textContent=c.tracks_partial?'Показан неполный список Topics по предоставленному фрагменту официальной страницы. Требует сверки с актуальным Call for Papers.':'Тематики извлечены автоматически и требуют сверки с Call for Papers; совпадение темы не гарантирует прием статьи.';
  details.append(note);node.querySelector('.info').after(details);
 }else{
  const note=document.createElement('p');note.className='theme-empty';
  note.textContent='Тематики пока не извлечены из официального источника.';
  node.querySelector('.info').after(note);
 }
 node.querySelector('.star').addEventListener('click',()=>favorite(c.id));node.insertAdjacentHTML('beforeend',indexingEvidenceHTML(c));return node;}
function showTab(tab){state.active=tab;for(const name of ['ai','catalog','calendar']){$('panel-'+name).hidden=name!==tab;const b=$('tab-'+name);b.classList.toggle('active',name===tab);b.setAttribute('aria-selected',String(name===tab));}if(tab==='catalog')renderCatalog();if(tab==='calendar')renderCalendar();}
function fillAreas(){for(const id of ['paperArea','catalogArea']){const select=$(id);for(const [code,label] of fields){const count=state.conferences.filter(c=>areaOf(c).includes(code)).length;const option=document.createElement('option');option.value=code;option.textContent=`${label} (${count})`;select.append(option);}}}
/* RN-v12.9 evidence status filtering */
function indexingSignals(c,db){
  // RN-v12.9.1: existing indexing evidence takes priority over inferred publication routes.
  const asserted = Array.isArray(c.indexing) && c.indexing.includes(db);
  const route = String((c.publication_routes||{})[db] || 'unknown');
  const evidence = (Array.isArray(c.indexing_evidence)?c.indexing_evidence:[])
    .filter(e => e && String(e.database||'').toLowerCase()===db);
  const meaningful = new Set(['confirmed','claimed','historical_only','partner_journal','submitted']);
  const fromEvidence = evidence.some(e=>meaningful.has(String(e.evidence_type||'').toLowerCase()) ||
    ['organizer_claim','historical_claim'].includes(String(e.evidence_type||'').toLowerCase()));
  return {asserted, route, fromEvidence};
}
function indexingKind(c,db){
  const x=indexingSignals(c,db);
  // Only explicit independent verification of the specific edition may be called confirmed.
  if(x.asserted && c.indexing_status==='confirmed')return 'confirmed';
  if(x.asserted)return 'claimed';
  if(['confirmed','claimed','historical_only','partner_journal','submitted'].includes(x.route))
    return x.route==='confirmed'?'claimed':x.route;
  return x.fromEvidence?'claimed':'unknown';
}
function matchesIndexing(c,value){
  if(!value)return true;
  if(value==='scopus'||value==='wos'){
    const x=indexingSignals(c,value);
    return x.asserted || x.fromEvidence || ['confirmed','claimed','historical_only','partner_journal','submitted'].includes(x.route);
  }
  if(value==='scopus_confirmed'||value==='wos_confirmed'){
    const db=value.split('_')[0];
    return Array.isArray(c.indexing) && c.indexing.includes(db) && c.indexing_status==='confirmed';
  }
  // Preserve legacy/other database selections if present.
  return Array.isArray(c.indexing) && c.indexing.includes(value);
}
function indexingEvidenceHTML(c){
 const items=(c.indexing_evidence||[]).filter(e=>e&&e.source_url&&/^https:\/\//.test(e.source_url));
 if(!items.length)return '';
 const labels={organizer_claim:'Заявление организатора',historical_claim:'Прошлые выпуски (заявлено)',submitted:'Подано на рассмотрение',partner_journal:'Партнерский журнал'};
 const links=items.slice(0,5).map(e=>`<li><strong>${esc((e.database||'').toUpperCase())}:</strong> ${esc(labels[e.evidence_type]||e.evidence_type||'Источник')} — <a href="${esc(e.source_url)}" target="_blank" rel="noopener noreferrer">доказательство ↗</a><small> ${esc((e.excerpt||'').slice(0,180))}</small></li>`).join('');
 return `<details class="rn-indexing-evidence"><summary>Публикация и индексация · источники (${items.length})</summary><ul>${links}</ul><p class="hint">Сведения с сайта организатора не подтверждают включение конкретного выпуска в Scopus или Web of Science.</p></details>`;
}
function fillIndexingOptions(){
  const sel=$('catalogIndex');if(!sel)return;
  const opts=[
    ['', 'Любая'],
    ['scopus','Scopus — все варианты'],
    ['scopus_confirmed','Scopus — подтверждено'],
    ['wos','Web of Science — все варианты'],
    ['wos_confirmed','Web of Science — подтверждено'],
    ['kkson','КОКНВО']
  ];
  const prev=sel.value;
  sel.replaceChildren(...opts.map(([v,l])=>new Option(l,v)));
  sel.value=opts.some(([v])=>v===prev)?prev:'';
  sel.dataset.rn129='1';
  let hint=document.getElementById('rn-index-filter-hint');
  if(!hint){hint=document.createElement('small');hint.id='rn-index-filter-hint';
    hint.style.cssText='display:block;margin-top:5px;color:#586b7c;font-size:.76rem;line-height:1.35';
    sel.closest('label')?.append(hint);}
  hint.textContent='«Все варианты» включает заявления организатора, прошлые выпуски и партнерские журналы; это не гарантия индексации текущего сборника.';
}
function renderCatalog(){const query=norm($('catalogQuery').value),city=$('catalogCity').value,area=$('catalogArea').value,index=$('catalogIndex').value,upcoming=$('onlyUpcoming').checked,free=$('onlyFree').checked,sort=$('catalogSort').value;
 let results=state.conferences.filter(c=>countryMatches(c)&&(!query||norm(searchable(c)).includes(query))&&(!city||norm(cleanCity(c.city))===city)&&(!area||areaOf(c).includes(area))&&matchesIndexing(c,index)&&(!upcoming||(!c.exclude_from_recommendations&&(!iso(c.start_date)||c.start_date>=today())))&&(!free||c.fee_status==='free'));
 results.sort((a,b)=>sort==='title'?String(a.name).localeCompare(String(b.name),'ru'):compareDate(sort==='event'?a.start_date:a.deadline,sort==='event'?b.start_date:b.deadline));state.catalogFiltered=results;$('catalogCount').textContent=`Найдено: ${results.length}`;const box=$('catalogResults');box.replaceChildren();if(!results.length){box.innerHTML='<div class="empty">По выбранным условиям конференций не найдено. Попробуйте снять один из фильтров.</div>';}$('moreCatalog').hidden=results.length<=state.limit;for(const c of results.slice(0,state.limit))box.append(createCard(c));}
function icsEscape(s){return String(s??'').replace(/\\/g,'\\\\').replace(/\n/g,'\\n').replace(/,/g,'\\,').replace(/;/g,'\\;');}
function nextDay(date){const d=new Date(date+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+1);return d.toISOString().slice(0,10).replaceAll('-','');}
function icsEvent(c){if(!iso(c.deadline))return [];const day=c.deadline.replaceAll('-','');const uid='rn-'+String(c.id||c.name).replace(/[^a-zA-Z0-9]/g,'-')+'-'+day+'@research-navigator';return ['BEGIN:VEVENT','UID:'+uid,'DTSTAMP:'+new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,''),'DTSTART;VALUE=DATE:'+day,'DTEND;VALUE=DATE:'+nextDay(c.deadline),'SUMMARY:'+icsEscape('Дедлайн подачи: '+c.name),'DESCRIPTION:'+icsEscape('Проверьте актуальность даты на сайте организатора: '+(c.url||c.source_url||'')),'BEGIN:VALARM','ACTION:DISPLAY','DESCRIPTION:'+icsEscape('Через 7 дней дедлайн: '+c.name),'TRIGGER:-P7D','END:VALARM','BEGIN:VALARM','ACTION:DISPLAY','DESCRIPTION:'+icsEscape('Завтра дедлайн: '+c.name),'TRIGGER:-P1D','END:VALARM','END:VEVENT'];}
function exportICS(events,filename){const valid=events.filter(c=>iso(c.deadline));if(!valid.length)return false;const lines=['BEGIN:VCALENDAR','VERSION:2.0','CALSCALE:GREGORIAN','METHOD:PUBLISH','PRODID:-//Research Navigator//Favorite Deadlines//RU','X-WR-CALNAME:Research Navigator — избранные дедлайны',...valid.flatMap(icsEvent),'END:VCALENDAR'];const blob=new Blob([lines.join('\r\n')+'\r\n'],{type:'text/calendar;charset=utf-8'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500);return true;}
function ics(c){return exportICS([c],'research-navigator-'+c.deadline+'.ics');}
function googleCalendarLink(c){if(!iso(c.deadline))return null;const d=c.deadline.replaceAll('-','');const params=new URLSearchParams({action:'TEMPLATE',text:'Дедлайн подачи: '+(c.name||''),dates:d+'/'+nextDay(c.deadline),details:'Проверьте актуальность даты у организатора. '+(c.url||c.source_url||''),ctz:'Asia/Almaty'});return 'https://calendar.google.com/calendar/render?'+params.toString();}
function savedEvents(){return state.conferences.filter(c=>state.favs.has(c.id));}
function remainingDays(date){const now=today();return Math.round((Date.parse(date+'T00:00:00Z')-Date.parse(now+'T00:00:00Z'))/86400000);}
function reminderThreshold(){try{return Number(localStorage.getItem('rn-reminder-days-v112')||'7');}catch{return 7;}}
function checkReminders(){const threshold=reminderThreshold();const upcoming=savedEvents().filter(c=>iso(c.deadline)&&remainingDays(c.deadline)>=0&&remainingDays(c.deadline)<=threshold).sort((a,b)=>a.deadline.localeCompare(b.deadline));const banner=$('reminderBanner');banner.hidden=!upcoming.length;banner.replaceChildren();if(upcoming.length){const strong=document.createElement('strong');strong.textContent=`Ближайшие дедлайны в избранном (${upcoming.length}):`;banner.append(strong);const ul=document.createElement('ul');for(const c of upcoming){const li=document.createElement('li');li.textContent=`${c.name} — ${dateText(c.deadline)} (${remainingDays(c.deadline)} дн.)`;ul.append(li);}banner.append(ul);}return upcoming;}
function notifyIfAllowed(){const list=checkReminders();if(!list.length||!('Notification' in window)||Notification.permission!=='granted'||document.visibilityState!=='visible')return;const key='rn-notified-'+today()+'-'+reminderThreshold();try{if(sessionStorage.getItem(key))return;sessionStorage.setItem(key,'1');}catch{}new Notification('Research Navigator: дедлайны', {body:`${list.length} избранных конференций с дедлайном в ближайшие ${reminderThreshold()} дней`,tag:'rn-deadlines'});}
function renderMonth(events){const root=$('monthGrid');root.replaceChildren();const month=state.calendarMonth,yr=month.getFullYear(),mo=month.getMonth();$('monthLabel').textContent=month.toLocaleDateString('ru-RU',{month:'long',year:'numeric'});for(const name of ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']){const el=document.createElement('div');el.className='month-weekday';el.textContent=name;root.append(el);}const leading=(new Date(yr,mo,1).getDay()+6)%7;const numDays=new Date(yr,mo+1,0).getDate();const total=Math.ceil((leading+numDays)/7)*7;for(let i=0;i<total;i++){const day=i-leading+1;const valid=day>=1&&day<=numDays;const d=valid?`${yr}-${String(mo+1).padStart(2,'0')}-${String(day).padStart(2,'0')}`:'';const matched=valid?events.filter(c=>c.deadline===d):[];const btn=document.createElement('button');btn.type='button';btn.className='month-day'+(valid?'':' outside')+(matched.length?' has-events':'')+(d===today()?' today':'')+(state.calendarSelected===d?' selected':'');btn.disabled=!valid;btn.innerHTML=`<span class="day-number">${valid?day:''}</span>${matched.length?`<span class="day-events">${matched.length} ${matched.length===1?'событие':'событий'}</span>`:''}`;if(valid){btn.setAttribute('aria-label',`${d}: ${matched.length} событий`);btn.addEventListener('click',()=>{state.calendarSelected=state.calendarSelected===d?null:d;renderCalendar();});}root.append(btn);}}
function renderCalendar(){const saved=savedEvents();$('savedTotal').textContent=saved.length;$('savedUpcoming').textContent=saved.filter(c=>iso(c.deadline)&&remainingDays(c.deadline)>=0).length;$('savedMissing').textContent=saved.filter(c=>!iso(c.deadline)).length;const events=saved.filter(c=>iso(c.deadline));renderMonth(events);checkReminders();$('exportFavorites').disabled=events.length===0;let results=saved.slice().sort((a,b)=>compareDate(a.deadline,b.deadline));if(state.calendarSelected)results=results.filter(c=>c.deadline===state.calendarSelected);const root=$('calendarResults');root.replaceChildren();if(!results.length){root.innerHTML=saved.length?'<div class="empty">На эту дату избранных конференций нет. Нажмите на дату еще раз, чтобы увидеть весь список.</div>':'<div class="empty">Ваш список пока пуст. Перейдите в «Каталог конференций» и нажмите «☆ Сохранить» у нужных мероприятий. Здесь появятся только выбранные вами конференции.</div>';}for(const c of results){const card=createCard(c);if(iso(c.deadline)){const row=document.createElement('div');row.className='calendar-action-row';const google=document.createElement('a');google.textContent='Добавить в Google Calendar';google.href=googleCalendarLink(c);google.target='_blank';google.rel='noopener noreferrer';const btn=document.createElement('button');btn.className='secondary';btn.textContent='Скачать .ics';btn.addEventListener('click',()=>ics(c));row.append(google,btn);card.append(row);}else{const p=document.createElement('p');p.className='hint';p.textContent='Дедлайн не указан: экспорт и напоминания недоступны до уточнения даты.';card.append(p);}root.append(card);}}
function lexical(query,area){const q=tok(query);const events=state.conferences.filter(c=>!c.exclude_from_recommendations&&(!$('paperCountry').value||countryOf(c)===$('paperCountry').value)),scored=[];for(const c of events){const tracks=sectionsOf(c.id),opts=tracks.length?tracks:[null];for(const s of opts){const topic=[s?.title||'',c.topic||'',c.name||''].join(' ');if(area&&!fieldMap.get(area).re.test(topic))continue;const matched=q.filter(w=>tok(topic).some(t=>t===w||(w.length>5&&t.slice(0,5)===w.slice(0,5))));const score=q.length?matched.length/q.length:0;if(!score&&q.length)continue;scored.push({c,s,score,reason:matched.length?'Совпадающие термины: '+matched.slice(0,6).join(', '):'Совпадает выбранное направление'});}}
 return scored.sort((a,b)=>b.score-a.score).filter((v,i,arr)=>arr.findIndex(z=>z.c.id===v.c.id)===i).slice(0,5);}
function renderAI(items,mode){const root=$('aiResults');root.replaceChildren();if(!items.length){root.innerHTML='<div class="empty">Подходящих рекомендаций в текущем каталоге не найдено. Это не означает, что таких конференций нет в Казахстане.</div>';return;}
 for(const [i,x] of items.entries()){const url=safeUrl(x.s?.source_url)||safeUrl(x.c.url);const card=document.createElement('article');card.className='ranking';const score=typeof x.score==='number'?(mode==='semantic'?`Косинусное сходство: ${x.score.toFixed(3)} (не вероятность принятия)`:`Лексическое совпадение: ${Math.round(x.score*100)}% терминов`):'';const verified=x.s?.review_status==='verified'||x.c.review_status==='verified';card.innerHTML=`<div class="badges"><span class="badge">№ ${i+1}</span><span class="badge ${verified?'good':'warn'}">${verified?'Проверено редактором':'Требует проверки'}</span></div><h3>${esc(x.s?.title||x.c.name)}</h3><p><b>Конференция:</b> ${esc(x.c.name)}</p><div class="score">${esc(score)}</div><div class="reason">${esc(x.reason||'Смысловое сходство названия и тематики с запросом. Релевантность необходимо подтвердить по секциям Call for Papers.')}</div><p>Дедлайн: ${dateText(x.s?.deadline||x.c.deadline)} · Участие: ${esc(money(x.c))} · Публикация: ${esc(money(x.c,'publication_'))}</p><div class="tools">${url?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Проверить первоисточник ↗</a>`:'Первоисточник отсутствует'}<button class="secondary" type="button">Открыть в каталоге</button></div>`;card.querySelector('button').addEventListener('click',()=>{$('catalogQuery').value=x.c.name;$('catalogCity').value='';$('catalogArea').value='';$('catalogIndex').value='';$('onlyUpcoming').checked=false;state.limit=8;showTab('catalog');$('panel-catalog').scrollIntoView({behavior:'smooth',block:'start'});});root.append(card);}}
async function runAI(e){e.preventDefault();const query=[$('paperTitle').value,$('paperKeywords').value,$('paperAbstract').value].filter(Boolean).join('. ').trim(),area=$('paperArea').value;if(!query&&!area){$('aiStatus').hidden=false;$('aiStatus').textContent='Введите хотя бы название, ключевые слова или аннотацию либо выберите направление.';return;}const status=$('aiStatus');status.hidden=false;status.classList.remove('warn');const btn=$('runAI');btn.disabled=true;const text=query||(fieldMap.get(area)?.name||'');try{if(document.querySelector('input[name="searchMode"]:checked').value==='semantic'){status.textContent='Загрузка многоязычной модели (при первом запуске) и поиск секций. Текст обрабатывается в браузере…';const candidates=[];for(const c of state.conferences.filter(c=>!c.exclude_from_recommendations&&(!$('paperCountry').value||countryOf(c)===$('paperCountry').value))){const sections=sectionsOf(c.id);for(const s of sections.length?sections:[null]){const evidence=[s?.title,c.topic,c.name].filter(Boolean).join('. ');if(area&&!fieldMap.get(area).re.test(evidence))continue;candidates.push({c,s,text:evidence});}}
 const ranked=await semanticRank(text,candidates,{threshold:.30,max:80});const unique=[],seen=new Set();for(const x of ranked){if(seen.has(x.c.id))continue;seen.add(x.c.id);unique.push({...x,reason:x.s?'Сходство с названием тематической секции (извлечена из Call for Papers; требуется сверка).':'Сходство с описанием конференции. Конкретная секция не найдена.'});if(unique.length===5)break;}renderAI(unique,'semantic');status.textContent=`Семантический поиск завершен: оценено ${Math.min(candidates.length,80)} записей, рекомендовано ${unique.length} конференций. Модель MiniLM; оценка ориентировочная.`;
 }else{const results=lexical(text,area);renderAI(results,'lexical');status.textContent=`Тематический поиск завершен: просмотрено ${state.conferences.length} конференций, найдено ${results.length} рекомендаций.`;}}
 catch(err){status.classList.add('warn');const results=lexical(text,area);renderAI(results,'lexical');status.textContent='Семантический поиск недоступен ('+String(err.message||err).slice(0,110)+'). Выполнен резервный тематический поиск: '+results.length+' рекомендаций.';}finally{btn.disabled=false;}}
async function load(){try{const [cr,sr]=await Promise.all(['data/conferences.json','data/sections.json'].map(async p=>{const r=await fetch(p,{cache:'no-store'});if(!r.ok)throw new Error(p+': HTTP '+r.status);return r.json();}));state.catalogMeta=cr;state.sectionsMeta=sr;const aliases=cr.duplicate_aliases||{};if(Object.keys(aliases).length){const migrated=new Set([...state.favs].map(id=>aliases[id]||id));state.favs=migrated;try{localStorage.setItem('rn-favorites-v11',JSON.stringify([...migrated]));}catch{}}const d=dedupeConferences(cr.conferences||[]);state.conferences=d.items.filter(c=>countryOf(c)!=='Россия');const s=cleanSections(sr.sections||[],new Map(state.conferences.map(c=>[c.id,c])));state.sections=s.items;fillAreas();fillCities();fillIndexingOptions();$('metricEvents').textContent=state.conferences.length;$('metricSections').textContent=state.sections.length;$('metricDeadlines').textContent=state.conferences.filter(c=>iso(c.deadline)&&c.deadline>=today()).length;$('metricSources').textContent=cr.last_run_summary?.seed_sources??'—';$('dataStatus').textContent=`Последнее обновление: ${cr.updated_at?new Date(cr.updated_at).toLocaleString('ru-RU',{timeZone:'Asia/Almaty'}):'неизвестно'} (Алматы) · Исключено дублей: ${d.removed}, недостоверных/дублированных секций: ${s.removed}.`;
 const m=cr.last_run_summary||{};$('monitorSummary').textContent=`Мониторинг: источников ${m.seed_sources??'—'}, страниц доступно ${m.pages_checked_successfully??'—'}, ошибок ${m.pages_failed??'—'}. Проверенные данные сохраняются в репозитории; эта страница их не изменяет.`;renderCatalog();renderCalendar();notifyIfAllowed();}
 catch(err){$('dataStatus').textContent='Не удалось загрузить опубликованные данные: '+err.message+'. Проверьте наличие файлов data/conferences.json и data/sections.json.';}}
for(const b of document.querySelectorAll('[data-tab]'))b.addEventListener('click',()=>showTab(b.dataset.tab));
$('aiForm').addEventListener('submit',runAI);$('clearAI').addEventListener('click',()=>{for(const x of ['paperTitle','paperKeywords','paperAbstract'])$(x).value='';$('paperArea').value='';$('aiResults').replaceChildren();$('aiStatus').hidden=true;});
for(const id of ['catalogQuery','catalogCity','catalogArea','catalogIndex','catalogSort','onlyUpcoming','onlyFree'])$(id).addEventListener(id==='catalogQuery'?'input':'change',()=>{state.limit=8;renderCatalog();});
$('countryAll').addEventListener('click',()=>setCountriesSelection(()=>true));$('countryKZ').addEventListener('click',()=>setCountriesSelection(c=>c==='Казахстан'));$('resetCatalog').addEventListener('click',()=>{document.querySelectorAll('.country-option input').forEach(x=>x.checked=true);refreshCities();updateCountryLabel();$('catalogQuery').value='';$('catalogCity').value='';$('catalogArea').value='';$('catalogIndex').value='';$('catalogSort').value='deadline';$('onlyUpcoming').checked=true;$('onlyFree').checked=false;state.limit=8;renderCatalog();});
$('prevMonth').addEventListener('click',()=>{state.calendarMonth=new Date(state.calendarMonth.getFullYear(),state.calendarMonth.getMonth()-1,1);state.calendarSelected=null;renderCalendar();});$('nextMonth').addEventListener('click',()=>{state.calendarMonth=new Date(state.calendarMonth.getFullYear(),state.calendarMonth.getMonth()+1,1);state.calendarSelected=null;renderCalendar();});$('thisMonth').addEventListener('click',()=>{state.calendarMonth=new Date(new Date().getFullYear(),new Date().getMonth(),1);state.calendarSelected=null;renderCalendar();});$('moreCatalog').addEventListener('click',()=>{state.limit+=8;renderCatalog();});$('exportFavorites').addEventListener('click',()=>{if(!exportICS(savedEvents(),'research-navigator-favorites.ics'))alert('В избранном нет конференций с известным дедлайном.');});$('reminderDays').value=String(reminderThreshold());$('reminderDays').addEventListener('change',()=>{try{localStorage.setItem('rn-reminder-days-v112',$('reminderDays').value);}catch{}renderCalendar();notifyIfAllowed();});$('allowNotifications').addEventListener('click',async()=>{if(!('Notification' in window)){$('allowNotifications').textContent='Браузер не поддерживает уведомления';return;}const permission=await Notification.requestPermission();$('allowNotifications').textContent=permission==='granted'?'Уведомления разрешены':'Уведомления не разрешены';if(permission==='granted')notifyIfAllowed();});document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')notifyIfAllowed();});
showTab('ai');load();
