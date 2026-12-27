#!/usr/bin/env python3
"""Fair-budget regional discovery. Designed as a supplement to update_catalog.py.

Conservative rules:
- Each of seven countries receives its own crawl budget.
- A listing/link is never sufficient evidence for a conference: fetch a landing page.
- Aggregator records require an explicit matching venue country on that page.
- Claimed Scopus/indexing, fees and deadlines are never assumed.
- Existing verified fields and manually reviewed records are not overwritten.
- Network errors become report rows, not silent success.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit, unquote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
COUNTRIES = ('Казахстан','Узбекистан','Кыргызстан','Азербайджан','Армения','Таджикистан','Туркменистан')
CITY_COUNTRY = {'алматы':'Казахстан','астана':'Казахстан','ташкент':'Узбекистан','tashkent':'Узбекистан',
 'самарканд':'Узбекистан','samarkand':'Узбекистан','бишкек':'Кыргызстан','bishkek':'Кыргызстан',
 'баку':'Азербайджан','baku':'Азербайджан','ереван':'Армения','yerevan':'Армения',
 'душанбе':'Таджикистан','dushanbe':'Таджикистан','ашхабад':'Туркменистан','ashgabat':'Туркменистан'}
PLACE_ALIASES = {'Казахстан':['kazakhstan','қазақстан','казахстан'],
 'Узбекистан':['uzbekistan','oʻzbekiston','o’zbekiston','ozbekiston','узбекистан'],
 'Кыргызстан':['kyrgyzstan','kyrgyz republic','кыргызстан','киргизия'],
 'Азербайджан':['azerbaijan','азербайджан'],
 'Армения':['armenia','армения'],
 'Таджикистан':['tajikistan','таджикистан'],
 'Туркменистан':['turkmenistan','туркменистан']}
CONF = re.compile(r'conference|symposium|congress|коллоквиум|конференц|симпозиум|конгресс|форум|forum|ғылыми.{0,20}конференц|ilmiy.{0,25}konferens',re.I)
YEARS = re.compile(r'\b202[789]\b')
LINK_HINT = re.compile(r'conference|symposium|congress|forum|event|science|research|конференц|симпозиум|конгресс|наук|анонс|konferens|call.for.papers|abstract|submission|ғылыми',re.I)
IGNORE = re.compile(r'\.(?:jpg|png|gif|svg|webp|docx?|xlsx?|pptx?|zip|mp4)(?:$|\?)',re.I)
DATE_LABEL = re.compile(r'(?:paper|abstract|full.paper|submission|application|при[её]м|срок.{0,12}подач|deadline|қабылдау|topshirish).{0,36}(?:deadline|until|by|до|\b\d{1,2}\b)',re.I)
D_M_Y = re.compile(r'\b(\d{1,2})[./](\d{1,2})[./](20\d{2})\b')
Y_M_D = re.compile(r'\b(20\d{2})-(\d{2})-(\d{2})\b')
MONTHS = {'january':1,'february':2,'march':3,'april':4,'may':5,'june':6,'july':7,'august':8,'september':9,'october':10,'november':11,'december':12,
 'января':1,'февраля':2,'марта':3,'апреля':4,'мая':5,'июня':6,'июля':7,'августа':8,'сентября':9,'октября':10,'ноября':11,'декабря':12}
MONTH_PATTERN = re.compile(r'\b(\d{1,2})\s+('+ '|'.join(MONTHS) +r')\s+(20\d{2})\b',re.I)

class Reader(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.text=[];self.in_link=False;self.label=[];self.href='';self.title='';self.in_title=False;self.skip=0
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag in ('script','style','noscript'):self.skip+=1
  if tag in ('p','li','h1','h2','h3','h4','br','tr','section'):self.text.append('\n')
  if tag=='a':self.in_link=True;self.href=a.get('href','');self.label=[]
  if tag=='title':self.in_title=True
 def handle_endtag(self,tag):
  if tag=='a' and self.in_link:
   self.links.append((self.href,' '.join(' '.join(self.label).split())[:220]));self.in_link=False
  if tag=='title':self.in_title=False
  if tag in ('script','style','noscript'):self.skip=max(0,self.skip-1)
 def handle_data(self,data):
  if self.skip:return
  self.text.append(data)
  if self.in_link:self.label.append(data)
  if self.in_title:self.title+=data

def canon(url):
 p=urlsplit(url)
 return urlunsplit((p.scheme.lower(),p.netloc.lower().removeprefix('www.'),p.path.rstrip('/') or '/',p.query,''))

def host(url):return (urlsplit(url).hostname or '').lower().removeprefix('www.')

def safe_url(url):return urlsplit(url).scheme=='https' and bool(host(url)) and not IGNORE.search(urlsplit(url).path) and len(url)<500

def decode_response(response):
 raw=response.read(800_000);enc=response.headers.get_content_charset() or 'utf-8'
 return raw.decode(enc,'replace')

def get_page(url,timeout=7):
 req=Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; ResearchNavigator/12.2; academic conference discovery)','Accept':'text/html,application/xhtml+xml'})
 with urlopen(req,timeout=timeout) as response:
  content_type=response.headers.get('Content-Type','').lower()
  if 'html' not in content_type:raise ValueError('not_html')
  html=decode_response(response)
 p=Reader();p.feed(html)
 return {'url':url,'title':' '.join(p.title.split()),'body':'\n'.join(' '.join(ln.split()) for ln in ''.join(p.text).splitlines() if ln.strip())[:50000], 'links':p.links}

def run_batch(items,threads=5):
 results=[]
 with ThreadPoolExecutor(max_workers=threads) as executor:
  fut={executor.submit(get_page,item['url']):item for item in items}
  for f in as_completed(fut):
   item=fut[f]
   try:results.append((item,f.result(),None))
   except (HTTPError,URLError,TimeoutError,OSError,ValueError,UnicodeError) as exc:results.append((item,None,type(exc).__name__))
 return sorted(results,key=lambda it:it[0]['url'])

def explicit_country(body,country):
 # To avoid classifying an international partner merely from its homepage, require locality of conference venue.
 snippet=body[:20000].lower()
 if country=='Казахстан':return True
 marks=PLACE_ALIASES[country]
 citymarks={name for name,ct in CITY_COUNTRY.items() if ct==country}
 near_venue=re.compile(r'(?:venue|location|held in|takes place in|место проведения|г\.\s*|город|manzil|place)\s*[:\-–]?\s*([^\n]{0,130})',re.I)
 excerpts=[m.group(1).lower() for m in near_venue.finditer(body[:20000])]
 if any(any(alias in ex for alias in marks) or any(c in ex for c in citymarks) for ex in excerpts):return True
 # Event's headline/first paragraph can explicitly include the city/country; do not infer from organization links.
 return any(alias in snippet[:500] for alias in marks) or any(c in snippet[:400] for c in citymarks)

def is_russian_venue(body):
 return bool(re.search(r'(?:venue|location|held in|место проведения|город)\s*[:\-–]?\s*[^\n]{0,80}\b(?:moscow|москва|saint.petersburg|санкт.петербург|russian federation|российская федерация)\b',body[:18000],re.I))

def valid_event(page,country,third_party):
 b=page['title']+'\n'+page['body']
 return (len(page['body'])>=150 and YEARS.search(b[:16000]) and CONF.search(b[:16000]) and
         not is_russian_venue(b) and (not third_party or explicit_country(b,country)))

def parse_date(s):
 for rex,order in ((Y_M_D,'ymd'),(D_M_Y,'dmy')):
  m=rex.search(s)
  if m:
   pieces=list(map(int,m.groups()))
   y,mo,d=pieces if order=='ymd' else (pieces[2],pieces[1],pieces[0])
   try:return date(y,mo,d).isoformat()
   except ValueError:pass
 m=MONTH_PATTERN.search(s)
 if m:
  try:return date(int(m.group(3)),MONTHS[m.group(2).lower()],int(m.group(1))).isoformat()
  except ValueError:pass
 return None

def extract_deadline(text):
 """Only unambiguous dates on lines bearing explicit submission labels, never a generic event date."""
 dates=[]
 lines=text.splitlines()
 for i,line in enumerate(lines):
  if not DATE_LABEL.search(line):continue
  d=parse_date(line) or (parse_date(lines[i+1]) if i+1<len(lines) and len(lines[i+1])<90 else None)
  if d and date.fromisoformat(d).year>=date.today().year:
   dates.append((d,line[:200]))
 dates=set(dates)
 values={d for d,_ in dates}
 return next(iter(values)) if len(values)==1 else None

def identity(page):
 # Stable URL identity; titles are intentionally not used for automatic merges.
 return 'auto-'+hashlib.sha256(canon(page['url']).encode()).hexdigest()[:12]

def clean_name(page):
 name=page['title'][:150].strip()
 if not (CONF.search(name) and YEARS.search(name)):
  first=next((ln.strip() for ln in page['body'].splitlines()[:12] if CONF.search(ln) and YEARS.search(ln) and len(ln)<160),'')
  name=first or name
 return name if CONF.search(name) and YEARS.search(name) and 12<=len(name)<=160 else None

def load_data(path):
 if path.exists():return json.loads(path.read_text(encoding='utf-8'))
 return {'conferences':[]}

def record_url(rec):return canon(rec.get('url') or '')

def run(root=ROOT,source_path=None,fetcher=None,offline=False):
 fetcher=fetcher or run_batch
 source_path=source_path or root/'scripts'/'country_sources.json'
 sources=json.loads(source_path.read_text(encoding='utf-8')).get('sources',[])
 primary=root/'data'/'conferences.json';payload=load_data(primary);records=payload['conferences']
 stats={c:Counter() for c in COUNTRIES};errors={c:[] for c in COUNTRIES};deadline_conflicts=[];new_entries=[]
 now=datetime.now(timezone.utc).isoformat(timespec='seconds')
 # Existing data and its identifiers are authoritative for compatibility with favorites.
 existing={record_url(r):r for r in records if r.get('url')}
 # A source is an index or a dedicated CFP; only matching event landing pages can be inserted.
 per_country=defaultdict(list)
 for row in sources:
  if row.get('country') not in COUNTRIES or not safe_url(row.get('url','')):continue
  if row['country']=='Россия':continue
  if canon(row['url']) not in {canon(v['url']) for v in per_country[row['country']]}:
   per_country[row['country']].append(row)
 for country in COUNTRIES:
  selected=per_country[country][:12]
  # Kazakhstan already has 36 roots in original collector: fair budget here is for new regions.
  if country=='Казахстан':
   stats[country]['sources_configured']=36
   stats[country]['existing_in_catalog']=sum(1 for r in records if r.get('country')==country)
   continue
  st=stats[country];st['sources_configured']=len(per_country[country]);st['sources_scheduled']=len(selected)
  if offline:continue
  first=fetcher(selected)
  indices=[];direct=[];candidate_pages=[]
  for seed,page,error in first:
   if error:
    st['sources_unavailable']+=1;errors[country].append({'url':seed['url'],'error':error});continue
   st['sources_reachable']+=1;st['pages_checked']+=1
   if seed.get('kind') in ('official_cfp','dedicated_cfp','cfp_aggregator','partner_announcement'):
    direct.append({'url':seed['url'],'city':seed['city'],'country':country,'kind':seed['kind'],'cached_page':page})
   for href,label in page['links']:
    link=urljoin(page['url'],href)
    if not safe_url(link) or host(link)!=host(page['url']):continue
    if not LINK_HINT.search(label+' '+unquote(urlsplit(link).path)):continue
    meta={'url':link,'city':seed['city'],'country':country,'kind':seed['kind']}
    if YEARS.search(label+' '+link):candidate_pages.append(meta)
    else:indices.append(meta)
  def dedup(xs,cap):
   out=[];seen=set()
   for x in xs:
    key=canon(x['url'])
    if key not in seen:
     seen.add(key);out.append(x)
    if len(out)>=cap:break
   return out
  # One independent batch of up to 5 indexes; deterministic ordering.
  indices=dedup(sorted(indices,key=lambda x:x['url']),5)
  if indices:
   for ix,page,err in fetcher(indices):
    if err:
     st['pages_failed']+=1;errors[country].append({'url':ix['url'],'error':err});continue
    st['pages_checked']+=1
    for href,label in page['links']:
     link=urljoin(ix['url'],href)
     if safe_url(link) and host(link)==host(ix['url']) and YEARS.search(link+' '+label) and LINK_HINT.search(link+' '+label):
      candidate_pages.append({'url':link,'city':ix['city'],'country':country,'kind':ix['kind']})
  all_candidates=dedup(sorted(candidate_pages,key=lambda x:x['url'])+direct,12)
  st['candidates_found']=len(all_candidates)
  # Recheck existing conference landing pages even if the country currently has no new sources.
  known=[]
  for rec in records:
   c=rec.get('country') or CITY_COUNTRY.get(str(rec.get('city','')).lower(),'')
   if c==country and safe_url(rec.get('url','')):
    known.append({'url':rec['url'],'city':rec.get('city',''),'country':country,'kind':'existing'})
  targets=dedup(all_candidates,12)
  existing_rechecks=dedup(sorted(known,key=lambda x:x['url']),8)
  # Gather with per-country budget; avoid duplicate URL fetch.
  processed={canon(x['url']) for x in targets}
  for x in existing_rechecks:
   if canon(x['url']) not in processed:targets.append(x);processed.add(canon(x['url']))
  st['existing_scheduled']=len(existing_rechecks)
  cached={canon(x['url']):x['cached_page'] for x in direct}
  live=[x for x in targets if canon(x['url']) not in cached]
  results=[(x,cached[canon(x['url'])],None) for x in targets if canon(x['url']) in cached]+fetcher(live)
  for target,page,err in results:
   if err:
    st['pages_failed']+=1;errors[country].append({'url':target['url'],'error':err});continue
   st['pages_checked']+=1
   u=canon(target['url'])
   rec=existing.get(u)
   if rec is not None:
    st['existing_rechecked']+=1
    # Never replace a confirmed deadline or modify source if it is absent/ambiguous.
    deadline=extract_deadline(page['body'])
    if deadline and not rec.get('deadline') and rec.get('review_status')!='verified':
     rec['deadline']=deadline;rec['deadline_source_url']=page['url'];rec['deadline_verification_status']='extracted_unverified'
     st['deadlines_filled']+=1
    elif deadline and rec.get('deadline') and deadline!=rec['deadline']:
     # A mismatch may reflect an extension, an abstract/full-paper distinction or a parse error.
     # Do not overwrite verified dates without resolving its context.
     st['deadline_conflicts']+=1
     deadline_conflicts.append({'country':country,'conference_id':rec.get('id'),'url':page['url'],
      'stored_deadline':rec['deadline'],'source_candidate':deadline})
    rec['source_checked_at']=now
    continue
   st['candidates_checked']+=1
   third_party=target['kind'] in ('cfp_aggregator','partner_announcement')
   if not valid_event(page,country,third_party):
    st['candidates_rejected']+=1;continue
   name=clean_name(page)
   if not name:
    st['candidates_rejected']+=1;continue
   # Preserve existing record from same canonical URL even after discovery scan.
   deadline=extract_deadline(page['body'])
   new={'id':identity(page),'name':name,'city':target['city'],'country':country,
     'location_status':'inferred_from_source_needs_verification',
     'start_date':None,'end_date':None,'deadline':deadline,'topic':'Требует уточнения по CFP',
     'description':'Автоматически обнаруженное предварительное объявление. Проверьте источник, формат публикации и дедлайн.',
     'url':page['url'],'discovery':'automatic_regional','review_status':'pending',
     'source_checked_at':now,'indexing':[],'indexing_status':'unknown',
     'indexing_note':'Индексация конкретного сборника не проверена.',
     'event_languages':[],'fee_status':'unknown','fee_amount':None,'fee_currency':None,
     'publication_fee_status':'unknown','publication_fee_amount':None,'publication_fee_currency':None,
     'participation_format':'unknown','categories':[],'sections':[],'tracks':[],
     'sections_review_status':'not_extracted','deadline_verification_status':'extracted_unverified' if deadline else 'unknown'}
   if deadline:new['deadline_source_url']=page['url']
   records.append(new);existing[u]=new;new_entries.append(new);st['added']+=1
  st['existing_in_catalog']=sum(1 for rec in records if rec.get('country')==country)
 # Report even if all sources fail, without overwriting previous catalog.
 report={'schema_version':1,'updated_at':now,'policy':'unverified new candidates; official evidence required','countries':{},'unavailable_sources':errors,'deadline_conflicts':deadline_conflicts,'new_candidate_ids':[x['id'] for x in new_entries]}
 for c in COUNTRIES:
  report['countries'][c]={k:int(v) for k,v in stats[c].items()}
  for key in ('sources_configured','sources_scheduled','sources_reachable','sources_unavailable','pages_checked','pages_failed','candidates_found','candidates_checked','candidates_rejected','added','existing_scheduled','existing_rechecked','deadlines_filled','deadline_conflicts','existing_in_catalog'):
   report['countries'][c].setdefault(key,0)
 out=root/'data'/'regional_discovery_report.json';out.parent.mkdir(parents=True,exist_ok=True)
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 if new_entries:
  payload['updated_at']=now
  primary.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 elif any(stats[c]['deadlines_filled'] for c in COUNTRIES):
  payload['updated_at']=now;primary.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 md=['## Research Navigator: региональный мониторинг','', '| Страна | Источники проверены | Доступны | Недоступны | Кандидаты | Новых | Дедлайны заполнены |','|---|---:|---:|---:|---:|---:|---:|']
 for c in COUNTRIES:
  s=report['countries'][c]
  md.append(f"| {c} | {s['sources_scheduled']} | {s['sources_reachable']} | {s['sources_unavailable']} | {s['candidates_found']} | {s['added']} | {s['deadlines_filled']} |")
 md+=['','### Изменения дедлайнов, требующие проверки']
 if deadline_conflicts:
  for x in deadline_conflicts:md.append(f"- {x['country']} · {x['conference_id']}: в каталоге {x['stored_deadline']}, в источнике {x['source_candidate']} — {x['url']}")
 else:md.append('Противоречий не обнаружено.')
 md+=['','### Недоступные источники']
 for c in COUNTRIES:
  if errors[c]:
   md.append(f'**{c}**')
   for x in errors[c][:12]:md.append(f"- `{x['error']}` — {x['url']}")
 if not any(errors.values()):md.append('Ошибок получения не зарегистрировано.')
 markdown='\n'.join(md)+'\n'
 summary=root/'data'/'regional_discovery_summary.md';summary.write_text(markdown,encoding='utf-8')
 print(markdown)
 return report

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--offline',action='store_true',help='Build a source/budget report without network access');args=ap.parse_args()
 run(offline=args.offline)
