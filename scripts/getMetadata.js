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
}
