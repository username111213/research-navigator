// Research Navigator: genuine multilingual sentence embeddings computed on the user's device.
// The text of the paper is never sent to a remote inference endpoint.
const $ = id => document.getElementById(id);
const modelName = 'Xenova/paraphrase-multilingual-MiniLM-L12-v2';
let extractorPromise;
async function getExtractor(){
  if(!extractorPromise){
    extractorPromise=import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1')
      .then(({pipeline})=>pipeline('feature-extraction',modelName,{dtype:'q8',device:'wasm'}));
  }
  try{return await extractorPromise;}catch(e){extractorPromise=null;throw e;}
}
function cosine(a,b){let p=0,aa=0,bb=0;for(let i=0;i<a.length;i++){p+=a[i]*b[i];aa+=a[i]*a[i];bb+=b[i]*b[i];}return p/(Math.sqrt(aa*bb)||1);}
async function embedMany(texts){
 const encoder=await getExtractor();const output=[];
 // Bounded sequential inference to limit browser memory usage.
 for(const t of texts){const result=await encoder(t,{pooling:'mean',normalize:true});output.push(Array.from(result.data));}
 return output;
}
async function json(url){const r=await fetch(url,{cache:'no-store'});if(!r.ok)throw Error('Не удалось загрузить '+url);return r.json();}
let dataPromise;
async function getData(){if(!dataPromise)dataPromise=Promise.all([json('data/conferences.json'),json('data/sections.json')]);return dataPromise;}
const obsolete=/видео|фото|участник|докторант|магистрант|студент|приглаша|встреч|выступлен|обсужден|регистрац|приветствен|организатор|контакт|награжден|срок подачи|трансляц|зарубежн|отечественн|photo|video|speaker|participant|registration|contact|deadline/i;
function acceptable(t){return t&&t.length>=12&&t.length<=125&&!obsolete.test(t);}
function domainGate(field,text){if(!field)return true;
 const patterns={linguistics:/лингв|филолог|языкозн|linguist|philolog|language studies|тюрколог/i,language_ed:/преподаван.*язык|язык.*обучен|language teaching|language education|иностранн.*язык/i,nlp:/nlp|computer linguist|компьютерн.*лингв|обработк.*естественн.*язык/i,ai:/искусственн.*интеллект|artificial intelligence|машинн.*обучен|machine learning|нейросет|deep learning/i,education:/педагог|образован|education|teaching/i,geoscience:/геофиз|сейсм|earthquake|seismic|geoscience/i,economics:/эконом|финанс|econom|finance/i,engineering:/инженер|engineering|энергет|energy/i,medicine:/медицин|health|clinical/i,law:/право|law|legal/i,tourism:/туризм|tourism/i};
 return !(patterns[field])||patterns[field].test(text);
}
function el(parent,tag,content,cls){const node=document.createElement(tag);if(cls)node.className=cls;if(content!==undefined)node.textContent=content;parent.append(node);return node;}
function resultNode(root,c,s,sim){const box=el(root,'article',undefined,'section-result');el(box,'h3',s?s.title:c.name);el(box,'p',s?c.name:(c.topic||'Общее направление конференции'),'meta');el(box,'p','Семантическая близость: '+Math.round(sim*100)+'% (сходство текстовых векторов, не вероятность принятия статьи).','meta');
 el(box,'p','Статус: предварительная рекомендация; сверяйте секции и условия в Call for Papers.','meta');
 const a=el(box,'a','Официальный источник ↗');const url=s?.source_url||c.url;if(/^https:\/\//.test(url)){a.href=url;a.target='_blank';a.rel='noopener noreferrer';}else a.remove();}
async function execute(mode){
 const isPaper=mode==='paper', btn=$(isPaper?'semanticPaperButton':'semanticSectionsButton');
 const status=$(isPaper?'matchStatus':'sectionFeedback');const root=$(isPaper?'matchResults':'sectionResults');
 const query=isPaper?[$('paperTitle').value,$('paperKeywords').value,$('paperAbstract').value].filter(Boolean).join('. ').trim():$('sectionQuery').value.trim();
 const field=$(isPaper?'paperField':'sectionArea').value;
 if(!query&&!field){status.textContent='Введите название, ключевые слова или аннотацию либо выберите научное направление.';return;}
 const queryText=query||Array.from($(isPaper?'paperField':'sectionArea').selectedOptions).map(o=>o.dataset.originalLabel||o.textContent).join(' ');
 btn.disabled=true;status.textContent='Загружаем многоязычную модель (при первом запуске требуется интернет). Затем сравним научные тексты прямо в браузере…';root.replaceChildren();
 try{
  const [catalog,tracks]=await getData(), map=new Map(catalog.conferences.map(c=>[c.id,c]));
  const available=(tracks.sections||[]).filter(s=>acceptable(s.title)&&map.has(s.conference_id));
  let candidates=available.map(s=>({c:map.get(s.conference_id),s,text:s.title+'; '+(map.get(s.conference_id).topic||'')}));
  if(isPaper){const haveSection=new Set(candidates.map(v=>v.c.id));candidates.push(...catalog.conferences.filter(c=>!haveSection.has(c.id)).map(c=>({c,s:null,text:c.name+'; '+(c.topic||'')})));}
  candidates=candidates.filter(x=>domainGate(field,x.text));
  if(!candidates.length){status.textContent='Нет записей по выбранной научной области. Расширьте каталог или выберите другое направление.';return;}
  // For large catalogs bound the number of embeddings. This applies to the present small site.
  candidates=candidates.slice(0,120);
  const embedded=await embedMany([queryText,...candidates.map(x=>x.text)]);
  const ranked=candidates.map((x,i)=>({...x,sim:cosine(embedded[0],embedded[i+1])})).filter(x=>x.sim>=0.40).sort((a,b)=>b.sim-a.sim);
  const unique=[],seen=new Set();for(const hit of ranked){const id=isPaper?hit.c.id:hit.s?.id;if(!id||seen.has(id))continue;seen.add(id);unique.push(hit);if(unique.length>=8)break;}
  status.textContent='Семантический поиск завершен. Проверено '+candidates.length+' тематических записей. Найдено '+unique.length+' результатов. Модель: multilingual MiniLM.';
  if(!unique.length){el(root,'p','Подтверждающих совпадений в текущем каталоге нет. Снижение порога может увеличить число ложных рекомендаций.','section-none');return;}
  for(const x of unique)resultNode(root,x.c,x.s,x.sim);
 }catch(error){status.textContent='Семантическая модель недоступна ('+error.message+'). Обычный поиск по темам продолжает работать.';el(root,'p','Попробуйте обычную кнопку «Найти секции» или «Найти подходящие конференции».','section-none');}
 finally{btn.disabled=false;}
}
$('semanticSectionsButton')?.addEventListener('click',()=>execute('sections'));
$('semanticPaperButton')?.addEventListener('click',()=>execute('paper'));
