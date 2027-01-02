/** Research Navigator Admin API v12.3 - Cloudflare Worker, no external dependencies.
 * Secrets: GITHUB_PAT, OAUTH_CLIENT_ID, OAUTH_CLIENT_SECRET, SESSION_KEY, TURNSTILE_SECRET
 * Vars: REPO_OWNER, REPO_NAME, OWNER_GITHUB_ID, SITE_URL, TURNSTILE_SITEKEY
 */
const enc = new TextEncoder();
const json = (x, s=200, h={}) => new Response(JSON.stringify(x), {status:s, headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store',...h}});
const b64url = b => { const bytes=new Uint8Array(b); let binary=''; for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192)); return btoa(binary).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,''); };
const unb64url = t => Uint8Array.from(atob(t.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((t.length+3)%4)),c=>c.charCodeAt(0));
async function sig(secret, value){const key=await crypto.subtle.importKey('raw',enc.encode(secret),{name:'HMAC',hash:'SHA-256'},false,['sign']);return b64url(await crypto.subtle.sign('HMAC',key,enc.encode(value)));}
async function pack(secret,obj){const p=b64url(enc.encode(JSON.stringify(obj)));return p+'.'+await sig(secret,p);}
async function unpack(secret,token){if(!token||token.length>4000)return null;const parts=token.split('.');if(parts.length!==2)return null;const expected=await sig(secret,parts[0]);if(expected.length!==parts[1].length)return null;let d=0;for(let i=0;i<expected.length;i++)d|=expected.charCodeAt(i)^parts[1].charCodeAt(i);if(d)return null;try{const v=JSON.parse(new TextDecoder().decode(unb64url(parts[0])));return v.exp>Date.now()/1000?v:null;}catch{return null;}}
function cors(req,e){const o=req.headers.get('Origin');return o===new URL(e.SITE_URL).origin?{'Access-Control-Allow-Origin':o,'Vary':'Origin'}:{};}
function safeURL(url){try{const x=new URL(url);if(x.protocol!=='https:'||x.username||x.password||x.port||url.length>1600)return null;let h=x.hostname.toLowerCase();if(h==='localhost'||h.endsWith('.local')||h.endsWith('.internal')||h.endsWith('.localhost')||h.includes('..')||/^\d+\.\d+\.\d+\.\d+$/.test(h)||h.includes(':')||h==='metadata.google.internal')return null;return x.href;}catch{return null;}}
function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function clearText(s,n=500){return String(s||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,n);}
async function gh(e,path,options={}){const r=await fetch('https://api.github.com'+path,{...options,headers:{'Authorization':'Bearer '+e.GITHUB_PAT,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'research-navigator-admin-v12.3',...(options.headers||{})}});const t=await r.text();let data;try{data=JSON.parse(t);}catch{data={message:t.slice(0,350)}}if(!r.ok)throw new Error('GitHub '+r.status+': '+(data.message||'error'));return data;}
const repo=e=>'/repos/'+encodeURIComponent(e.REPO_OWNER)+'/'+encodeURIComponent(e.REPO_NAME);
async function check(req,e){const t=(req.headers.get('Authorization')||'').replace(/^Bearer\s+/i,'');const v=await unpack(e.SESSION_KEY,t);return v&&String(v.id)===String(e.OWNER_GITHUB_ID)&&v.role==='owner';}
async function verifyTurnstile(token,req,e){if(!e.TURNSTILE_SECRET||!e.TURNSTILE_SITEKEY)throw Error('Turnstile not configured');const body=new FormData();body.append('secret',e.TURNSTILE_SECRET);body.append('response',String(token||''));body.append('remoteip',req.headers.get('CF-Connecting-IP')||'');const r=await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify',{method:'POST',body});return !!(await r.json()).success;}
async function contents(e,p){try{const x=await gh(e,repo(e)+'/contents/'+p);return {sha:x.sha,text:new TextDecoder().decode(Uint8Array.from(atob(x.content.replace(/\s/g,'')),c=>c.charCodeAt(0)))};}catch(err){if(String(err).includes('GitHub 404'))return null;throw err;}}
async function put(e,p,value,sha){return gh(e,repo(e)+'/contents/'+p,{method:'PUT',body:JSON.stringify({message:'Admin: publish conference '+p,content:btoa(unescape(encodeURIComponent(value))),...(sha?{sha}:{}),branch:'main'})});}
// Research Navigator v12.10: official HTML / CFP metadata only.
// Does not treat an organizer's indexing claim as a verified Scopus record.
async function getMetadata(url) {
  const requested=safeURL(url);
  if(!requested) throw Error('Некорректный HTTPS-адрес');
  const startOrigin=new URL(requested).origin;
  const decode=s=>String(s||'').replace(/&nbsp;|&#160;/gi,' ').replace(/&amp;/gi,'&').replace(/&quot;/gi,'"').replace(/&#39;|&apos;/gi,"'").replace(/&lt;/gi,'<').replace(/&gt;/gi,'>').replace(/&#(\d+);/g,(_,n)=>String.fromCodePoint(Math.min(Number(n),1114111)));
  const clean=s=>decode(String(s||'').replace(/<script\b[\s\S]*?<\/script>/gi,' ').replace(/<style\b[\s\S]*?<\/style>/gi,' ').replace(/<[^>]*>/g,' ')).replace(/\s+/g,' ').trim();
  function textLines(html){return decode(String(html).replace(/<script\b[\s\S]*?<\/script>/gi,' ').replace(/<style\b[\s\S]*?<\/style>/gi,' ').replace(/<\/(?:p|div|h[1-6]|li|section|tr|ul)>/gi,'\n').replace(/<br\s*\/?\s*>/gi,'\n').replace(/<[^>]*>/g,' ').replace(/[\t ]+/g,' ')).split(/\n+/).map(x=>x.trim()).filter(Boolean);}
  async function load(u){const r=await fetch(u,{headers:{'User-Agent':'ResearchNavigatorPreview/1.4 (official CFP reader)','Accept':'text/html'},redirect:'manual',signal:AbortSignal.timeout(12000)});if(!r.ok||r.status>=300)throw Error('Источник недоступен либо перенаправляет: '+r.status);if(!(r.headers.get('content-type')||'').toLowerCase().includes('text/html'))throw Error('Источник не является HTML');if(Number(r.headers.get('content-length')||0)>1200000)throw Error('HTML превышает лимит');return (await r.text()).slice(0,650000);}
  const home=await load(requested);
  function meta(html,key){for(const match of html.matchAll(/<meta\b[^>]*>/gi)){const attrs={};for(const x of match[0].matchAll(/([\w:-]+)\s*=\s*(["'])(.*?)\2/gs))attrs[x[1].toLowerCase()]=x[3];if((attrs.name||attrs.property||'').toLowerCase()===key.toLowerCase())return clean(attrs.content||'');}return '';}
  const title=clean(meta(home,'og:title')||(home.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i)||[])[1]).slice(0,220);
  const introLines=textLines(home), intro=introLines.join(' ').slice(0,12000);
  let image=meta(home,'og:image')||meta(home,'twitter:image');try{image=image?new URL(image,requested).href:'';}catch{image='';}image=safeURL(image)||'';
  const description=(meta(home,'og:description')||meta(home,'description')||introLines.filter(x=>x.length>100).slice(0,2).join(' ')).slice(0,1000);
  const linked=[];
  for(const a of home.matchAll(/<a\b([^>]+)>([\s\S]*?)<\/a>/gi)){
    const href=a[1].match(/\bhref\s*=\s*(["'])(.*?)\1/i)?.[2];if(!href)continue;
    const label=clean(a[2]);if(!/call\s*for\s*papers|\bcfp\b|topics|tracks|research areas/i.test(label+' '+href))continue;
    try{const u=new URL(href,requested);if(u.origin===startOrigin&&safeURL(u.href)&&/\.html?$|\/$/i.test(u.pathname))linked.push({url:u.href,score:/\bcfp\b|call\s*for\s*papers/i.test(label+' '+href)?2:1});}catch{}
  }
  // A few sites place CFP only in a navigation menu without an explicit <a> label.
  for(const p of ['/cfp.html','/call-for-papers.html']){const candidate=new URL(p,requested).href;if(!linked.some(x=>x.url===candidate))linked.push({url:candidate,score:0});}
  linked.sort((a,b)=>b.score-a.score);
  let cfpURL='',cfpHTML='',cfpError='';
  for(const candidate of linked.slice(0,4)){
    if(candidate.url===requested)continue;
    try{cfpHTML=await load(candidate.url);cfpURL=candidate.url;break;}catch(err){cfpError=String(err.message||err);}
  }
  const sections=[],groups=[];const seen=new Set();const add=(x,group)=>{const label=clean(x).replace(/^[-•–\s]+/,'');if(label.length<7||label.length>170||/^(?:menu|home|contact|submission|important dates|registration|download|authors? guide|conference dates)$/i.test(label)||seen.has(label.toLowerCase()))return;seen.add(label.toLowerCase());sections.push(label);if(group){let g=groups.find(z=>z.name===group);if(!g){g={name:group,topics:[]};groups.push(g);}g.topics.push(label);}};
  if(cfpHTML){
    const blocks=[...cfpHTML.matchAll(/<(h[1-6]|strong|b|p|li)\b[^>]*>([\s\S]*?)<\/\1>/gi)];
    let current='',started=false;
    for(const m of blocks){const value=clean(m[2]);if(!value)continue;
      if(/call for (general )?papers|topics (covered|of interest)|areas of interest/i.test(value)){started=true;continue;}
      if(!started)continue;
      if(/^(?:submission|contact us|copyright|registration|important dates|download center|back to top)$/i.test(value))break;
      const cat=value.match(/^\(?((?:Fundamental Theories|Perception and Cognition|Application Systems|Computing Architecture|Emerging Paradigms|Data Processing|Track\s*\d+[^)]*|Session\s*\d+[^)]*))\)?$/i);
      if(cat){current=cat[1];continue;}
      if(m[1].toLowerCase()==='li')add(value,current);
    }
    // Many CFPs use paragraph lists instead of li elements.
    if(!sections.length){const lines=textLines(cfpHTML);let active=false,group='';for(const ln of lines){if(/call for (general )?papers|topics covered/i.test(ln)){active=true;continue;}if(!active)continue;if(/^(submission|contact us|copyright|registration|important dates)$/i.test(ln))break;const cat=ln.match(/^\(?((?:Fundamental Theories|Perception and Cognition|Application Systems|Computing Architecture|Emerging Paradigms|Data Processing))\)?$/i);if(cat){group=cat[1];continue;}if(group)add(ln,group);}}
    // Do not conflate proposal requests for Special Sessions with accepted paper topics.
  }
  const mainLines=introLines;
  const monthMap={january:1,february:2,march:3,april:4,may:5,june:6,july:7,august:8,september:9,october:10,november:11,december:12};
  const iso=(y,m,d)=>{const z=new Date(Date.UTC(+y,+m-1,+d));return z.getUTCFullYear()===+y&&z.getUTCMonth()===+m-1&&z.getUTCDate()===+d?`${y}-${String(m).padStart(2,'0')}-${String(d).padStart(2,'0')}`:'';};
  const parseDate=t=>{const m=String(t).match(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})\b/i);if(m)return iso(m[3],monthMap[m[1].toLowerCase()],m[2]);const d=String(t).match(/\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b/);return d?iso(d[3],d[2],d[1]):'';};
  let deadline='';let deadlineEvidence='';
  // Read semantic label and date in either order; avoid notification/registration dates.
  for(let i=0;i<mainLines.length;i++){
    if(!/(?:deadline\s+of\s+(?:paper|abstract)\s+submission|(?:paper|abstract|full paper)\s+submission\s+deadline|submission\s+deadline)/i.test(mainLines[i]))continue;
    const line=mainLines[i];
    const after=parseDate(line)||parseDate(mainLines[i+1]||'');const before=parseDate(mainLines[i-1]||'');
    const found=after||before;if(found){deadline=found;deadlineEvidence=line+' '+(after?(mainLines[i+1]||''):(mainLines[i-1]||''));break;}
  }
  // Extract event dates only from explicitly labeled event location/date statements or conference dates.
  let start_date='',end_date='';
  const rangeRegex=/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\s*[-–—]\s*(\d{1,2}),?\s+(20\d{2})\b/gi;
  for(const r of intro.matchAll(rangeRegex)){
    const context=intro.slice(Math.max(0,r.index-180),Math.min(intro.length,r.index+160));
    if(!/conference|held|dates|2027 International/i.test(context))continue;
    start_date=iso(r[4],monthMap[r[1].toLowerCase()],r[2]);end_date=iso(r[4],monthMap[r[1].toLowerCase()],r[3]);break;
  }
  let country='',city='';
  const locations=[['Chongqing','China','Китай','Чунцин'],['Phuket','Thailand','Таиланд','Пхукет'],['Almaty','Kazakhstan','Казахстан','Алматы'],['Astana','Kazakhstan','Казахстан','Астана'],['Tashkent','Uzbekistan','Узбекистан','Ташкент'],['Baku','Azerbaijan','Азербайджан','Баку'],['Seoul','South Korea','Южная Корея','Сеул']];
  for(const [c,n,ru,rc] of locations){if(new RegExp('\\b'+c+'\\b','i').test(intro.slice(0,3300))){country=ru;city=rc;break;}}
  const indexingClaims=[];
  if(/submitted\s+for\s+(?:Ei Compendex\s+and\s+)?Scopus|submitted\s+(?:to|for)\s+.*Scopus/i.test(intro))indexingClaims.push({database:'Scopus',status:'claimed',note:'Заявлена подача материалов на индексирование; не подтверждение индексации выпуска'});
  const evidence=[{type:'conference',url:requested}];if(cfpURL)evidence.push({type:'cfp',url:cfpURL});
  const nowAlmaty=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Almaty',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  return {title,description,image,url:requested,cfp_url:cfpURL,cfp_found:!!cfpHTML,cfp_error:cfpHTML?'':cfpError,country,city,deadline,start_date,end_date,
    languages:[],topics:groups.map(x=>x.name),sections,section_groups:groups,section_total:sections.length,
    deadline_expired:!!deadline&&deadline<nowAlmaty,deadline_evidence:deadlineEvidence,
    indexing_claims:indexingClaims,evidence,warning:deadline&&deadline<nowAlmaty?'Срок приема материалов прошел. Проверьте продление на официальном сайте.':''};
}function validateConf(c){const name=clearText(c.name,240),url=safeURL(c.url),country=clearText(c.country,80),city=clearText(c.city,80),topic=clearText(c.topic,600),description=clearText(c.description,1000);if(name.length<8||!url||!country)throw Error('Укажите название, официальный HTTPS-адрес и страну');const dt=k=>/^20\d\d-\d\d-\d\d$/.test(c[k]||'')&&Number.isFinite(Date.parse(c[k]))?c[k]:null;const deadline=dt('deadline'),start_date=dt('start_date'),end_date=dt('end_date');if(start_date&&end_date&&end_date<start_date)throw Error('Дата окончания раньше начала');if(c.indexing_status&& !['unknown','claimed','verified'].includes(c.indexing_status))throw Error('Неверный статус индексации');return {name,url,country,city,topic,description,deadline,start_date,end_date,indexing:[],indexing_status:'unknown',indexing_note:'Индексация не подтверждена',discovery:'admin',review_status:'verified_by_admin',fee_status:'unknown',fee_amount:null,fee_currency:null,publication_fee_status:'unknown',publication_fee_amount:null,publication_fee_currency:null,event_languages:clearText(c.languages,150).split(/[,;]+/).map(x=>x.trim()).filter(Boolean),sections:clearText(c.sections,20000).split(/\n+/).map(x=>x.trim()).filter(Boolean).slice(0,120),source_checked_at:new Date().toISOString(),added_at:new Date().toISOString()};}
function slug(n){return n.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9\u0400-\u04ff]+/g,'-').replace(/^-|-$/g,'').slice(0,85)||'conference';}
function b64bytes(s){const m=/^data:image\/(png|jpeg|webp);base64,([a-zA-Z0-9+/=]+)$/.exec(s||'');if(!m)throw Error('Поддерживаются PNG, JPG, WebP');if(m[2].length>2_100_000)throw Error('Изображение слишком большое (до 1,5 МБ)');return {bytes:m[2],ext:m[1]==='jpeg'?'jpg':m[1]};}
async function storeImage(e,pic,id){const im=b64bytes(pic),path='assets/conference-images/'+id+'.'+im.ext;const old=await contents(e,path);if(old)throw Error('Такой файл изображения уже существует');await gh(e,repo(e)+'/contents/'+path,{method:'PUT',body:JSON.stringify({message:'Admin: add conference image '+id,content:im.bytes,branch:'main'})});return path;}
async function loadImg(u){if(!safeURL(u))return null;const r=await fetch(u,{redirect:'manual',signal:AbortSignal.timeout(8000)});if(!r.ok||r.status>=300)return null;const ct=r.headers.get('content-type')||'';if(!/^image\/(png|jpeg|webp)(?:;|$)/i.test(ct))return null;const b=await r.arrayBuffer();if(b.byteLength>1_500_000)return null;return 'data:'+ct.split(';')[0]+';base64,'+b64url(b).replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-b64url(b).length%4)%4);}
async function publish(e,obj){const x=validateConf(obj);const file=await contents(e,'data/conferences.json');if(!file)throw Error('data/conferences.json не найден');const data=JSON.parse(file.text);if(!Array.isArray(data.conferences))throw Error('Неправильная структура каталога');const normalized=u=>new URL(u).hostname.toLowerCase()+new URL(u).pathname.replace(/\/$/,'');if(data.conferences.some(c=>c.url&&normalized(c.url)===normalized(x.url)))throw Error('Этот официальный URL уже есть в каталоге');if(data.conferences.some(c=>c.name?.toLowerCase()===x.name.toLowerCase()&&c.start_date===x.start_date))throw Error('Похоже, такая конференция уже существует');let id=slug(x.name);if(data.conferences.some(c=>c.id===id))id+='-'+Math.random().toString(36).slice(2,7);x.id=id;let picture=obj.image_data||null;if(!picture&&obj.image_url){try{picture=await loadImg(obj.image_url);}catch{}}
if(picture){x.image_url='/research-navigator/'+await storeImage(e,picture,id);x.image_source=obj.image_data?'admin_upload':'official_metadata_unverified';}
data.conferences.push(x);data.updated_at=new Date().toISOString();await put(e,'data/conferences.json',JSON.stringify(data,null,2)+'\n',file.sha);return {id,name:x.name};}

// Safe merge: existing data remains authoritative until owner selects each change.
const MERGE_FIELDS=['name','country','city','deadline','start_date','end_date','topic','description','event_languages','sections'];
const MERGE_LABELS={name:'Название',country:'Страна',city:'Город',deadline:'Дедлайн',start_date:'Начало',end_date:'Окончание',topic:'Научные направления',description:'Описание',event_languages:'Языки проведения',sections:'Topics / секции'};
function normalizeConfURL(value){try{const u=new URL(value);let host=u.hostname.toLowerCase().replace(/^www\./,'');let pathname=u.pathname.replace(/\/+$/,'')||'/';return host+pathname+(u.search||'');}catch{return '';}}
function canonName(s){return String(s||'').toLowerCase().replace(/[\s\u2013\u2014\-_,.;:()]+/g,' ').trim();}
function candidateRecord(obj){const x=validateConf(obj);return x;}
function findExisting(data,obj){const u=normalizeConfURL(obj.url),name=canonName(obj.name);return data.conferences.find(c=>u&&normalizeConfURL(c.url)===u)||data.conferences.find(c=>name&&canonName(c.name)===name&&(!obj.start_date||!c.start_date||c.start_date===obj.start_date))||null;}
function asValue(c,k){return k==='event_languages'?Array.isArray(c.event_languages)?c.event_languages:[]:k==='sections'?Array.isArray(c.sections)?c.sections:[]:c[k]??null;}
function emptyValue(v){return v===null||v===undefined||v===''||(Array.isArray(v)&&!v.length);}
function cleanMergeValue(k,v){if(k==='sections'){if(!Array.isArray(v))return [];return v.filter(x=>typeof x==='string'&&x.trim()).map(x=>clearText(x,250)).slice(0,30);}
if(k==='event_languages'){return Array.isArray(v)?v.filter(x=>typeof x==='string'&&x.trim()).map(x=>clearText(x,60)).slice(0,10):[];}
return v;}
function mergeDiff(existing,incoming){return MERGE_FIELDS.flatMap(k=>{
const old=asValue(existing,k),fresh=cleanMergeValue(k,asValue(incoming,k));if(emptyValue(fresh))return [];
const oldStable=JSON.stringify(old),newStable=JSON.stringify(fresh);if(oldStable===newStable)return [];
if(k==='sections'&&Array.isArray(old)&&old.length){const oldStrings=new Set(old.map(v=>JSON.stringify(v).toLowerCase()));const additions=fresh.filter(v=>!oldStrings.has(JSON.stringify(v).toLowerCase()));if(!additions.length)return [];return [{key:k,label:MERGE_LABELS[k],old,newValue:[...old,...additions].slice(0,60),kind:'append',protected:false}];}
if(k==='event_languages'&&Array.isArray(old)&&old.length){const known=new Set(old.map(x=>String(x).toLowerCase()));const extra=fresh.filter(x=>!known.has(String(x).toLowerCase()));if(!extra.length)return [];return [{key:k,label:MERGE_LABELS[k],old,newValue:[...old,...extra],kind:'append',protected:false}];}
return [{key:k,label:MERGE_LABELS[k],old,newValue:fresh,kind:emptyValue(old)?'fill':'replace',protected:!emptyValue(old)}];});}
function publicMergeDiff(diffs){return diffs.map(({key,label,old,newValue,kind,protected:locked})=>({key,label,old,newValue,kind,protected:locked}));}
async function mergePreview(e,obj){const incoming=candidateRecord(obj),file=await contents(e,'data/conferences.json');if(!file)throw Error('Каталог не найден');const data=JSON.parse(file.text);if(!Array.isArray(data.conferences))throw Error('Формат каталога не поддерживается');const existing=findExisting(data,incoming);if(!existing)return {exists:false};return {exists:true,id:existing.id,name:existing.name,url:existing.url,revision:file.sha,diffs:publicMergeDiff(mergeDiff(existing,incoming)),review_status:existing.review_status||'',indexing_status:existing.indexing_status||''};}
async function mergeCommit(e,obj){const incoming=candidateRecord(obj),selected=Array.isArray(obj.selected)?obj.selected:[];
if(!selected.length)throw Error('Отметьте хотя бы одно поле для обновления');if(selected.length>MERGE_FIELDS.length||selected.some(k=>!MERGE_FIELDS.includes(k))||new Set(selected).size!==selected.length)throw Error('Некорректный набор изменений');
const file=await contents(e,'data/conferences.json');if(!file)throw Error('Каталог не найден');if(!obj.revision||file.sha!==obj.revision)throw Error('Каталог был изменен после просмотра. Обновите сравнение перед сохранением');
const data=JSON.parse(file.text);if(!Array.isArray(data.conferences))throw Error('Формат каталога не поддерживается');const existing=findExisting(data,incoming);if(!existing||existing.id!==obj.existing_id)throw Error('Конференция изменилась или не найдена. Обновите сравнение');
const available=mergeDiff(existing,incoming),byKey=new Map(available.map(x=>[x.key,x]));if(selected.some(k=>!byKey.has(k)))throw Error('Изменения устарели, обновите сравнение');
const changingProtected=selected.filter(k=>byKey.get(k).protected);
if(changingProtected.length&&obj.confirm_verified_overwrite!==true)throw Error('Для замены заполненных полей требуется отдельное подтверждение');
const changes=[];for(const k of selected){const d=byKey.get(k);existing[k]=d.newValue;changes.push({field:k,old:d.old,new:d.newValue,mode:d.kind});}
// Preserve all unrelated record keys: id, indexing, fee, image, publication, SEO fields, and manual verification state.
existing.updated_at=new Date().toISOString();const history=Array.isArray(existing.admin_merge_history)?existing.admin_merge_history:[];history.push({at:existing.updated_at,by:'github-owner',source:'admin',changes});existing.admin_merge_history=history.slice(-30);
data.updated_at=existing.updated_at;
try{await put(e,'data/conferences.json',JSON.stringify(data,null,2)+'\n',file.sha);}catch(err){if(String(err).includes('GitHub 409')||String(err).includes('GitHub 422'))throw Error('Каталог изменился параллельно. Обновите сравнение');throw err;}
return {ok:true,id:existing.id,name:existing.name,updated_fields:selected,count:changes.length};}


// === Research Navigator v12.6: archival administration ===
function readArchiveDocument(raw) {
  if (!raw) return {conferences:[]};
  const data=JSON.parse(raw);
  if(Array.isArray(data.conferences)) return data;
  if(Array.isArray(data.archived_conferences))return {...data,conferences:data.archived_conferences};
  throw Error('Неизвестная структура архивного файла');
}
function isoDate(x) {
  if(typeof x!=='string'||!/^20\d\d-\d\d-\d\d$/.test(x))return null;
  const d=new Date(x+'T12:00:00Z');
  return !Number.isNaN(d.getTime())&&d.toISOString().slice(0,10)===x?x:null;
}
function todayAlmaty(){return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Almaty',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());}
async function listArchived(e){
  const file=await contents(e,'data/archived_conferences.json');
  const raw=readArchiveDocument(file?.text);
  const items=raw.conferences.map(x=>({id:String(x.id||''),name:String(x.name||''),city:String(x.city||''),country:String(x.country||''),deadline:x.deadline||null,archived_on:x.archive_meta?.archived_on||null,reason:x.archive_meta?.reason||x.lifecycle_status||'unknown',url:x.url||'',start_date:x.start_date||null}));
  items.sort((a,b)=>String(b.archived_on||'').localeCompare(String(a.archived_on||''))||a.name.localeCompare(b.name));
  return {items,total:items.length,today:todayAlmaty()};
}
async function atomicSaveTwo(e,active,archive){
  const refPath=repo(e)+'/git/ref/heads/main';
  const ref=await gh(e,refPath);
  const head=ref.object.sha;
  const commit=await gh(e,repo(e)+'/git/commits/'+head);
  const data=[
    {path:'data/conferences.json',content:JSON.stringify(active,null,2)+'\n'},
    {path:'data/archived_conferences.json',content:JSON.stringify(archive,null,2)+'\n'}
  ];
  const tree=await gh(e,repo(e)+'/git/trees',{method:'POST',body:JSON.stringify({base_tree:commit.tree.sha,tree:data.map(x=>({path:x.path,mode:'100644',type:'blob',content:x.content}))})});
  const newCommit=await gh(e,repo(e)+'/git/commits',{method:'POST',body:JSON.stringify({message:'Admin: restore archived conference',tree:tree.sha,parents:[head]})});
  try{
    await gh(e,refPath,{method:'PATCH',body:JSON.stringify({sha:newCommit.sha,force:false})});
  }catch(err){throw Error('Конфликт обновления GitHub: каталог изменился. Обновите список архива и повторите операцию.');}
}
async function restoreArchived(e,b){
  const id=String(b.id||'').trim();
  if(!id||id.length>160)throw Error('Некорректный ID конференции');
  const activeFile=await contents(e,'data/conferences.json');
  const archiveFile=await contents(e,'data/archived_conferences.json');
  if(!activeFile||!archiveFile)throw Error('Активный каталог или архив не найден');
  const active=JSON.parse(activeFile.text),archive=readArchiveDocument(archiveFile.text);
  if(!Array.isArray(active.conferences))throw Error('Неправильная структура активного каталога');
  const matches=archive.conferences.filter(x=>String(x.id||'')===id);
  if(matches.length!==1)throw Error('Архивная запись не найдена или дублируется');
  const record=matches[0];
  if(active.conferences.some(x=>String(x.id)===id))throw Error('Конференция с этим ID уже есть в каталоге');
  const normalizeUrl=u=>{try{const z=new URL(u);return z.hostname.toLowerCase().replace(/^www\./,'')+z.pathname.replace(/\/$/,'');}catch{return '';}};
  const urlKey=normalizeUrl(record.url);
  if(urlKey&&active.conferences.some(x=>normalizeUrl(x.url)===urlKey))throw Error('Конференция с тем же официальным URL уже активна');
  const today=todayAlmaty(),oldDeadline=isoDate(record.deadline);
  const nextDeadline=b.new_deadline?isoDate(b.new_deadline):oldDeadline;
  if(!nextDeadline||nextDeadline<today)throw Error('Для восстановления укажите подтвержденный новый дедлайн: сегодня или позже');
  if(b.new_deadline&&!isoDate(b.new_deadline))throw Error('Неправильный формат нового дедлайна');
  if(b.new_deadline&&(!b.confirm_source||!safeURL(b.source_url)))throw Error('Подтвердите изменение дедлайна и укажите HTTPS-источник');
  const restored={...record};
  delete restored.archive_meta;delete restored.lifecycle_status;
  if(b.new_deadline&&b.new_deadline!==oldDeadline){
    restored.deadline=nextDeadline;
    restored.deadline_source_url=b.source_url;
    restored.deadline_verified_at=new Date().toISOString();
    restored.deadline_verified_by='admin';
  }
  restored.restored_at=new Date().toISOString();
  restored.restoration_history=[...(Array.isArray(record.restoration_history)?record.restoration_history:[]),{at:restored.restored_at,previous_deadline:record.deadline||null,new_deadline:nextDeadline,source_url:b.source_url||record.deadline_source_url||record.url||'',by:'github-owner'}].slice(-30);
  const updatedArchive={...archive,conferences:archive.conferences.filter(x=>String(x.id)!==id),updated_at:new Date().toISOString()};
  const updatedActive={...active,conferences:[...active.conferences,restored],updated_at:new Date().toISOString()};
  await atomicSaveTwo(e,updatedActive,updatedArchive);
  return {ok:true,id,name:restored.name,deadline:nextDeadline};
}
// === End archival administration ===

export default {async fetch(req,e){const headers=cors(req,e),url=new URL(req.url),p=url.pathname;const answer=(x,s=200)=>json(x,s,headers);try{
if(req.method==='OPTIONS')return new Response(null,{status:204,headers:{...headers,'Access-Control-Allow-Methods':'GET, POST, OPTIONS','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Max-Age':'600'}});
if(!e.SITE_URL||!e.SESSION_KEY||!e.REPO_OWNER||!e.REPO_NAME)return answer({error:'Worker not configured'},503);
if(p==='/api/config'&&req.method==='GET')return answer({site:e.SITE_URL,turnstileSiteKey:e.TURNSTILE_SITEKEY||'',proposalsEnabled:!!e.TURNSTILE_SECRET});
if(p==='/auth/login'){if(!e.OAUTH_CLIENT_ID||!e.OAUTH_CLIENT_SECRET||!e.OWNER_GITHUB_ID)return answer({error:'OAuth not configured'},503);const state=await pack(e.SESSION_KEY,{nonce:crypto.randomUUID(),exp:Math.floor(Date.now()/1000)+600});return Response.redirect('https://github.com/login/oauth/authorize?'+new URLSearchParams({client_id:e.OAUTH_CLIENT_ID,redirect_uri:url.origin+'/auth/callback',scope:'read:user',state}),302);}
if(p==='/auth/callback'){const state=await unpack(e.SESSION_KEY,url.searchParams.get('state')),code=url.searchParams.get('code');if(!state||!code)return new Response('Invalid login state',{status:403});const tr=await fetch('https://github.com/login/oauth/access_token',{method:'POST',headers:{'Accept':'application/json','Content-Type':'application/json'},body:JSON.stringify({client_id:e.OAUTH_CLIENT_ID,client_secret:e.OAUTH_CLIENT_SECRET,code,redirect_uri:url.origin+'/auth/callback'})});const tok=(await tr.json()).access_token;if(!tok)return new Response('GitHub OAuth failure',{status:403});const ur=await fetch('https://api.github.com/user',{headers:{Authorization:'Bearer '+tok,'User-Agent':'ResearchNavigatorAdmin','Accept':'application/vnd.github+json'}});if(!ur.ok)return new Response('Could not verify GitHub account',{status:403});const user=await ur.json();if(String(user.id)!==String(e.OWNER_GITHUB_ID))return new Response('Access denied: administrator only',{status:403});const session=await pack(e.SESSION_KEY,{id:user.id,role:'owner',exp:Math.floor(Date.now()/1000)+7200});return Response.redirect(e.SITE_URL.replace(/\/$/,'')+'/admin.html#session='+session,302);}
if(p==='/api/admin/me')return await check(req,e)?answer({authenticated:true,owner:e.REPO_OWNER}):answer({authenticated:false},401);
if(p==='/api/suggest'&&req.method==='POST'){if(req.headers.get('Origin')!==new URL(e.SITE_URL).origin)return answer({error:'Invalid origin'},403);const b=await req.json();if(b.website)return answer({ok:true});if(!(await verifyTurnstile(b.turnstile,req,e)))return answer({error:'Подтвердите, что вы не робот'},400);const target=safeURL(b.url);if(!target)return answer({error:'Укажите корректную HTTPS-ссылку'},400);const note=clearText(b.note,700);const title='[RN suggestion] '+new URL(target).hostname+' · '+target.slice(-65);const body=['Предложено посетителем Research Navigator.','',`URL: ${target}`,'',`Комментарий: ${note||'нет'}`,'','Статус: ожидает решения администратора.'].join('\n');const issue=await gh(e,repo(e)+'/issues',{method:'POST',body:JSON.stringify({title,body})});return answer({ok:true,issue:issue.number});}
if(!(await check(req,e)))return answer({error:'Доступ только владельцу'},401);
if(p==='/api/admin/archive'&&req.method==='GET')return answer(await listArchived(e));
if(p==='/api/admin/archive/restore'&&req.method==='POST'){const b=await req.json();return answer(await restoreArchived(e,b));}
if(p==='/api/admin/suggestions'&&req.method==='GET'){const all=await gh(e,repo(e)+'/issues?state=open&per_page=100&sort=created&direction=desc');return answer({items:all.filter(i=>!i.pull_request&&i.title.startsWith('[RN suggestion]')).map(i=>({number:i.number,title:i.title,body:i.body,created_at:i.created_at,url:i.html_url}))});}
if(p==='/api/admin/merge-preview'&&req.method==='POST'){const b=await req.json();return answer(await mergePreview(e,b));}
if(p==='/api/admin/merge-commit'&&req.method==='POST'){const b=await req.json();return answer(await mergeCommit(e,b));}
if(p==='/api/admin/preview'&&req.method==='POST'){const b=await req.json();return answer(await getMetadata(b.url));}
if(p==='/api/admin/publish'&&req.method==='POST'){const b=await req.json();const result=await publish(e,b);if(b.issue_number){const n=Number(b.issue_number);if(Number.isInteger(n)&&n>0){const issue=await gh(e,repo(e)+'/issues/'+n);if(!issue.title.startsWith('[RN suggestion]'))throw Error('Неверный тип заявки');await gh(e,repo(e)+'/issues/'+n,{method:'PATCH',body:JSON.stringify({state:'closed',state_reason:'completed'})});}}return answer({ok:true,...result});}
if(p==='/api/admin/reject'&&req.method==='POST'){const b=await req.json(),n=Number(b.issue_number);if(!Number.isInteger(n)||n<1)return answer({error:'Wrong issue'},400);const issue=await gh(e,repo(e)+'/issues/'+n);if(!issue.title.startsWith('[RN suggestion]'))return answer({error:'Wrong issue type'},400);await gh(e,repo(e)+'/issues/'+n,{method:'PATCH',body:JSON.stringify({state:'closed',state_reason:'not_planned'})});return answer({ok:true});}
return answer({error:'Not found'},404);
}catch(err){const s=String(err.message||err);return answer({error:s.slice(0,300)},/Too large|слишком|Некоррект|Укажите|Неверн|существ|поддержива|before|wrong|не найден|неправил|уже есть|дубликат/i.test(s)?400:500);}}};