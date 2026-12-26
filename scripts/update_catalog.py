#!/usr/bin/env python3
"""Research Navigator 6.0: conservative, source-linked discovery of conferences.

Only official university/organizer HTML pages are scanned. A new entry must have
conference language AND a target-year marker on its OWN landing page, not just
in the link text. Dates, price, and indexing are NEVER inferred. All discovered
entries are clearly marked as unverified candidates.
"""
from __future__ import annotations
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data' / 'conferences.json'
YEAR_RE = re.compile(r'\b202[789]\b')
CONF_RE = re.compile(r'конференц|ғылыми.{0,30}конференц|conference|symposium|симпозиум|congress|конгресс|форум|forum|чтения|оқулары', re.I)
INDEX_RE = re.compile(r'конференц|ғылым|наук|мероприят|событи|event|conference|science|news|research|хабарлан|анонс|conference', re.I)
IGNORE_RE = re.compile(r'\.(?:pdf|docx?|xlsx?|pptx?|zip|jpg|png|gif)(?:$|\?)', re.I)
TIMEOUT = 7
MAX_INDEX = 32
MAX_CANDIDATES = 70
MAX_ADDED = 20
WORKERS = 6
# Category-balanced and official sources. A root is a discovery source, NOT a validated CFP.
SOURCES = [
 ('https://ksu.edu.kz/ru/conferences/','Костанай'),
 ('https://qyzpu.edu.kz/ru/konferencya','Алматы'),
 ('https://kazast.edu.kz/en/конференции-и-семинары-отдела-нипо/','Алматы'),
 ('https://dtesi.iitu.edu.kz/new2027/','Алматы'),
 ('https://farabi.university/','Алматы'),
 ('https://enu.kz/','Астана'),
 ('https://astanait.edu.kz/','Астана'),
 ('https://iitu.edu.kz/','Алматы'),
 ('https://satbayev.university/','Алматы'),
 ('https://almau.edu.kz/','Алматы'),
 ('https://nu.edu.kz/','Астана'),
 ('https://sdu.edu.kz/','Каскелен'),
 ('https://kbtu.edu.kz/','Алматы'),
 ('https://kaznaru.edu.kz/','Алматы'),
 ('https://kaznmu.edu.kz/','Алматы'),
 ('https://auezov.edu.kz/','Шымкент'),
 ('https://ayu.edu.kz/','Туркестан'),
 ('https://zhetysu.edu.kz/','Талдыкорган'),
 ('https://toraighyrov.edu.kz/','Павлодар'),
 ('https://buketov.edu.kz/','Караганда'),
 ('https://shakarim.edu.kz/','Семей'),
 ('https://wku.edu.kz/','Уральск'),
 ('https://atyrau.edu.kz/','Атырау'),
 ('https://dulaty.edu.kz/','Тараз'),
 ('https://q-university.edu.kz/ru/about/news/events/','Алматы'),
 ('https://decai.almau.edu.kz/','Алматы'),
 ('https://ku.edu.kz/ru/news/list','Петропавловск'),
 ('https://kaznpu.kz/','Алматы'),
 ('https://ablaikhan.kz/','Алматы'),
 ('https://kimep.kz/','Алматы'),
 ('https://narxoz.edu.kz/','Алматы'),
 ('https://kazguu.kz/','Астана'),
 ('https://aiu.edu.kz/','Астана'),
 ('https://issai.nu.edu.kz/','Астана'),
 ('https://sci-conf.tou.edu.kz/','Павлодар'),
]
HOSTS = set((urlsplit(u).hostname or '').removeprefix('www.') for u, _ in SOURCES)

class Parser(HTMLParser):
 def __init__(self):
  super().__init__();self.links=[];self.in_anchor=False;self.href='';self.anchor=[];self.text=[];self.skip=0;self.title='';self.in_title=False
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag in ('script','style','noscript'):self.skip+=1
  if tag=='title':self.in_title=True
  if tag=='a':self.in_anchor=True;self.href=a.get('href','');self.anchor=[]
 def handle_endtag(self,tag):
  if tag in ('script','style','noscript'):self.skip=max(0,self.skip-1)
  if tag=='title':self.in_title=False
  if tag=='a' and self.in_anchor:
   label=' '.join(' '.join(self.anchor).split())
   if self.href and label:self.links.append((self.href,label[:230]))
   self.in_anchor=False;self.href='';self.anchor=[]
 def handle_data(self,data):
  if self.skip:return
  if self.in_title:self.title+=data
  if self.in_anchor:self.anchor.append(data)
  self.text.append(data)

def canonical(url):
 s=urlsplit(url)
 return urlunsplit((s.scheme.lower(),s.netloc.lower().removeprefix('www.'),s.path.rstrip('/') or '/',s.query,''))

def trusted(url):
 s=urlsplit(url);host=(s.hostname or '').lower().removeprefix('www.')
 return s.scheme=='https' and host in HOSTS and not IGNORE_RE.search(s.path) and len(url)<450

def fetch(url):
 req=Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; ResearchNavigator/6.0; public academic notices)','Accept':'text/html,application/xhtml+xml'})
 last=None
 for attempt in range(2):
  try:
   with urlopen(req,timeout=TIMEOUT) as res:
    ctype=res.headers.get('Content-Type','').lower()
    if 'html' not in ctype:raise ValueError('non-HTML content')
    return res.read(800000).decode(res.headers.get_content_charset() or 'utf-8','replace')
  except (HTTPError,URLError,TimeoutError,OSError,ValueError) as e:
   last=e
   if attempt==0:time.sleep(.3)
 raise last

def scan(url,city):
 try:
  html=fetch(url);p=Parser();p.feed(html)
  txt=' '.join(' '.join(p.text).split())[:70000]
  return (url,city,p.links,p.title.strip(),txt,None)
 except Exception as e:
  return (url,city,[],'','',type(e).__name__)

def main():
 d=json.loads(CATALOG.read_text(encoding='utf-8'));records=d['conferences'];known={canonical(e['url']) for e in records if e.get('url')}
 now=datetime.now(timezone.utc).isoformat(timespec='seconds')
 checked=failed=0;indexes={};candidate_links={};validated=[]
 def accept_link(origin,city,href,title):
  full=canonical(urljoin(origin,href))
  if full in known or full==canonical(origin) or not trusted(full):return
  test=(title+' '+urlsplit(full).path)
  if CONF_RE.search(test) and YEAR_RE.search(test):
   candidate_links.setdefault(full,(title,city,origin))
  elif INDEX_RE.search(test) and len(indexes)<MAX_INDEX and full not in indexes:
   indexes[full]=city
 def run(pages,consume):
  nonlocal checked,failed
  with ThreadPoolExecutor(max_workers=WORKERS) as pool:
   futures=[pool.submit(scan,u,c) for u,c in pages]
   for f in as_completed(futures):
    url,city,links,title,body,err=f.result()
    if err:
     failed+=1;print('Недоступен:',url,err);continue
    checked+=1;consume(url,city,links,title,body)
 def collect(url,city,links,title,body):
  for href,label in links:accept_link(url,city,href,label)
 run(SOURCES,collect)
 run(list(indexes.items())[:MAX_INDEX],collect)
 candidates=list(candidate_links.items())[:MAX_CANDIDATES]
 def validate(url,city,links,title,body):
  # Validate on the landing page itself: year + conference wording, reasonably detailed.
  if not (YEAR_RE.search(title+' '+body[:12000]) and CONF_RE.search(title+' '+body[:12000])):return
  if len(body)<180:return
  validated.append((url,city,title,body))
 run([(url,meta[1]) for url,meta in candidates],validate)
 added=0
 for url,city,page_title,body in sorted(validated):
  if url in known or added>=MAX_ADDED:continue
  link_label=candidate_links[url][0]
  title=re.sub(r'\s+',' ',link_label).strip()[:160]
  if len(title)<12 or not (CONF_RE.search(title) and YEAR_RE.search(title)):
   title=re.sub(r'\s+',' ',page_title).strip()[:160]
  if not (CONF_RE.search(title) and YEAR_RE.search(title)):continue
  records.append({
   'id':'auto-'+hashlib.sha256(url.encode()).hexdigest()[:12],
   'name':title,'city':city,'start_date':None,'end_date':None,'deadline':None,
   'topic':'Требует уточнения по первоисточнику',
   'description':'Предварительно обнаружено на официальном сайте. Даты, прием работ и направления необходимо проверить по ссылке.',
   'url':url,'indexing':[],'indexing_status':'unknown','indexing_note':'Индексация не проверена.',
   'discovery':'automatic','source_checked_at':now,
   'fee_status':'unknown','fee_amount':None,'fee_currency':None,
   'publication_fee_status':'unknown','publication_fee_amount':None,'publication_fee_currency':None,
   'participation_format':'unknown','categories':[]})
  known.add(url);added+=1
 records.sort(key=lambda e:(e.get('start_date') is None,e.get('start_date') or '9999',e.get('name') or ''))
 d['updated_at']=now
 d['last_run_summary']={'seed_sources':len(SOURCES),'pages_checked_successfully':checked,'pages_failed':failed,'candidate_links':len(candidates),'validated_candidate_pages':len(validated),'new_candidates_added':added,'total_entries':len(records)}
 CATALOG.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(f'Источников: {len(SOURCES)}; HTML-страниц доступно: {checked}; ошибок: {failed}')
 print(f'Ссылок-кандидатов: {len(candidates)}; проверено страниц кандидатов: {len(validated)}; добавлено: {added}; записей: {len(records)}')
 print('Статус добавленных записей: предварительные, с обязательной ручной проверкой.')

if __name__=='__main__':main()
