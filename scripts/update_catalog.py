#!/usr/bin/env python3
"""Research Navigator 9.0: conservative, source-linked discovery of conferences.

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
SECTIONS = ROOT / 'data' / 'sections.json'
YEAR_RE = re.compile(r'\b202[789]\b')
CONF_RE = re.compile(r'конференц|ғылыми.{0,30}конференц|conference|symposium|симпозиум|congress|конгресс|форум|forum|чтения|оқулары', re.I)
INDEX_RE = re.compile(r'конференц|ғылым|наук|мероприят|событи|event|conference|science|news|research|хабарлан|анонс|conference', re.I)
IGNORE_RE = re.compile(r'\.(?:docx?|xlsx?|pptx?|zip|jpg|png|gif)(?:$|\?)', re.I)
PDF_RE = re.compile(r'\.pdf(?:$|\?)', re.I)
MAX_PDFS = 24
PDF_LIMIT = 5_000_000
TIMEOUT = 7
MAX_INDEX = 58
MAX_CANDIDATES = 100
MAX_ADDED = 25
MAX_EXISTING_TO_ENRICH = 45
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
 ('https://air-conf.org/','Астана'),
]

# v12: geographical discovery sources are official organizations, not verified CFPs.
# They do not automatically create conference records.
COUNTRY_SOURCE_FILE = ROOT / 'scripts' / 'country_sources.json'
FOREIGN_SOURCES = json.loads(COUNTRY_SOURCE_FILE.read_text(encoding='utf-8')).get('sources', []) if COUNTRY_SOURCE_FILE.exists() else []
SOURCES += [(entry['url'], entry['city']) for entry in FOREIGN_SOURCES]
HOSTS = set((urlsplit(u).hostname or '').removeprefix('www.') for u, _ in SOURCES)
SOURCE_COUNTRY = {}
SOURCE_CITY = {}
for entry in FOREIGN_SOURCES:
 h = (urlsplit(entry['url']).hostname or '').removeprefix('www.')
 SOURCE_COUNTRY[h] = entry['country']
 SOURCE_CITY[h] = entry['city']

CITY_COUNTRY = {
 'алматы':'Казахстан','астана':'Казахстан','шымкент':'Казахстан','туркестан':'Казахстан','костанай':'Казахстан',
 'павлодар':'Казахстан','караганда':'Казахстан','семей':'Казахстан','атырау':'Казахстан','тараз':'Казахстан',
 'каскелен':'Казахстан','талдыкорган':'Казахстан','уральск':'Казахстан','петропавловск':'Казахстан',
 'ташкент':'Узбекистан','самарканд':'Узбекистан','бухара':'Узбекистан',
 'бишкек':'Кыргызстан','ош':'Кыргызстан','баку':'Азербайджан','гянджа':'Азербайджан',
 'ереван':'Армения','гюмри':'Армения','душанбе':'Таджикистан','худжанд':'Таджикистан',
 'ашхабад':'Туркменистан','мары':'Туркменистан',
 'tashkent':'Узбекистан','samarkand':'Узбекистан','bishkek':'Кыргызстан','baku':'Азербайджан',
 'yerevan':'Армения','dushanbe':'Таджикистан','ashgabat':'Туркменистан'
}
COUNTRY_ALIASES = {'kazakhstan':'Казахстан','uzbekistan':'Узбекистан','kyrgyzstan':'Кыргызстан',
 'azerbaijan':'Азербайджан','armenia':'Армения','tajikistan':'Таджикистан','turkmenistan':'Туркменистан',
 'russia':'Россия','россия':'Россия'}
def country_of(record):
 country=str(record.get('country') or '').strip()
 if country in ('Казахстан','Узбекистан','Кыргызстан','Азербайджан','Армения','Таджикистан','Туркменистан','Россия'):return country
 if country.casefold() in COUNTRY_ALIASES:return COUNTRY_ALIASES[country.casefold()]
 city=str(record.get('city') or '').casefold().strip()
 return CITY_COUNTRY.get(city, 'Не указана')

def country_for_url(url):
 host=(urlsplit(url).hostname or '').removeprefix('www.')
 return SOURCE_COUNTRY.get(host, 'Казахстан')

def russia_event(text):
 # Reject explicitly Russian venue; a Russia-related scientific topic is not a venue.
 return bool(re.search(r'(?:venue|location|место проведения|проводится|will be held|город)\s*[:–-]?\s*(?:[^\n.]{0,45}\b(?:москва|moscow|санкт-петербург|saint petersburg|российская федерация|russian federation)\b)',text[:12000],re.I))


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

# Strict CFP section validation: avoid page furniture, invitations and event logistics.
NON_SECTION = re.compile(
 r'(?:^|\b)(?:видео|фото|фотограф|участник|приглаша|докторант|магистрант|студент|'
 r'программ[аы] конференц|встреч[иа]|выступлен|обсужден|регистрац|докладчик|'
 r'организатор|партнер|спонсор|пленарн|контакт|приветствен|журнал|опубликов|'
 r'прием заяв|заявк|сертификат|награжден|конференция состо|место провед|'
 r'рекоменд|приглашенн|ответственн|зарубежн|отечественн|'
 r'ссылк|присоедин|трансляц|вебинар|участи|срок подачи|'
 r'video|photo|participant|welcome|speaker|registration|deadline|submission|'
 r'contact|program committee|award|schedule|session chair|organizer|gallery)\w*',re.I)
SCIENTIFIC = re.compile(
 r'лингвист|филолог|языкозн|языков|language|linguist|philolog|nlp|'
 r'образован|педагог|методик|обучен|education|teaching|learning|'
 r'математ|статист|финанс|эконом|управлен|менеджмент|маркетинг|'
 r'программирован|информацион|кибер|компьютер|вычислител|'
 r'искусственн|интеллект|машинн|нейрон|исследован|технолог|'
 r'инженер|энергетик|сейсм|геофиз|геолог|эколог|биолог|'
 r'медицин|здоров|туризм|право|правов|истор|культур|'
 r'психолог|robot|engineering|science|technology|digital|comput|'
 r'analysis|data|business|research|security|physics|chemistry|'
 r'materials|analytics|public policy|governance|health|innovation',re.I)

def valid_section_title(raw):
 title=' '.join(str(raw or '').split()).strip(' .;,:–—-')
 if not (12 <= len(title) <= 125):return False
 if re.search(r'https?://|www\.|@|\b\d{1,2}[./]\d{1,2}[./]20\d\d\b',title,re.I):return False
 if NON_SECTION.search(title):return False
 if not SCIENTIFIC.search(title):return False
 if title.count('.')>=2 or len(title.split())>16:return False
 return True

# Replace broad extraction with finite topical lists. Text beyond the list is not a track.
def extract_sections(text):
 lines=[' '.join(x.split()).strip() for x in str(text).splitlines()]
 collected=[]; seen=set(); active=False; misses=0; items=0
 for raw in lines:
  if SECTION_HEAD.match(raw):
   active=True;misses=0;items=0
   tail=SECTION_HEAD.match(raw).group(1).strip()
   if not tail:continue
   raw=tail
  elif active and SECTION_END.match(raw):
   active=False;continue
  elif not active:continue
  if not raw:
   misses+=1
   if misses>=2:active=False
   continue
  listed=bool(SECTION_BULLET.match(raw))
  title=SECTION_BULLET.sub('',raw).strip(' .;,:–—-')
  if valid_section_title(title) and (listed or (items<10 and len(title)<=90)):
   key=title.casefold()
   if key not in seen:collected.append(title);seen.add(key)
   misses=0;items+=1
  else:
   misses+=1
   if misses>=2:active=False
  if len(collected)>=20:break
 return collected


# v11.3: Topic / Track hierarchy. Only explicit CFP blocks qualify.
# Avoid guessing tracks from general page text or conference descriptions.
TOPICS_HEADER = re.compile(r'^(?:topics?(?:\s+of\s+interest)?|conference\s+topics?|topics\s+covered|topics\s+covered\s+by\s+the\s+conference|tracks?(?:\s+and\s+topics)?|areas\s+of\s+interest|scope\s+and\s+topics|research\s+areas|scientific\s+tracks|thematic\s+sections|темы\s+конференции|тематика\s+конференции|тематические\s+направления|направления\s+(?:работы|конференции)|секц(?:ии|ия)\s+конференции|ғылыми\s+бағыттар|тақырыптар)\s*[:：–—-]?$', re.I)
TOPICS_STOP = re.compile(r'^(?:registration|important dates|conference fee|fees|submission|publication|registration fees|accommodation|venue|organizing committee|contact|sponsors|about us|speakers|program|schedule|registration policy|the venue|welcome|payment|дат[аы]|организационн|регистрац|требования|контакт|стоимость|оплата|сроки|пленарн|публикац)',re.I)
TOPICS_NOISE = re.compile(r'(?:фото|видео|участник|приглаша|студент|докторант|встреч|организацион|контакт|регистрац|стоимост|публикац|спонсор|дедлайн|срок подач|программа конференц|video|photo|participant|registration|fees?|venue|accommodation|abstract submission|submission deadline|speaker|committee|conference program|conference schedule|proceedings)',re.I)

def tidy_topic(text):
 return ' '.join(str(text or '').split()).strip('•·▪-–— .:;')

def plausible_topic(text):
 text=tidy_topic(text)
 return 5<=len(text)<=125 and len(text.split())<=17 and not TOPICS_NOISE.search(text) and not re.search(r'https?://|@|\b20\d\d[-/.]\d\d\b',text,re.I)

def normalize_tracks(tracks):
 result=[]; seen=set(); total=0
 for group in tracks or []:
  label=tidy_topic(group.get('title',''))
  if not (plausible_topic(label) or label=='General Topics') or TOPICS_HEADER.match(label) or TOPICS_STOP.match(label):continue
  topics=[]
  for raw in group.get('topics',[]):
   name=tidy_topic(raw if isinstance(raw,str) else raw.get('title',''))
   key=name.casefold()
   if plausible_topic(name) and key not in seen:
    topics.append(name);seen.add(key);total+=1
   if total>=90:break
  if topics:result.append({'title':label,'topics':topics})
  if len(result)>=18 or total>=90:break
 return result

class CFPTopicParser(HTMLParser):
 """Captures heading/list semantics, rather than flattening the page and guessing."""
 def __init__(self):
  super().__init__();self.stack=[];self.events=[];self.skip=0
 def handle_starttag(self,tag,attrs):
  if tag in ('script','style','noscript','nav','footer'):self.skip+=1
  if re.fullmatch(r'h[1-6]',tag) or tag in ('li','strong'):
   self.stack.append({'tag':tag,'text':[],'skip':self.skip,'inside_li':any(x['tag']=='li' for x in self.stack)})
 def handle_data(self,data):
  for item in self.stack:item['text'].append(data)
 def handle_endtag(self,tag):
  if self.stack and self.stack[-1]['tag']==tag:
   item=self.stack.pop();t=tidy_topic(' '.join(item['text']))
   if t and not item['skip'] and not (tag=='strong' and item['inside_li']):self.events.append((tag,t))
  if tag in ('script','style','noscript','nav','footer'):self.skip=max(0,self.skip-1)

def extract_tracks_html(html):
 p=CFPTopicParser()
 try:p.feed(html)
 except Exception:return []
 active=False;track=None;groups=[];loose=[];list_seen=False
 for tag,value in p.events:
  if re.fullmatch(r'h[1-6]',tag):
   if TOPICS_HEADER.match(value):active=True;track=None;list_seen=False;continue
   if not active:continue
   if TOPICS_STOP.match(value):break
   # A large new heading after substantive topics is likely the next site section.
   if tag=='h1' and list_seen:break
   if plausible_topic(value):
    track={'title':value,'topics':[]};groups.append(track)
   continue
  if not active:continue
  if tag=='li' and plausible_topic(value):
   list_seen=True
   if track is None:
    if not groups or groups[-1]['title']!='General Topics':groups.append({'title':'General Topics','topics':[]})
    track=groups[-1]
   track['topics'].append(value)
  elif tag=='strong' and plausible_topic(value) and not TOPICS_HEADER.match(value):
   track={'title':value,'topics':[]};groups.append(track)
 # Do not claim that arbitrary list items outside explicit Topics block are CFP topics.
 return normalize_tracks(groups)

def extract_tracks_pdf(text):
 lines=[' '.join(x.split()).strip() for x in str(text or '').splitlines()]
 active=False;groups=[];track=None;gap=0;bullet=re.compile(r'^(?:[•●▪◦*–-]\s*|\d{1,2}[.)]\s*)')
 for line in lines:
  if not line:
   if active:gap+=1
   if gap>4:active=False
   continue
  if TOPICS_HEADER.match(line):active=True;track=None;gap=0;continue
  if not active:continue
  if TOPICS_STOP.match(line):active=False;continue
  gap=0
  is_bullet=bool(bullet.match(line));name=tidy_topic(bullet.sub('',line))
  if not plausible_topic(name):continue
  if not is_bullet:
   if (not name.endswith('.') and len(name)<85):
    track={'title':name,'topics':[]};groups.append(track)
  else:
   if track is None:
    track={'title':'General Topics','topics':[]};groups.append(track)
   track['topics'].append(name)
  if len(groups)>=20:break
 return normalize_tracks(groups)

# First-class thematic sections and conservative fee extraction.
# Preserve manual verification when regenerating section snapshots.
def section_identifier(conf_id,title):
 key=(str(conf_id)+'\x00'+' '.join(str(title).casefold().split())).encode('utf-8')
 return 'section-'+hashlib.sha256(key).hexdigest()[:16]

FEE_AMT_RE=re.compile(r'(?<![\w.])([0-9][0-9\s.,]{0,12})\s*(₸|тг\.?|тенге|kzt|usd|\$|eur|€|руб\.?|rub)(?!\w)',re.I)
FEE_LABELS={
 'participation':re.compile(r'организационн.{0,15}взнос|регистрационн.{0,15}взнос|стоимост.{0,15}участ|участие.{0,12}стоит|registration fee|participation fee|conference fee',re.I),
 'publication':re.compile(r'стоимост.{0,15}публикац|взнос.{0,15}публикац|publication fee|publication charge|article processing charge|\bapc\b',re.I)
}
FREE_RE=re.compile(r'бесплатн|без взноса|free of charge|no registration fee|no publication fee',re.I)
CURRENCIES={'₸':'KZT','тг':'KZT','тг.':'KZT','тенге':'KZT','kzt':'KZT','$':'USD','usd':'USD','€':'EUR','eur':'EUR','руб':'RUB','руб.':'RUB','rub':'RUB'}
def extract_fees(text):
 # Requires explicit cost labels and amount/free in the same bounded line; no inference.
 lines=[' '.join(x.split()) for x in str(text).splitlines() if x.strip()]
 found={}
 for line in lines:
  if len(line)>250:continue
  kinds=[kind for kind,rgx in FEE_LABELS.items() if rgx.search(line)]
  if len(kinds)!=1:continue  # Both in same sentence = ambiguous assignment.
  kind=kinds[0]
  if kind in found:continue
  amount=FEE_AMT_RE.search(line)
  if amount:
   raw=amount.group(1).strip().replace(' ','').replace('\xa0','')
   if re.fullmatch(r'\d{1,3}(?:[,.]\d{3})+',raw):raw=re.sub(r'[,.]','',raw)
   else:raw=raw.replace(',','.')
   if raw.count('.')>1:continue
   try:value=float(raw)
   except ValueError:continue
   if value<0 or value>10_000_000:continue
   found[kind]={'status':'free' if value==0 else 'paid','amount':int(value) if value.is_integer() else value,'currency':CURRENCIES.get(amount.group(2).lower()),'evidence':line[:220]}
  elif FREE_RE.search(line):found[kind]={'status':'free','amount':0,'currency':None,'evidence':line[:220]}
 return found

def save_sections(records,now):
 old={}
 if SECTIONS.exists():
  try:old={x['id']:x for x in json.loads(SECTIONS.read_text(encoding='utf-8')).get('sections',[]) if x.get('id')}
  except (ValueError,KeyError,TypeError):pass
 rows=[]
 for rec in records:
  for group in normalize_tracks(rec.get('tracks') or []):
   for topic in group['topics']:
    sid=section_identifier(rec['id'],topic)
    prior=old.get(sid,{})
    rows.append({'id':sid,'conference_id':rec['id'],'title':topic,'topic_title':topic,'track_title':group['title'],
     'kind':'topic','source_url':rec.get('tracks_source_url') or rec.get('url'),
     'review_status':'verified' if prior.get('review_status')=='verified' else 'extracted_unverified',
     'extraction_method':rec.get('tracks_extraction_status') or 'html_or_pdf_topics','deadline':rec.get('deadline'),
     'first_seen_at':prior.get('first_seen_at') or now,'checked_at':now,
     'source_excerpt':prior.get('source_excerpt',''),'notes':prior.get('notes','')})
  for item in rec.get('sections') or []:
   title=(item if isinstance(item,str) else item.get('title','')).strip()
   if not valid_section_title(title):continue
   sid=section_identifier(rec['id'],title)
   prior=old.get(sid,{})
   status='verified' if prior.get('review_status')=='verified' else 'extracted_unverified'
   rows.append({'id':sid,'conference_id':rec['id'],'title':title,'source_url':rec.get('sections_source_url') or rec.get('url'),
    'review_status':status,'extraction_method':rec.get('sections_review_status') or 'extracted_unverified',
    'deadline':rec.get('deadline'),'first_seen_at':prior.get('first_seen_at') or now,
    'checked_at':now,'source_excerpt':prior.get('source_excerpt',''),
    'notes':prior.get('notes','')})
 dedup={}
 for x in rows:
  if x['id'] not in dedup or x.get('kind')=='topic':dedup[x['id']]=x
 SECTIONS.parent.mkdir(parents=True,exist_ok=True)
 SECTIONS.write_text(json.dumps({'schema_version':1,'updated_at':now,'sections':list(dedup.values())},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 return len(dedup)

def main():
 d=json.loads(CATALOG.read_text(encoding='utf-8'));records=d['conferences'];known={canonical(e['url']) for e in records if e.get('url')}
 now=datetime.now(timezone.utc).isoformat(timespec='seconds')
 for rec in records:
  resolved=country_of(rec)
  if resolved!='Не указана':rec['country']=resolved
 checked=failed=0;indexes={};candidate_links={};validated=[];pdf_links={};pdf_read=pdf_no_text=pdf_failed=0
 from collections import Counter
 index_by_country=Counter(); candidate_by_country=Counter(); pdf_by_country=Counter()
 def accept_link(origin,city,href,title):
  full=canonical(urljoin(origin,href))
  if full in known or full==canonical(origin) or not trusted(full):return
  if PDF_RE.search(urlsplit(full).path):
   if CONF_RE.search(title+' '+unquote(urlsplit(full).path)) and len(pdf_links)<MAX_PDFS*4 and pdf_by_country[country_for_url(origin)]<7:
    if full not in pdf_links:pdf_links[full]=(title,city,origin);pdf_by_country[country_for_url(origin)]+=1
   return
  test=(title+' '+urlsplit(full).path)
  if CONF_RE.search(test) and YEAR_RE.search(test):
   if candidate_by_country[country_for_url(origin)]<22 and len(candidate_links)<MAX_CANDIDATES:
    if full not in candidate_links:candidate_links[full]=(title,city,origin);candidate_by_country[country_for_url(origin)]+=1
  elif INDEX_RE.search(test) and len(indexes)<MAX_INDEX and full not in indexes and index_by_country[country_for_url(origin)]<12:
   indexes[full]=city;index_by_country[country_for_url(origin)]+=1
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
  if len(body)<180 or russia_event(body):return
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
  if url in known or added>=MAX_ADDED or russia_event(body):continue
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
   'name':title,'city':city,'country':country_for_url(url),'location_status':'inferred_from_organizer_needs_verification','start_date':None,'end_date':None,'deadline':None,
   'topic':'Требует уточнения по первоисточнику',
   'description':'Предварительно обнаружено на официальном сайте или в PDF. Даты, прием работ и направления необходимо проверить по первоисточнику.',
   'url':url,'indexing':[],'indexing_status':'unknown','indexing_note':'Индексация не проверена.',
   'discovery':'automatic','review_status':'pending','source_checked_at':now,'event_languages':languages if source_type=='pdf' else [],'pdf_source_url':url if source_type=='pdf' else None,'pdf_extraction_status':'text_extracted' if source_type=='pdf' else None,
   'fee_status':'unknown','fee_amount':None,'fee_currency':None,
   'publication_fee_status':'unknown','publication_fee_amount':None,'publication_fee_currency':None,
   'participation_format':'unknown','categories':[],
   'sections':extract_sections(body),'sections_source_url':url,
   'sections_review_status':'extracted_unverified' if extract_sections(body) else 'not_extracted'})
  new_rec=records[-1]
  f=extract_fees(body)
  for kind,meta in f.items():
   prefix='publication_' if kind=='publication' else ''
   new_rec[prefix+'fee_status']=meta['status'];new_rec[prefix+'fee_amount']=meta['amount'];new_rec[prefix+'fee_currency']=meta['currency']
   new_rec['fee_source_url']=url;new_rec['fee_verification_status']='extracted_unverified'
   new_rec.setdefault('fee_evidence',{})[kind]=meta['evidence']
  known.add(url);added+=1
 # Enrich already collected records instead of replacing the existing public catalog.
 # One official page is checked once per run, with a strict request budget.
 enrichment_targets=[]
 for rec in sorted(records,key=lambda r:(0 if 'air-conf.org' in str(r.get('url','')) else 1, str(r.get('name','')))):
  target=rec.get('pdf_source_url') or rec.get('url')
  if not target or not trusted(target):continue
  if target not in {x[0] for x in enrichment_targets}:
   enrichment_targets.append((target,rec.get('city','Казахстан')))
  if len(enrichment_targets)>=MAX_EXISTING_TO_ENRICH:break
 extracted_sources={}
 extracted_tracks={}
 fee_evidence={}
 for target,city in enrichment_targets:
  try:
   if PDF_RE.search(urlsplit(target).path):
    content=read_pdf(target);pdf_read+=1
    if len(content.strip())<150:pdf_no_text+=1;continue
    hierarchy=extract_tracks_pdf(content)
   else:
    html=fetch(target);par=Parser();par.feed(html)
    content='\n'.join(' '.join(line.split()) for block in par.text for line in block.split('\n') if line.strip())
    hierarchy=extract_tracks_html(html)
    # CFP topic lists may be on a dedicated /topics page rather than event homepage.
    # Follow at most two topic links on the exact same official host.
    if not hierarchy:
     topic_candidates=[]
     for href,label in par.links:
      linked=urljoin(target,href)
      if urlsplit(linked).hostname==urlsplit(target).hostname and trusted(linked) and \
        re.search(r'\b(?:topics?|tracks?|scope|areas of interest|call for papers|тематика|направления)\b', label+' '+urlsplit(linked).path,re.I):
       if linked not in topic_candidates:topic_candidates.append(linked)
     for linked in topic_candidates[:2]:
      try:
       child=fetch(linked);hierarchy=extract_tracks_html(child)
       if hierarchy:break
      except Exception:pass
   tracks=extract_sections(content)
   if tracks:extracted_sources[canonical(target)]=tracks
   if hierarchy:
    extracted_tracks[canonical(target)]=hierarchy
    print('Извлечены Topics/Tracks:',target, 'направлений:',len(hierarchy),'тем:',sum(len(t['topics']) for t in hierarchy))
   elif 'air-conf.org' in target:
    print('AIR 2027: блок Topics/Tracks не распознан в доступной странице:',target)
   fees=extract_fees(content)
   if fees:fee_evidence[canonical(target)]=fees
  except Exception as exc:
   print('Не удалось проверить секции:',target,type(exc).__name__)
 enriched=0
 for rec in records:
  url=rec.get('pdf_source_url') or rec.get('url')
  if not url:continue
  sections=extracted_sources.get(canonical(url))
  hierarchy=extracted_tracks.get(canonical(url))
  if hierarchy:
   previous=normalize_tracks(rec.get('tracks') or [])
   if hierarchy!=previous:
    rec['tracks']=hierarchy;rec['tracks_source_url']=url;rec['tracks_extraction_status']='extracted_unverified';rec['tracks_partial']=False;enriched+=1
  if sections and not rec.get('sections'):
   rec['sections']=sections;rec['sections_source_url']=url
   rec['sections_review_status']='extracted_unverified';enriched+=1
  fees=fee_evidence.get(canonical(url),{})
  if fees:
   for kind,meta in fees.items():
    prefix='publication_' if kind=='publication' else ''
    if rec.get(prefix+'fee_status','unknown') not in ('paid','free'):
     rec[prefix+'fee_status']=meta['status'];rec[prefix+'fee_amount']=meta['amount'];rec[prefix+'fee_currency']=meta['currency']
     rec['fee_source_url']=url;rec['fee_verification_status']='extracted_unverified'
     rec.setdefault('fee_evidence',{})[kind]=meta['evidence']
 # Reference excerpts are explicitly limited evidence from official pages shown by a user.
 # Never override automatically extracted topics or claim that excerpts are complete CFPs.
 reference_file=ROOT/'scripts'/'topic_references.json'
 if reference_file.exists():
  try:
   reference_entries=json.loads(reference_file.read_text(encoding='utf-8')).get('entries',[])
   for rec in records:
    if normalize_tracks(rec.get('tracks') or []):continue
    host=(urlsplit(rec.get('url') or '').hostname or '').lower().removeprefix('www.')
    for entry in reference_entries:
     # Match known events by stable conference ID; domain is only a fallback
     # because one conference can have several official CFP hostnames.
     entry_id=str(entry.get('conference_id') or '').strip()
     if entry_id:
      if str(rec.get('id') or '')!=entry_id:continue
     elif host!=entry.get('url_host') or entry.get('event_name_contains','').lower() not in str(rec.get('name','')).lower():
      continue
     candidate=normalize_tracks(entry.get('tracks') or [])
     if not candidate:continue
     rec['tracks']=candidate
     rec['tracks_source_url']=entry.get('source_url') or rec.get('url')
     rec['tracks_extraction_status']='reference_excerpt_unverified'
     rec['tracks_partial']=True
     rec['tracks_source_note']=entry.get('evidence','')
     print('Предварительные Topics из фрагмента официальной страницы:',rec.get('name'),'тем:',sum(len(t['topics']) for t in candidate))
     break
  except (ValueError,TypeError,KeyError) as exc:
   print('Ошибка справочника предварительных Topics:',type(exc).__name__)
 print(f'Секции: извлечены для {enriched} существующих записей; требуется ручная проверка.')
 for rec in records:
  rec.setdefault('review_status','pending')
  # Machine-estimated evidence completeness is not human approval.
  signals={
   'official_source':bool(rec.get('url') and trusted(rec['url'])),
   'event_date':bool(rec.get('start_date')),
   'submission_deadline':bool(rec.get('deadline')),
   'thematic_sections':bool(rec.get('sections')),
   'event_languages':bool(rec.get('event_languages')),
   'fee_documented':bool(rec.get('fee_source_url')),
  }
  rec['automatic_evidence']={'signals':signals,'completeness':round(sum(signals.values())/len(signals),3),'requires_manual_review':rec.get('review_status')!='verified'}
  rec.setdefault('event_languages',[])
  rec.setdefault('pdf_source_url',None)
  rec.setdefault('pdf_extraction_status',None)
  rec.setdefault('sections',[])
  rec.setdefault('tracks',[])
  rec.setdefault('sections_review_status','not_extracted')
 # Remove earlier false-positive section names from BOTH catalog and section index.
 cleaned=0
 for rec in records:
  oldsections=rec.get('sections') or []
  good=[x for x in oldsections if valid_section_title(x if isinstance(x,str) else x.get('title',''))]
  cleaned += len(oldsections)-len(good)
  rec['sections']=good
  if not good and rec.get('sections_review_status')!='verified':
   rec['sections_review_status']='not_extracted'
 print(f'Удалено ложных названий секций: {cleaned}.')
 section_count=save_sections(records,now)
 print(f'Отдельных тематических секций / Topics: {section_count}; файл data/sections.json обновлен.')
 print(f'Иерархии Tracks/Topics: {sum(bool(r.get("tracks")) for r in records)} конференций.')
 records.sort(key=lambda e:(e.get('start_date') is None,e.get('start_date') or '9999',e.get('name') or ''))
 d['updated_at']=now
 d['last_run_summary']={'seed_sources':len(SOURCES),'pages_checked_successfully':checked,'pages_failed':failed,'candidate_links':len(candidates),'validated_candidate_pages':len(validated),'new_candidates_added':added,'total_entries':len(records),'pdf_files_read':pdf_read,'pdf_files_without_text':pdf_no_text,'pdf_files_failed':pdf_failed,'sections_enriched':enriched,'sections_total':sum(bool(r.get('sections')) for r in records),'invalid_sections_removed':cleaned,'separate_sections':section_count,'tracks_conferences':sum(bool(r.get('tracks')) for r in records),'topics_total':sum(sum(len(t.get('topics',[])) for t in r.get('tracks',[])) for r in records),'fees_with_source':sum(bool(r.get('fee_source_url')) for r in records)}
 d['last_run_summary']['sources_by_country']={k:sum(1 for u,c in SOURCES if country_for_url(u)==k) for k in ['Казахстан','Узбекистан','Кыргызстан','Азербайджан','Армения','Таджикистан','Туркменистан']}
 CATALOG.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(f'Источников: {len(SOURCES)}; HTML-страниц доступно: {checked}; ошибок: {failed}')
 print(f'Ссылок-кандидатов: {len(candidates)}; проверено страниц кандидатов: {len(validated)}; добавлено: {added}; записей: {len(records)}')
 print(f'PDF прочитано: {pdf_read}; без текста: {pdf_no_text}; ошибок PDF: {pdf_failed}')
 print('Все новые записи требуют проверки редактором; существующие записи сохранены.')

if __name__=='__main__':main()
