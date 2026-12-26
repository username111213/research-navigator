#!/usr/bin/env python3
"""Research Navigator data repairs (idempotent; preserves unknown records).

Usage: python scripts/audit_fixes.py
Runs after update_catalog.py in GitHub Actions. Changes ONLY data JSON files.
Never labels Scopus/WoS as verified without verifiable specific proceedings.
"""
from __future__ import annotations
import json, re, hashlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
CONFS = DATA / 'conferences.json'
SECTIONS = DATA / 'sections.json'
BACKUP = DATA / 'backup-before-audit-v11.4.json'
REPORT = DATA / 'audit_report.json'
MARKER = DATA / 'audit_baseline_applied.json'
DATE = datetime.now(timezone.utc).isoformat(timespec='seconds')
LANGS = ['Казахский','Русский','Английский']
DUPLICATES = {
 'auto-0979d57aeb4a':'innova-2027',
 'auto-540dd1f927d9':'innova-2027',
 'auto-574420964487':'altynsarin-2027',
 'auto-13a5acbabcc6':'altynsarin-2027',
 'auto-5db218538eda':'altynsarin-2027',
}
# Public source documents were inspected on 2026-12-26.
SOURCES = {
 'q':'https://q-university.edu.kz/ru/about/news/events/conference-90th-anniversary-chelekbay-2027',
 'decai':'https://decai.almau.edu.kz/',
 'tourism':'https://farabi.university/pages/880?lang=en',
 'accee':'https://www.asianccee.org/registration.html',
 'accee_dates':'https://www.asianccee.org/deadlines.html',
 'accee_cfp':'https://www.asianccee.org/cfp.html',
 'air':'https://theioes.org/conference/AIR2027/page/important-dates',
 'iness':'https://iness.kz/about-us/',
 'dtesi':'https://dtesi.iitu.edu.kz/new2027/author',
 'dtesi_topics':'https://dtesi.iitu.edu.kz/new2027/',
 'innova':'https://www.ksu.edu.kz/ru/conferences/innova-2027/',
 'altynsarin':'https://www.ksu.edu.kz/ru/conferences/mezhdunarodnaya-nauchno-prakticheskaya-konferenciya-altynsarinskie-chteniya-2027/',
}

def read(path, empty):
 return json.loads(path.read_text(encoding='utf-8')) if path.exists() else empty

def write(path, data):
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def norm(x):
 return re.sub(r'\s+',' ',str(x or '').casefold()).strip()

def source(rec, fields, url, note):
 ev=rec.setdefault('verified_field_sources',{})
 for field in fields:ev[field]={'url':url,'checked_at':'2026-12-26','basis':note,'verification':'source_observed_not_editor_approved'}

def set_fields(rec, fields, url, note):
 for k,v in fields.items():rec[k]=v
 source(rec,list(fields),url,note)

def canonical_name(rec):
 # Detect newly discovered duplicate language versions from KRU.
 url=str(rec.get('url') or '').lower();name=norm(rec.get('name'))
 if re.search(r'/conferences/innova-2027/?(?:\?|$)',url) or ('innova' in name and '2027' in name) or ('иннова' in name and '2027' in name):return 'innova-2027'
 if 'altynsarinskie-chteniya-2027' in url or ('алтынсарин' in name and '2027' in name) or ('altynsarin' in name and '2027' in name):return 'altynsarin-2027'
 return None

def merge_into(dst, src):
 # Preserve alternate URLs and any unique useful section/topic information.
 links=list(dst.get('alternate_urls') or [])
 for u in [src.get('url'),*(src.get('alternate_urls') or [])]:
  if u and u != dst.get('url') and u not in links:links.append(u)
 if links:dst['alternate_urls']=links
 for key in ('sections','event_languages'):
  current=list(dst.get(key) or [])
  for val in src.get(key) or []:
   if norm(val if isinstance(val,str) else val.get('title')) not in [norm(v if isinstance(v,str) else v.get('title')) for v in current]:current.append(val)
  if current:dst[key]=current
 if not dst.get('tracks') and src.get('tracks'):dst['tracks']=deepcopy(src['tracks'])
 for key in ('start_date','end_date','deadline','pdf_source_url'):
  if not dst.get(key) and src.get(key):dst[key]=src[key]

def fix(rec):
 id=rec.get('id')
 if id=='q-university-economics-2027':
  set_fields(rec,{'participation_format':'hybrid','event_languages':LANGS},SOURCES['q'],'Формат и три рабочих языка указаны организатором')
 elif id=='decai-2027':
  set_fields(rec,{'deadline':'2027-02-15','fee_status':'paid','fee_amount':10000,'fee_currency':'KZT','fee_source_url':SOURCES['decai'],'participation_format':'online'},SOURCES['decai'],'Дедлайн материалов и регистрационный взнос на странице организатора')
  # The 2027 tracks differ from the archive of 2026 (do not carry over old Topics).
  rec['sections']=[
   'Интеллектуальные образовательные экосистемы и технологии будущего',
   'Трансформация образовательных программ и новые модели университетского образования',
   'Системы поддержки принятия решений на основе данных в образовании',
   'Искусственный интеллект в преподавании',
   'Обучение программированию и развитие вычислительного мышления',
   'Оценивание образовательных результатов и обеспечение качества',
   'ИИ-компетенции, академическое лидерство и ответственная цифровая трансформация',
   'Будущее дистанционного и гибридного обучения',
   'Кибербезопасность и защита данных в образовательных технологиях'
  ]
  rec['sections_source_url']=SOURCES['decai'];rec['sections_review_status']='source_observed_2027'
 elif id=='kaznu-tourism-2027':
  set_fields(rec,{'end_date':'2027-04-24'},SOURCES['tourism'],'Срок проведения 22–24 апреля 2027')
 elif id=='accee-2027':
  options=[
    {'category':'Автор, очно','early':550,'late':600,'currency':'USD'},
    {'category':'Студент/член, очно','early':400,'late':435,'currency':'USD'},
    {'category':'Доклад онлайн','early':350,'late':400,'currency':'USD'},
    {'category':'Слушатель, очно','early':500,'late':550,'currency':'USD'},
    {'category':'Слушатель онлайн','early':250,'late':300,'currency':'USD'},
  ]
  set_fields(rec,{'deadline':'2027-02-12','start_date':'2027-05-03','end_date':'2027-05-04',
    'participation_format':'hybrid','fee_status':'paid','fee_amount':None,'fee_currency':'USD',
    'fee_options':options,'fee_early_deadline':'2027-03-12','fee_late_deadline':'2027-04-02',
    'fee_source_url':SOURCES['accee'],'indexing_status':'unknown','indexing':[],
    'indexing_note':'Индексируемые партнерские журналы: приглашение для отдельных расширенных статей; индексация сборника конференции не подтверждена.'},SOURCES['accee'],'Раздельные тарифы; индексация партнерских журналов не равна индексации сборника')
  source(rec,['deadline','start_date','end_date'],SOURCES['accee_dates'],'Официальная таблица ключевых дат')
  source(rec,['indexing_status','indexing'],SOURCES['accee_cfp'],'Описание публикационного маршрута')
 elif id=='air-2027':
  set_fields(rec,{'deadline':'2027-03-05','start_date':'2027-05-14','end_date':'2027-05-15'},SOURCES['air'],'Официальная страница Important Dates; подача полной статьи')
  # Pending Springer approval does not establish proceedings indexing.
  if rec.get('indexing_status')=='confirmed':
   rec['indexing_status']='claimed';rec['indexing_note']='Заявления о планируемой публикации требуют проверки; индексация материалов AIR 2027 не подтверждена.'
 elif id=='iness-2027':
  set_fields(rec,{'start_date':'2027-08-03','end_date':'2027-08-06','deadline':'2027-06-15','participation_format':'offline'},SOURCES['iness'],'Объявлены даты и очный формат (in-person only)')
  rec['sections']=[
   'High-Performance Materials and Technologies for Next-Generation Energy Systems',
   'Modern Trends in Energy Storage and Battery Engineering',
   'Advanced Electrochemical Systems and Functional Energy Applications',
   'Sustainable Technologies for Efficient Energy Conversion',
   'Artificial Intelligence and Computational Materials Engineering for Energy Systems',
   'Smart Sensing Technologies and Integrated Sensor Platforms',
   'Novel Catalytic Systems for Clean Energy Conversion',
   'Advanced Materials for Nuclear and Extreme Energy Environments',
   'Special Strategic Session — From Raw Materials to High-Value Technologies',
   'AIChE-Led Student Track'
  ]
  rec['sections_source_url']=SOURCES['iness'];rec['sections_review_status']='source_observed_2027'
 elif id=='dtesi-2027':
  set_fields(rec,{'start_date':'2027-02-24','end_date':'2027-02-25','deadline':'2026-11-30','participation_format':'hybrid'},SOURCES['dtesi'],'Условия для авторов и даты на сайте МУИТ')
  rec['submission_languages']=['Английский'];source(rec,['submission_languages'],SOURCES['dtesi'],'Язык рукописей: English only; язык заседаний не выводится из этого требования')
  if not rec.get('tracks'):
   rec['tracks']=[
    {'title':'Computational Intelligence','topics':['Machine Learning, Deep Learning','Natural Language Processing, Large Language Models','Computer Vision, Image/Video Analysis']},
    {'title':'Computer Science and Communications','topics':['Operating Systems, Software Systems, and Cloud Computing','Wireless and Wired Communications']},
    {'title':'Robotics and Automation','topics':['Autonomous Robots and Intelligent Systems','Embedded and Edge AI for Robotics']},
    {'title':'Educational Technology','topics':['Learning Technologies and Digital Education','Assessment and Learning Analytics']},
   ]
   rec['tracks_partial']=True
   rec['tracks_source_url']=SOURCES['dtesi_topics']
   rec['tracks_extraction_status']='source_excerpt_2027'
 elif id=='innova-2027':
  set_fields(rec,{'start_date':'2027-01-13','end_date':'2027-01-14','deadline':'2027-01-10','participation_format':'hybrid','event_languages':LANGS},SOURCES['innova'],'Даты и рабочие языки с официальной страницы')
 elif id=='altynsarin-2027':
  set_fields(rec,{'start_date':'2027-02-19','city':'Костанай'},SOURCES['altynsarin'],'Место и дата 19 февраля 2027')
 elif id=='sist-2027':
  # Keep as an explicitly unconfirmed *lead*, never invent a 2027 CFP.
  rec['review_status']='year_unconfirmed'
  rec['exclude_from_recommendations']=True
  rec['indexing_status']='unknown';rec['indexing']=[]
  rec['indexing_note']='Call for Papers SIST 2027 не найден в сохраненном первоисточнике; прежний URL вел на регистрацию SIST 2026.'
  rec['deadline']=None
  rec['start_date']=None
  rec['end_date']=None
  rec['date_status']='year_unconfirmed'
 elif id=='auto-d237e809a78d':
  # A title found under a dated announcements link is not evidence of event date.
  original=rec.get('name','')
  rec.setdefault('original_discovered_title',original)
  rec['name']='Международная научная конференция тюркологов — 2027 (предварительно)'
  rec['review_status']='source_unavailable'
  rec['topic']='Тюркология; точные секции и сроки не подтверждены'
  rec['start_date']=None;rec['deadline']=None
  rec['source_status']='requires_recheck'
 rec.setdefault('review_status','pending')
 return rec

def fix_sections(sections, merged_aliases, records):
 by_id={r['id'] for r in records}
 normalized=[];seen=set();remapped=0;removed=0
 for s in sections:
  s=deepcopy(s);old=s.get('conference_id')
  new=merged_aliases.get(old,old)
  if new!=old:s['conference_id']=new;remapped+=1
  if new not in by_id:removed+=1;continue
  title=norm(s.get('title') or s.get('topic_title'))
  if not title:removed+=1;continue
  key=(new,title)
  if key in seen:removed+=1;continue
  seen.add(key)
  if new!=old or not s.get('id'):
   s['id']='section-'+hashlib.sha256((new+'\x00'+title).encode()).hexdigest()[:16]
  normalized.append(s)
 return normalized,remapped,removed

def rebuild_verified_sections(sec_rows, records):
 # Replace outdated 2026 topic lists with the authoritative 2027 CFP where explicitly checked.
 reindexed={'decai-2027','iness-2027','dtesi-2027'}
 sec_rows=[s for s in sec_rows if s.get('conference_id') not in reindexed]
 for rec in records:
  if rec.get('id') not in reindexed:continue
  content=[(title,'') for title in rec.get('sections') or []]
  for track in rec.get('tracks') or []:
   content.extend((title,track.get('title','')) for title in track.get('topics',[]))
  seen=set()
  for title,track in content:
   title=title if isinstance(title,str) else title.get('title','')
   title=str(title).strip();key=norm(title)
   if not key or key in seen:continue
   seen.add(key)
   sec_rows.append({
    'id':'section-'+hashlib.sha256((rec['id']+'\x00'+key).encode()).hexdigest()[:16],
    'conference_id':rec['id'],'title':title,'track_title':track or None,
    'source_url':rec.get('tracks_source_url') if track else rec.get('sections_source_url'),
    'review_status':'source_observed_unverified','extraction_method':'audit_2027_cfp',
    'deadline':rec.get('deadline'),'checked_at':DATE,
   })
 return sec_rows

def main():
 if MARKER.exists():
  print('Исторический аудит уже применен; универсальные проверки продолжатся отдельно')
  return
 c=read(CONFS,{'conferences':[]});original=deepcopy(c);rows=c.get('conferences',[])
 if not rows:raise RuntimeError('Каталог пустой: остановка, чтобы не стереть данные')
 if not BACKUP.exists():write(BACKUP,original)
 s=read(SECTIONS,{'sections':[]})
 by_id={r.get('id'):deepcopy(r) for r in rows}
 alias=dict(DUPLICATES)
 # Recognize translations uploaded by future monitoring runs.
 for rec in rows:
  target=canonical_name(rec)
  if target and rec.get('id')!=target and target in by_id:
   alias[rec['id']]=target
 for old,new in alias.items():
  if old in by_id and new in by_id and old!=new:merge_into(by_id[new],by_id[old])
 unique=[];duplicates=[]
 for row in rows:
  id=row.get('id')
  if id in alias and alias[id] in by_id and alias[id]!=id:
   duplicates.append({'id':id,'merged_into':alias[id],'url':row.get('url')})
   continue
  rec=fix(by_id[id]);unique.append(rec)
 unique.sort(key=lambda x:(not bool(x.get('start_date')),x.get('start_date') or '9999',x.get('name') or ''))
 c['conferences']=unique
 c['updated_at']=DATE
 c['audit_updated_at']=DATE
 c['duplicate_aliases']={**c.get('duplicate_aliases',{}),**{entry['id']:entry['merged_into'] for entry in duplicates}}
 if isinstance(c.get('last_run_summary'),dict):c['last_run_summary']['total_entries']=len(unique)
 sec_rows,remapped,removed=fix_sections(s.get('sections',[]),alias,unique)
 sec_rows=rebuild_verified_sections(sec_rows,unique)
 s['sections']=sec_rows;s['updated_at']=DATE
 report={
  'audit_date':'2026-12-26','applied_at':DATE,'before':len(rows),'after':len(unique),
  'duplicates_merged':duplicates,'section_ids_remapped':remapped,'section_duplicates_or_orphans_removed':removed,
  'field_source_policy':'Source-observed does not mean editorially verified',
  'source_unavailable_ids':[r['id'] for r in unique if r.get('review_status') in ('year_unconfirmed','source_unavailable')],
  'record_ids':[r['id'] for r in unique],
 }
 write(CONFS,c);write(SECTIONS,s);write(REPORT,report)
 write(MARKER,{'applied_at':DATE,'audit_version':'v11.4_initial_one_time'})
 print(f"АУДИТ: было {len(rows)}, стало {len(unique)}; объединено {len(duplicates)}; секций переназначено {remapped}, удалено дублей/сирот {removed}")
 print('Резервная копия:',BACKUP)
 print('Отчет:',REPORT)

if __name__=='__main__':main()
