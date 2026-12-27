/* Добавляет сохраненные изображения в действующие карточки каталога,
   не затрагивая существующий renderCatalog. Подключать после app.js. */
(() => {
let byTitle=new Map();
const parent=document.getElementById('catalogResults');if(!parent)return;
fetch('data/conferences.json',{cache:'no-store'}).then(r=>r.json()).then(d=>{
  for(const c of d.conferences||[])if(c.name&&c.image_url){const u=String(c.image_url);if(u.startsWith('/research-navigator/assets/conference-images/')||u.startsWith('https://username111213.github.io/research-navigator/assets/conference-images/'))byTitle.set(c.name.trim().toLowerCase(),u);}
  const attach=()=>{for(const card of parent.children){if(card.querySelector('.rn-conference-image'))continue;const heading=card.querySelector('h2,h3,h4,.card-title');if(!heading)continue;const title=heading.textContent.trim().toLowerCase();const imgUrl=byTitle.get(title);if(!imgUrl)continue;const img=document.createElement('img');img.src=imgUrl;img.alt='Изображение конференции '+heading.textContent.trim();img.loading='lazy';img.className='rn-conference-image';img.style.cssText='display:block;max-height:160px;object-fit:contain;max-width:100%;margin:0 0 12px;border-radius:8px;background:#f1f6f9';card.insertBefore(img,card.firstChild);}};
  attach();new MutationObserver(attach).observe(parent,{childList:true});
}).catch(()=>{});
})();
