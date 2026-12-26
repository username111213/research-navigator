#!/usr/bin/env python3
"""Research Navigator 8.0: conservative, source-linked discovery of conferences.

Official university/organizer HTML and text-based PDF notices are scanned. A new entry must have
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
from urllib.parse import urljoin, urlsplit, urlunsplit, quote, unquote
from urllib.request import Request, urlopen
from io import BytesIO
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data' / 'conferences.json'
YEAR_RE = re.compile(r'\b202[789]\b')
CONF_RE = re.compile(r'конференц|ғылыми.{0,30}конференц|conference|symposium|симпозиум|congress|конгресс|форум|forum|чтения|оқулары', re.I)
INDEX_RE = re.compile(r'конференц|ғылым|наук|мероприят|событи|event|conference|science|news|research|хабарлан|анонс|conference', re.I)
IGNORE_RE = re.compile(r'\.(?:docx?|xlsx?|pptx?|zip|jpg|png|gif)(?:$|\?)', re.I)
PDF_RE = re.compile(r'\.pdf(?:$|\?)', re.I)
MAX_PDFS = 18
PDF_LIMIT = 5_000_000
TIMEOUT = 7
MAX_INDEX = 32
MAX_CANDIDATES = 70
MAX_ADDED = 20
MAX_EXISTING_TO_ENRICH = 35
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
  if tag in ('h1','h2','h3','h4','h5','p','li','br','tr','section','div'):self.text.append('\n')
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
 return urlunsplit((s.scheme.lower(),s.netloc.lower().removeprefix('www.'),quote(unquote(s.path.rstrip('/') or '/'),safe='/%:@-_.~'),s.query,''))

def trusted(url):
 s=urlsplit(url);host=(s.hostname or '').lower().removeprefix('www.')
 return s.scheme=='https' and host in HOSTS and not IGNORE_RE.search(s.path) and len(url)<450

def fetch(url):
 req=Request(canonical(url),headers={'User-Agent':'Mozilla/5.0 (compatible; ResearchNavigator/8.0; public academic notices)','Accept':'text/html,application/xhtml+xml'})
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
  txt='\n'.join(' '.join(line.split()) for block in p.text for line in block.split('\n') if line.strip())[:70000]
  return (url,city,p.links,p.title.strip(),txt,None)
 except Exception as e:
  return (url,city,[],'','',type(e).__name__)

def read_pdf(url):
 """Only PDF text layer; no OCR. Never treat inferred content as a verified CFP."""
 req=Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; ResearchNavigator/7.0)','Accept':'application/pdf'})
 with urlopen(req,timeout=TIMEOUT+4) as response:
  mime=response.headers.get('Content-Type','').lower()
  if 'pdf' not in mime and not PDF_RE.search(urlsplit(url).path):raise ValueError('not a PDF')
  raw=response.read(PDF_LIMIT+1)
  if len(raw)>PDF_LIMIT:raise ValueError('PDF too large')
  if not raw.startswith(b'%PDF-'):raise ValueError('PDF signature mismatch')
  reader=PdfReader(BytesIO(raw),strict=False)
  if len(reader.pages)>40:raise ValueError('too many pages')
  text='\n'.join((page.extract_text() or '') for page in reader.pages[:10])[:60000]
  return text

def explicit_languages(text):
 """Extract language only from a nearby explicit label, not from document language."""
 m=re.search(r'(?:язык(?:и)?\s+(?:проведения|конференции|работы)|рабочие\s+языки|conference\s+languages?|working\s+languages?)\s*[:–-]\s*([^\n.]{5,110})',text,re.I)
 if not m:return []
 line=m.group(1).lower();found=[]
 for pattern,name in [(r'русск|russian','Русский'),(r'казах|қазақ|kazakh','Казахский'),(r'английск|english','Английский')]:
  if re.search(pattern,line,re.I):found.append(name)
 return found

SECTION_HEAD = re.compile(r'^(?:тематическ(?:ие|ая) секц(?:ии|ия)|направлени(?:я|е) (?:работы|конференции|исследований)|секции конференции|основные (?:направления|темы)|тематика (?:конференции|секций)|conference tracks?|thematic (?:sections?|tracks?)|topics? of (?:the )?conference|conference themes?|scientific tracks?|sections? and topics?|секциялар|бағыттары)\s*[:：–-]?\s*(.*)$',re.I)
SECTION_END = re.compile(r'^(?:организационн|требовани|условия участ|сроки|даты проведения|контакт|регистрац|оплат|стоимост|публикац|научный комитет|program committee|registration|deadline|submission|publication|contact|important dates|fees?|references|литература)',re.I)
SECTION_BULLET = re.compile(r'^(?:[•●▪◦*–-]\s*|\d{1,2}[.)]\s*|[a-zа-я]\)\s*)',re.I)
def extract_sections(text):
 """Conservative extraction of explicitly enumerated CFP thematic tracks.

 Returns labels, never approval. A simple mention of 'language' outside a
 section list is not evidence of a topical CFP section.
 """
 lines=[' '.join(x.split()).strip() for x in str(text).splitlines()]
 sections=[];active=False;seen=set();budget=0
 for raw in lines:
  if not raw:
   if active:budget+=1
   if budget>=2:active=False
   continue
  head=SECTION_HEAD.match(raw)
  if head:
   active=True;budget=0
   inline=head.group(1).strip()
   if inline and SECTION_BULLET.match(inline):
    raw=inline
   else:
    continue
  elif active and SECTION_END.match(raw):
   active=False;continue
  elif not active:continue
  budget=0
  item=SECTION_BULLET.sub('',raw).strip(' .;:–—-')
  # Only bounded title-like lines, not whole paragraphs or contact details.
  if not (8<=len(item)<=155) or re.search(r'https?://|@|\b(?:тел|phone|email|e-mail)\b',item,re.I):
   if len(item)>200:active=False
   continue
  if not (SECTION_BULLET.match(raw) or (len(item)<95 and not item.endswith('.'))):continue
  if SECTION_HEAD.match(item) or SECTION_END.match(item):continue
  key=item.casefold()
  if key not in seen:sections.append(item);seen.add(key)
  if len(sections)>=16:break
 return sections

def main():
 d=json.loads(CATALOG.read_text(encoding='utf-8'));records=d['conferences'];known={canonical(e['url']) for e in records if e.get('url')}
 now=datetime.now(timezone.utc).isoformat(timespec='seconds')
 checked=failed=0;indexes={};candidate_links={};validated=[];pdf_links={};pdf_read=pdf_no_text=pdf_failed=0
 def accept_link(origin,city,href,title):
  full=canonical(urljoin(origin,href))
  if full in known or full==canonical(origin) or not trusted(full):return
  if PDF_RE.search(urlsplit(full).path):
   if CONF_RE.search(title+' '+unquote(urlsplit(full).path)) and len(pdf_links)<MAX_PDFS*4:pdf_links.setdefault(full,(title,city,origin))
   return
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
  validated.append((url,city,title,body,'html',[]))
 run([(url,meta[1]) for url,meta in candidates],validate)
 # PDF bulletin collection is deliberately limited to prevent excessive requests.
 for url,(label,city,origin) in list(pdf_links.items())[:MAX_PDFS]:
  try:
   content=read_pdf(url);pdf_read+=1
   if len(content.strip())<150:
    pdf_no_text+=1;print('PDF без текстового слоя (возможен скан):',url);continue
   if not (YEAR_RE.search(content[:16000]) and CONF_RE.search(content[:16000])):continue
   validated.append((url,city,label,content,'pdf',explicit_languages(content)))
  except Exception as exc:
   pdf_failed+=1;print('Не удалось прочитать PDF:',url,type(exc).__name__)
 added=0
 for url,city,page_title,body,source_type,languages in sorted(validated):
  if url in known or added>=MAX_ADDED:continue
  link_label=pdf_links[url][0] if source_type=='pdf' else candidate_links[url][0]
  title=re.sub(r'\s+',' ',link_label).strip()[:160]
  if len(title)<12 or not (CONF_RE.search(title) and YEAR_RE.search(title)):
   title=re.sub(r'\s+',' ',page_title).strip()[:160]
  if not (CONF_RE.search(title) and YEAR_RE.search(title)):
   # PDF link label may omit year; verify year in the PDF itself and build an explicit tentative title.
   if source_type=='pdf' and CONF_RE.search(title) and YEAR_RE.search(body[:16000]):
    yr=YEAR_RE.search(body[:16000]).group(0);title=title[:130]+' — '+yr
   else:continue
  records.append({
   'id':'auto-'+hashlib.sha256(url.encode()).hexdigest()[:12],
   'name':title,'city':city,'start_date':None,'end_date':None,'deadline':None,
   'topic':'Требует уточнения по первоисточнику',
   'description':'Предварительно обнаружено на официальном сайте или в PDF. Даты, прием работ и направления необходимо проверить по первоисточнику.',
   'url':url,'indexing':[],'indexing_status':'unknown','indexing_note':'Индексация не проверена.',
   'discovery':'automatic','review_status':'pending','source_checked_at':now,'event_languages':languages if source_type=='pdf' else [],'pdf_source_url':url if source_type=='pdf' else None,'pdf_extraction_status':'text_extracted' if source_type=='pdf' else None,
   'fee_status':'unknown','fee_amount':None,'fee_currency':None,
   'publication_fee_status':'unknown','publication_fee_amount':None,'publication_fee_currency':None,
   'participation_format':'unknown','categories':[],
   'sections':extract_sections(body),'sections_source_url':url,
   'sections_review_status':'extracted_unverified' if extract_sections(body) else 'not_extracted'})
  known.add(url);added+=1
 # Enrich already collected records instead of replacing the existing public catalog.
 # One official page is checked once per run, with a strict request budget.
 enrichment_targets=[]
 for rec in records:
  if rec.get('sections'):continue
  target=rec.get('pdf_source_url') or rec.get('url')
  if not target or not trusted(target):continue
  if target not in {x[0] for x in enrichment_targets}:
   enrichment_targets.append((target,rec.get('city','Казахстан')))
  if len(enrichment_targets)>=MAX_EXISTING_TO_ENRICH:break
 extracted_sources={}
 for target,city in enrichment_targets:
  try:
   if PDF_RE.search(urlsplit(target).path):
    content=read_pdf(target);pdf_read+=1
    if len(content.strip())<150:pdf_no_text+=1;continue
   else:
    html=fetch(target);par=Parser();par.feed(html)
    content='\n'.join(' '.join(line.split()) for block in par.text for line in block.split('\n') if line.strip())
   tracks=extract_sections(content)
   if tracks:extracted_sources[canonical(target)]=tracks
  except Exception as exc:
   print('Не удалось проверить секции:',target,type(exc).__name__)
 enriched=0
 for rec in records:
  if rec.get('sections'):continue
  url=rec.get('pdf_source_url') or rec.get('url')
  if not url:continue
  sections=extracted_sources.get(canonical(url))
  if sections:
   rec['sections']=sections;rec['sections_source_url']=url
   rec['sections_review_status']='extracted_unverified';enriched+=1
 print(f'Секции: извлечены для {enriched} существующих записей; требуется ручная проверка.')
 for rec in records:
  rec.setdefault('review_status','pending')
  rec.setdefault('event_languages',[])
  rec.setdefault('pdf_source_url',None)
  rec.setdefault('pdf_extraction_status',None)
  rec.setdefault('sections',[])
  rec.setdefault('sections_review_status','not_extracted')
 records.sort(key=lambda e:(e.get('start_date') is None,e.get('start_date') or '9999',e.get('name') or ''))
 d['updated_at']=now
 d['last_run_summary']={'seed_sources':len(SOURCES),'pages_checked_successfully':checked,'pages_failed':failed,'candidate_links':len(candidates),'validated_candidate_pages':len(validated),'new_candidates_added':added,'total_entries':len(records),'pdf_files_read':pdf_read,'pdf_files_without_text':pdf_no_text,'pdf_files_failed':pdf_failed,'sections_enriched':enriched,'sections_total':sum(bool(r.get('sections')) for r in records)}
 CATALOG.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(f'Источников: {len(SOURCES)}; HTML-страниц доступно: {checked}; ошибок: {failed}')
 print(f'Ссылок-кандидатов: {len(candidates)}; проверено страниц кандидатов: {len(validated)}; добавлено: {added}; записей: {len(records)}')
 print(f'PDF прочитано: {pdf_read}; без текста: {pdf_no_text}; ошибок PDF: {pdf_failed}')
 print('Все новые записи требуют проверки редактором; существующие записи сохранены.')

if __name__=='__main__':main()
