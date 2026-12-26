#!/usr/bin/env python3
"""Continuous, conservative evidence-based QA for Research Navigator.

Runs every scheduled GitHub Action. Uses the currently published JSON and
source-linked facts. Never invents dates, Scopus status, fee amounts or CFP topics.
Never destroys unknown events. Maintains alias mapping for favorites.
"""
from __future__ import annotations

import json, re, hashlib, time
from copy import deepcopy
from datetime import datetime, date, timezone
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode
from urllib.request import Request, urlopen
from collections import Counter
from update_catalog import extract_fees

ROOT=Path(__file__).resolve().parents[1]
CONF=ROOT/'data/conferences.json'
SEC=ROOT/'data/sections.json'
REPORT=ROOT/'data/quality_report.json'
RUN_AT=datetime.now(timezone.utc).isoformat(timespec='seconds')
USER_AGENT='Mozilla/5.0 ResearchNavigator/11.5 (+academic CFP quality monitor)'
MAX_BYTES=1_000_000
MAX_SUBPAGES=2
TIMEOUT=9

STOPWORDS=re.compile(r'\b(?:registration|gallery|photo|video|participants|agenda|committee|contacts|speakers|venue|hotel|location|sponsors|partners|аккредитац|регистрац|галере|фото|видео|контакт|участник|организатор|приветств|пленарн|телефон|ссылка|подписк)\b',re.I)
CFP_LINKS=re.compile(r'important.?dates|deadlines?|for.?authors?|call.?for.?papers|topics?|tracks?|scope|registration|fees?|participat|дат[ыа]|срок[иа]|автор|участи|тематик|направлен|взнос|стоимост',re.I)
DEADLINE_LABEL=re.compile(r'(?:full\s+paper\s+submission|abstract\s+submission|paper\s+submission|submission\s+deadline|deadline\s+(?:for\s+)?(?:paper|abstract)|при[её]м\s+(?:статей|материалов|работ|аннотаций)|подач[аи]\s+(?:статей|материалов|работ)|срок\s+(?:при[её]ма|подачи)|(?:мақалалар|баяндамалар)\s+қабылдау)',re.I)
EVENT_LABEL=re.compile(r'(?:conference\s+dates?|event\s+dates?|dates?\s+of\s+the\s+conference|даты?\s+проведения|конференция\s+состоится|өткізу\s+мерзімі)',re.I)
LANG_LABEL=re.compile(r'(?:рабочие\s+языки|языки?\s+конференции|conference\s+languages?|working\s+languages?)\s*[:：\-–]?\s*([^\n]{5,130})',re.I)
DATE_RE=re.compile(r'(?<!\d)(\d{1,2})[./\-](\d{1,2})[./\-](20\d\d)(?!\d)|(?<!\d)(20\d\d)-(\d{1,2})-(\d{1,2})(?!\d)|\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December|января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(20\d\d)\b',re.I)
MONTHS={m.lower():i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
MONTHS.update({m:i for i,m in enumerate('января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split(),1)})

class HTMLText(HTMLParser):
 def __init__(self):
  super().__init__();self.lines=[];self.buf=[];self.links=[];self.anchor=None;self.skip=0
 def flush(self):
  s=' '.join(''.join(self.buf).split());self.buf=[]
  if s:self.lines.append(s)
 def handle_starttag(self,tag,attrs):
  if tag in ('script','style','noscript'):self.skip+=1
  if self.skip:return
  if tag in ('h1','h2','h3','h4','h5','li','p','tr','div','section','br'):self.flush()
  if tag=='a':self.anchor=[dict(attrs).get('href',''),'']
 def handle_data(self,data):
  if self.skip:return
  self.buf.append(data)
  if self.anchor is not None:self.anchor[1]+=data
 def handle_endtag(self,tag):
  if tag in ('script','style','noscript'):self.skip=max(0,self.skip-1);return
  if self.skip:return
  if tag=='a' and self.anchor is not None:
   if self.anchor[0]:self.links.append((self.anchor[0],' '.join(self.anchor[1].split())))
   self.anchor=None
  if tag in ('h1','h2','h3','h4','h5','li','p','tr','div','section','br'):self.flush()

def get_json(p,fallback):return json.loads(p.read_text(encoding='utf-8')) if p.exists() else fallback
def write_json(p,obj):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def compact(s):return re.sub(r'\s+',' ',str(s or '')).strip()
def key(s):return re.sub(r'[^\w\d]+',' ',compact(s).casefold()).strip()
def get_year(rec):
 m=re.search(r'\b20\d{2}\b',str(rec.get('name','')))
 return int(m.group()) if m else int(str(rec.get('start_date') or '0000')[:4]) if rec.get('start_date') else None

def url_key(url):
 try:
  s=urlsplit(url or '');query=[(a,b) for a,b in parse_qsl(s.query) if not a.lower().startswith('utm_')];path=re.sub(r'/(?:ru|en|kz|kk)(?=/|$)','',s.path.rstrip('/'),flags=re.I)
  return urlunsplit((s.scheme.lower(),(s.hostname or '').lower().removeprefix('www.'),path,'&'.join(f'{a}={b}' for a,b in sorted(query)),''))
 except Exception:return str(url or '')

def fetch(url):
 s=urlsplit(url)
 if s.scheme!='https' or not s.hostname or s.hostname.lower() in ('localhost','127.0.0.1'):raise ValueError('invalid source URL')
 req=Request(url,headers={'User-Agent':USER_AGENT,'Accept':'text/html,application/xhtml+xml'})
 with urlopen(req,timeout=TIMEOUT) as rsp:
  ctype=rsp.headers.get('Content-Type','').lower()
  if 'html' not in ctype:raise ValueError('not HTML')
  raw=rsp.read(MAX_BYTES+1)
  if len(raw)>MAX_BYTES:raw=raw[:MAX_BYTES]
  return raw.decode(rsp.headers.get_content_charset() or 'utf-8','replace')

def parse_date(text):
 found=[]
 for m in DATE_RE.finditer(text):
  try:
   a=m.groups()
   if a[0]:d=date(int(a[2]),int(a[1]),int(a[0]))
   elif a[3]:d=date(int(a[3]),int(a[4]),int(a[5]))
   else:d=date(int(a[8]),MONTHS[a[7].lower()],int(a[6]))
   if 2025<=d.year<=2030:found.append(d.isoformat())
  except (ValueError,KeyError):continue
 return sorted(set(found))

def explicit_facts(lines):
 """Only date phrases with an explicit semantic label, never random nearby date."""
 found={'deadline':[],'start_date':[],'event_languages':[]}
 for i,line in enumerate(lines):
  ctx=line
  if len(line)<80 and i+1<len(lines) and not parse_date(line):ctx=line+' '+lines[i+1]
  dates=parse_date(ctx[:280])
  if DEADLINE_LABEL.search(line) and len(dates)==1:found['deadline'].append((dates[0],line[:240]))
  if EVENT_LABEL.search(line) and len(dates)==1:found['start_date'].append((dates[0],line[:240]))
  match=LANG_LABEL.search(line)
  if match:
   fragment=match.group(1).lower();languages=[]
   for pat,lang in [(r'русск|russian','Русский'),(r'казах|қазақ|kazakh','Казахский'),(r'английск|english','Английский')]:
    if re.search(pat,fragment):languages.append(lang)
   if languages:found['event_languages'].append((tuple(languages),line[:240]))
 return found

def discover_pages(base,html):
 parser=HTMLText();parser.feed(html);parser.flush()
 s=urlsplit(base); options=[]
 for href,label in parser.links:
  dst=urljoin(base,href);ds=urlsplit(dst)
  if ds.scheme!='https' or ds.hostname!=s.hostname or not re.search(r'\.html?$|/$|[^.]$',ds.path,re.I):continue
  if not CFP_LINKS.search(label+' '+ds.path):continue
  if dst not in options and url_key(dst)!=url_key(base):options.append(dst)
 return parser,options[:MAX_SUBPAGES]

def likely_same(a,b):
 if a.get('id')==b.get('id'):return False
 if a.get('city') and b.get('city') and key(a['city'])!=key(b['city']):return False
 ya,yb=get_year(a),get_year(b)
 if ya and yb and ya!=yb:return False
 # URL equality or very high title similarity, and same organizing host.
 au,bu=urlsplit(a.get('url') or ''),urlsplit(b.get('url') or '')
 if url_key(a.get('url')) and url_key(a.get('url'))==url_key(b.get('url')):return True
 if not au.hostname or not bu.hostname or au.hostname.lower()!=bu.hostname.lower():return False
 na,nb=key(a.get('name')),key(b.get('name'))
 return bool(na and nb and SequenceMatcher(None,na,nb).ratio()>=0.96)

def clean_sections(rec):
 def valid(v):
  title=compact(v if isinstance(v,str) else v.get('title',''))
  return 12<=len(title)<=155 and not STOPWORDS.search(title) and not re.search(r'http|@|\b(?:tel|phone|e-mail)\b',title,re.I)
 original=rec.get('sections') or []
 filtered=[x for x in original if valid(x)]
 rec['sections']=filtered
 tracks=[]
 for t in rec.get('tracks') or []:
  topics=[v for v in t.get('topics',[]) if valid(v)]
  if topics:tracks.append({**t,'topics':list(dict.fromkeys(topics))})
 rec['tracks']=tracks
 return len(original)-len(filtered)

def main():
 catalog=get_json(CONF,{'conferences':[]});sectiondata=get_json(SEC,{'sections':[]})
 records=catalog.get('conferences',[])
 if not records:raise RuntimeError('Каталог пуст; автоматическая коррекция остановлена')
 initial=len(records);issues=[];changes=[];source_success=0;source_fail=0;deduped=[];aliases=dict(catalog.get('duplicate_aliases') or {})
 seen=[]
 for rec in records:
  primary=next((p for p in seen if likely_same(p,rec)),None)
  if primary:
   aliases[rec['id']]=primary['id'];deduped.append({'id':rec['id'],'merged_into':primary['id']})
   urls=primary.setdefault('alternate_urls',[])
   for u in [rec.get('url'),*(rec.get('alternate_urls') or [])]:
    if u and u!=primary.get('url') and u not in urls:urls.append(u)
   for fld in ('sections','event_languages'):
    old=primary.setdefault(fld,[])
    for val in rec.get(fld) or []:
     if val not in old:old.append(val)
   if not primary.get('tracks') and rec.get('tracks'):primary['tracks']=deepcopy(rec['tracks'])
   continue
  seen.append(rec)
 records=seen
 for rec in records:
  rid=rec.get('id','unknown')
  removed=clean_sections(rec)
  if removed:changes.append({'conference_id':rid,'field':'sections','change':'removed_bad_titles','count':removed})
  sources=[rec.get('url')]
  # Prefer organizer page rather than unverified external source.
  for extra in (rec.get('alternate_urls') or [])[:1]:
   if extra and urlsplit(extra).hostname==urlsplit(rec.get('url') or '').hostname:sources.append(extra)
  pages=[]
  for url in sources:
   if not url:continue
   try:
    html=fetch(url);source_success+=1;parser,extras=discover_pages(url,html)
    pages.append((url,parser.lines))
    for link in extras:
     try:
      h=fetch(link);source_success+=1;p=HTMLText();p.feed(h);p.flush();pages.append((link,p.lines))
     except Exception as ex:source_fail+=1;issues.append({'conference_id':rid,'type':'subpage_unavailable','url':link,'reason':type(ex).__name__})
    break
   except Exception as ex:source_fail+=1;issues.append({'conference_id':rid,'type':'source_unavailable','url':url,'reason':type(ex).__name__})
  if not pages:
   rec['automatic_quality_status']='source_unreachable';continue
  rec['last_source_http_check_at']=RUN_AT
  rec['automatic_quality_status']='source_accessible_not_editor_verified'
  offers={'deadline':[],'start_date':[],'event_languages':[]}
  fee_offers={'participation':[],'publication':[]}
  for url,lines in pages:
   f=explicit_facts(lines)
   price_data=extract_fees('\n'.join(lines))
   for kind,meta in price_data.items():fee_offers[kind].append((meta,url))
   for field in offers:
    for v,excerpt in f[field]:offers[field].append((v,url,excerpt))
  for field,items in offers.items():
   unique={json.dumps(x[0],ensure_ascii=False,sort_keys=True) for x in items}
   if len(unique)>1:
    issues.append({'conference_id':rid,'type':'conflicting_source_values','field':field,'values':[x[0] for x in items]})
    continue
   if len(unique)!=1:continue
   value,url,excerpt=items[0]
   if field in ('deadline','start_date') and get_year(rec) and int(value[:4]) not in (get_year(rec),get_year(rec)-1):
    issues.append({'conference_id':rid,'type':'year_mismatch','field':field,'candidate':value,'url':url});continue
   current=rec.get(field)
   # Evidence explicitly labelled in organizer text; preserve manual verified fields if different.
   protected=(rec.get('verified_field_sources') or {}).get(field,{}).get('verification')=='editor_verified'
   if protected and current!=value:
    issues.append({'conference_id':rid,'type':'editor_value_conflict','field':field,'candidate':value,'url':url});continue
   normalized_value=list(value) if field=='event_languages' else value
   if current!=normalized_value:
    rec[field]=normalized_value
    changes.append({'conference_id':rid,'field':field,'old':current,'new':rec[field],'source_url':url})
   rec.setdefault('auto_field_evidence',{})[field]={'source_url':url,'excerpt':excerpt,'checked_at':RUN_AT,'status':'extracted_from_explicit_label'}
  # Only use an unambiguous explicitly labelled tariff; never collapse a pricing table
  # (student/author/early/late) into one made-up 'standard' price.
  for kind,items in fee_offers.items():
   distinct={(str(item['amount']),item.get('currency'),item.get('status')) for item,_ in items}
   if len(distinct)>1:
    issues.append({'conference_id':rid,'type':'multiple_fee_options','kind':kind,'observations':len(distinct)})
    continue
   if len(distinct)!=1:continue
   meta,url=items[0];prefix='' if kind=='participation' else 'publication_'
   status_field=prefix+'fee_status';amount_field=prefix+'fee_amount';currency_field=prefix+'fee_currency'
   if kind=='participation' and rec.get('fee_options'):
    continue  # structured rates are more informative than a single detected amount
   protected=(rec.get('verified_field_sources') or {}).get(status_field,{}).get('verification')=='editor_verified'
   if protected:continue
   old=(rec.get(status_field),rec.get(amount_field),rec.get(currency_field))
   new=(meta['status'],meta['amount'],meta.get('currency'))
   if old!=new:
    rec[status_field],rec[amount_field],rec[currency_field]=new
    changes.append({'conference_id':rid,'field':status_field,'old':old,'new':new,'source_url':url})
   rec['fee_source_url']=url
   rec.setdefault('auto_field_evidence',{})[status_field]={'source_url':url,'excerpt':meta['evidence'],'checked_at':RUN_AT,'status':'extracted_from_explicit_fee_label'}
  # Year consistency signal, never invent next year's edition.
  year=get_year(rec)
  if year and rec.get('start_date') and int(str(rec['start_date'])[:4])!=year:
   issues.append({'conference_id':rid,'type':'event_year_conflict','field':'start_date','value':rec['start_date']})
  completeness=sum(bool(rec.get(f)) for f in ('url','start_date','deadline','topic','event_languages','fee_source_url'))/6
  rec['automatic_completeness']=round(completeness,3)
 # Keep section index linked to canonical conference IDs without destroying unknown details.
 ids={r['id'] for r in records}
 section_out=[];section_seen=set()
 for row in sectiondata.get('sections',[]):
  s=deepcopy(row);s['conference_id']=aliases.get(s.get('conference_id'),s.get('conference_id'))
  if s['conference_id'] not in ids:issues.append({'type':'orphan_section','id':s.get('id')});continue
  title=compact(s.get('title') or s.get('topic_title'))
  if len(title)<12 or STOPWORDS.search(title):continue
  sk=(s['conference_id'],key(title))
  if sk in section_seen:continue
  section_seen.add(sk)
  s['id']='section-'+hashlib.sha256((s['conference_id']+'\0'+key(title)).encode()).hexdigest()[:16]
  section_out.append(s)
 catalog['conferences']=records
 catalog['duplicate_aliases']=aliases
 if isinstance(catalog.get('last_run_summary'),dict):catalog['last_run_summary']['total_entries']=len(records)
 sectiondata['sections']=section_out
 report={'checked_at_utc':RUN_AT,'before':initial,'after':len(records),'duplicates_merged':deduped,'source_pages_ok':source_success,'source_pages_failed':source_fail,'automatic_corrections':changes,'issues':issues,'note':'Source-linked extraction is automated; indexing and acceptance are never certified automatically.'}
 write_json(CONF,catalog);write_json(SEC,sectiondata);write_json(REPORT,report)
 print(f"AUTO QUALITY: было {initial}; осталось {len(records)}; дубли {len(deduped)}; исправлено полей/секций {len(changes)}")
 print(f"AUTO QUALITY: страницы доступны {source_success}, ошибки {source_fail}, проблемы {len(issues)}")
 print('Отчет data/quality_report.json')

if __name__=='__main__':main()
