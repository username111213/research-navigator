/* Дополнение без изменения существующего app.js.
   1. Добавляет изображения к карточкам основного каталога.
   2. Показывает опубликованные администратором мероприятия других стран,
      которые не входят в семь стран автоматического мониторинга. */
(() => {
const REGIONAL=new Set(['Казахстан','Узбекистан','Кыргызстан','Азербайджан','Армения','Таджикистан','Туркменистан']);
const container=document.getElementById('catalogResults');
const panel=document.getElementById('panel-catalog');
if(!container||!panel)return;
const css=document.createElement('style');css.textContent=`
.rn-conference-image{display:block;object-fit:contain;max-width:100%;max-height:150px;margin:0 0 12px;border-radius:9px;background:#f1f6f9}
.rn-extra{margin:28px 0 8px;padding-top:24px;border-top:1px solid #d8e5ec}
.rn-extra h3{margin:0 0 6px;color:#18344b}.rn-extra>p{color:#647789}
.rn-extra-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.rn-extra-card{background:#fff;border:1px solid #d6e3e9;border-radius:12px;padding:18px;min-width:0}
.rn-extra-card h4{font-size:1.04rem;margin:0 0 8px}.rn-extra-card p{margin:6px 0;color:#526d7d}
.rn-extra-card a{color:#12688b;font-weight:650}
@media(max-width:760px){.rn-extra-grid{grid-template-columns:1fr}}
`;document.head.append(css);
const extra=document.createElement('section');extra.className='rn-extra';extra.id='rn-other-countries';extra.hidden=true;
const h=document.createElement('h3');h.textContent='Конференции за пределами региона мониторинга';
const description=document.createElement('p');description.textContent='Добавлены администратором: они не входят в автоматический мониторинг семи стран.';
const list=document.createElement('div');list.className='rn-extra-grid';extra.append(h,description,list);
const parent=document.getElementById('moreCatalog')?.parentElement||container.parentElement;parent.insertAdjacentElement('afterend',extra);
const make=(tag,text,cl)=>{const n=document.createElement(tag);n.textContent=text;if(cl)n.className=cl;return n;};
const format=x=>/^20\d\d-\d\d-\d\d$/.test(x||'')?x.split('-').reverse().join('.'):'Не указан';
const validImg=u=>typeof u==='string'&&(u.startsWith('/research-navigator/assets/conference-images/')||u.startsWith('https://username111213.github.io/research-navigator/assets/conference-images/'));
fetch('data/conferences.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('catalog');return r.json();}).then(data=>{
const entries=data.conferences||[];const images=new Map(entries.filter(c=>c.name&&validImg(c.image_url)).map(c=>[String(c.name).trim().toLowerCase(),c.image_url]));
const attach=()=>{for(const card of container.children){if(card.querySelector('.rn-conference-image'))continue;const heading=card.querySelector('h2,h3,h4,.card-title');if(!heading)continue;const url=images.get(heading.textContent.trim().toLowerCase());if(!url)continue;const img=document.createElement('img');img.className='rn-conference-image';img.src=url;img.loading='lazy';img.alt='Официальное изображение или баннер конференции';card.insertBefore(img,card.firstChild);}};
attach();new MutationObserver(attach).observe(container,{childList:true});
const others=entries.filter(c=>c.discovery==='admin'&&c.country&&!REGIONAL.has(c.country)&&c.country!=='Россия');
if(!others.length)return;extra.hidden=false;
for(const c of others){const card=document.createElement('article');card.className='rn-extra-card';if(validImg(c.image_url)){const img=document.createElement('img');img.className='rn-conference-image';img.src=c.image_url;img.loading='lazy';img.alt='Изображение конференции';card.append(img);}card.append(make('h4',c.name),make('p',[c.country,c.city].filter(Boolean).join(' · ')),make('p','Дата: '+format(c.start_date)+' · Дедлайн: '+format(c.deadline)),make('p',c.topic||'Тематика уточняется'));
try{const u=new URL(c.url);if(u.protocol==='https:'){const a=make('a','Официальный сайт ↗');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';card.append(a);}}catch{}list.append(card);}
}).catch(()=>{});
})();
