#!/usr/bin/env python3
"""Non-destructive Research Navigator relational JSON export (schema 2.0).
Reads legacy catalog; never modifies conferences.json or sections.json.
Idempotent, stable keys, nullable unknowns, source provenance and FK checking.
"""
from __future__ import annotations
import argparse, hashlib, json, re, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
COUNTRIES={'Казахстан':'KZ','Узбекистан':'UZ','Кыргызстан':'KG','Азербайджан':'AZ','Армения':'AM','Таджикистан':'TJ','Туркменистан':'TM'}

def key(*parts):return hashlib.sha256('|'.join(str(p).strip().casefold() for p in parts).encode('utf-8')).hexdigest()[:18]
def urlclean(s):
 if not isinstance(s,str) or not s.startswith(('https://','http://')):return None
 p=urlsplit(s.strip());return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/') or '/',p.query,''))
def load(path,property):
 if not path.exists():raise FileNotFoundError(f'Отсутствует {path}; сначала запустите основной мониторинг.')
 obj=json.loads(path.read_text(encoding='utf-8'))
 if not isinstance(obj,dict) or not isinstance(obj.get(property),list):raise ValueError(f'Ожидается объект JSON с массивом {property}: {path}')
 return obj

def make_tables(catalog, legacy_sections):
 tables={t:[] for t in ('countries','conferences','tracks','topics','sections','sources','conference_sources','fees','deadlines')}
 countries_seen=set(); sources_seen=set(); links_seen=set(); tracks_seen=set(); topics_seen=set(); section_seen=set(); fee_seen=set(); deadlines_seen=set(); conference_ids=set(); aliases=catalog.get('duplicate_aliases') or {}
 for c in catalog['conferences']:
  cid=str(c.get('id') or '').strip()
  if not cid:raise ValueError('Конференция без id')
  if cid in conference_ids:raise ValueError('Повторный conference id: '+cid)
  conference_ids.add(cid)
  country=str(c.get('country') or '').strip()
  code=COUNTRIES.get(country)
  if not code:
   city=str(c.get('city') or '').casefold()
   if city in ('алматы','астана','костанай','туркестан','шымкент','каскелен','павлодар','караганда','семей','тараз','петропавловск'):code='KZ'
  if code and code not in countries_seen:
   countries_seen.add(code);tables['countries'].append({'id':code,'name_ru':next(k for k,v in COUNTRIES.items() if v==code)})
  tables['conferences'].append({'id':cid,'name':c.get('name'),'country_id':code,'city':c.get('city'),'start_date':c.get('start_date'),'end_date':c.get('end_date'),'deadline':c.get('deadline'),'description':c.get('description'),'topic_summary':c.get('topic'),'website_url':c.get('url'),'review_status':c.get('review_status'),'indexing_status':c.get('indexing_status'),'event_languages':c.get('event_languages') or [],'exclude_from_recommendations':bool(c.get('exclude_from_recommendations'))})
  for label,url in [('main',c.get('url')),('topics',c.get('sections_source_url')),('pdf',c.get('pdf_source_url')),('fees',c.get('fee_source_url'))]:
   clean=urlclean(url)
   if clean:
    sid='src-'+key(clean)
    if sid not in sources_seen:
     sources_seen.add(sid);tables['sources'].append({'id':sid,'url':clean,'host':urlsplit(clean).netloc,'kind':('pdf' if clean.lower().endswith('.pdf') else 'webpage')})
    lid=(cid,sid,label)
    if lid not in links_seen:
     links_seen.add(lid);tables['conference_sources'].append({'conference_id':cid,'source_id':sid,'role':label})
  for index,t in enumerate(c.get('tracks') or []):
   if not isinstance(t,dict):continue
   name=str(t.get('title') or '').strip()
   if not name:continue
   tid='track-'+key(cid,name)
   if tid not in tracks_seen:
    tracks_seen.add(tid);tables['tracks'].append({'id':tid,'conference_id':cid,'title':name,'position':index,'verification_status':c.get('tracks_verification_status') or 'extracted_unverified','source_url':c.get('tracks_source_url') or c.get('url')})
   for j,item in enumerate(t.get('topics') or []):
    text=item if isinstance(item,str) else (item.get('title') if isinstance(item,dict) else '')
    text=str(text or '').strip()
    if not text:continue
    oid='topic-'+key(tid,text)
    if oid not in topics_seen:
     topics_seen.add(oid);tables['topics'].append({'id':oid,'track_id':tid,'conference_id':cid,'title':text,'position':j,'verification_status':'extracted_unverified'})
  for kind,prefix in [('participation',''),('publication','publication_')]:
   status=c.get(prefix+'fee_status') or 'unknown';amount=c.get(prefix+'fee_amount');currency=c.get(prefix+'fee_currency')
   if amount is not None or status not in ('unknown','not_specified',None):
    fid='fee-'+key(cid,kind,str(amount),str(currency))
    if fid not in fee_seen:
     fee_seen.add(fid);tables['fees'].append({'id':fid,'conference_id':cid,'fee_type':kind,'amount':amount,'currency':currency,'status':status,'source_url':c.get(prefix+'fee_source_url') or c.get('fee_source_url'),'tariff_note':None})
  for kind,field in [('submission', 'deadline'),('event_start','start_date'),('event_end','end_date')]:
   val=c.get(field)
   if val:
    did='deadline-'+key(cid,kind)
    if did not in deadlines_seen:
     deadlines_seen.add(did);tables['deadlines'].append({'id':did,'conference_id':cid,'date':val,'date_type':kind,'source_url':c.get('url')})
 for s in legacy_sections['sections']:
  cid=aliases.get(s.get('conference_id'),s.get('conference_id'))
  title=str(s.get('title') or '').strip()
  if not cid or not title or cid not in conference_ids:continue
  sid=str(s.get('id') or ('section-'+key(cid,title)))
  if sid in section_seen:continue
  section_seen.add(sid)
  tables['sections'].append({'id':sid,'conference_id':cid,'title':title,'source_url':s.get('source_url'),'review_status':s.get('review_status'),'extraction_method':s.get('extraction_method'),'checked_at':s.get('checked_at')})
 validate(tables)
 return tables

def validate(t):
 ids={name:{str(r['id']) for r in rows} for name,rows in t.items() if rows and 'id' in rows[0]}
 for name in ('countries','conferences','tracks','topics','sections','sources','fees','deadlines'):
  rows=t[name]
  if len(rows)!=len({x['id'] for x in rows}):raise ValueError('Повтор ID в '+name)
 for name in ('tracks','topics','sections','conference_sources','fees','deadlines'):
  for item in t[name]:
   if item['conference_id'] not in ids.get('conferences',set()):raise ValueError('Неизвестная конференция в '+name)
 for item in t['topics']:
  if item['track_id'] not in ids.get('tracks',set()):raise ValueError('Тема без направления')
 for item in t['conferences']:
  if item['country_id'] and item['country_id'] not in ids.get('countries',set()):raise ValueError('Неизвестная страна')
 for item in t['conference_sources']:
  if item['source_id'] not in ids.get('sources',set()):raise ValueError('Источник отсутствует')

def write(t,out,updated):
 out.mkdir(parents=True,exist_ok=True)
 for name,rows in t.items():
  (out/(name+'.json')).write_text(json.dumps({'schema_version':2,'updated_at':updated,'items':rows},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 (out/'manifest.json').write_text(json.dumps({'schema_version':2,'updated_at':updated,'counts':{k:len(v) for k,v in t.items()},'legacy_compatibility':True},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def export_sqlite(t,path):
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():path.unlink()
 db=sqlite3.connect(path)
 try:
  db.execute('PRAGMA foreign_keys=ON')
  db.executescript('''CREATE TABLE countries(id TEXT PRIMARY KEY,name_ru TEXT NOT NULL);
  CREATE TABLE conferences(id TEXT PRIMARY KEY,name TEXT,country_id TEXT REFERENCES countries(id),city TEXT,start_date TEXT,end_date TEXT,deadline TEXT,description TEXT,topic_summary TEXT,website_url TEXT,review_status TEXT,indexing_status TEXT,event_languages TEXT,exclude_from_recommendations INTEGER);
  CREATE TABLE tracks(id TEXT PRIMARY KEY,conference_id TEXT NOT NULL REFERENCES conferences(id),title TEXT,position INTEGER,verification_status TEXT,source_url TEXT);
  CREATE TABLE topics(id TEXT PRIMARY KEY,track_id TEXT NOT NULL REFERENCES tracks(id),conference_id TEXT NOT NULL REFERENCES conferences(id),title TEXT,position INTEGER,verification_status TEXT);
  CREATE TABLE sections(id TEXT PRIMARY KEY,conference_id TEXT NOT NULL REFERENCES conferences(id),title TEXT,source_url TEXT,review_status TEXT,extraction_method TEXT,checked_at TEXT);
  CREATE TABLE sources(id TEXT PRIMARY KEY,url TEXT UNIQUE,host TEXT,kind TEXT);
  CREATE TABLE conference_sources(conference_id TEXT REFERENCES conferences(id),source_id TEXT REFERENCES sources(id),role TEXT,PRIMARY KEY(conference_id,source_id,role));
  CREATE TABLE fees(id TEXT PRIMARY KEY,conference_id TEXT REFERENCES conferences(id),fee_type TEXT,amount REAL,currency TEXT,status TEXT,source_url TEXT,tariff_note TEXT);
  CREATE TABLE deadlines(id TEXT PRIMARY KEY,conference_id TEXT REFERENCES conferences(id),date TEXT,date_type TEXT,source_url TEXT);''')
  for name, rows in t.items():
   for row in rows:
    cols=list(row); vals=[json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else int(v) if isinstance(v,bool) else v for v in row.values()]
    db.execute(f"INSERT INTO {name} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",vals)
  db.commit()
  if db.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('SQLite foreign key check failed')
 finally:db.close()

def main():
 p=argparse.ArgumentParser();p.add_argument('--data-dir',type=Path,default=DATA);p.add_argument('--output-dir',type=Path);p.add_argument('--sqlite',type=Path);args=p.parse_args()
 d=args.data_dir;cat=load(d/'conferences.json','conferences');sec=load(d/'sections.json','sections')
 tables=make_tables(cat,sec)
 out=args.output_dir or d/'normalized'
 write(tables,out,cat.get('updated_at') or datetime.now(timezone.utc).isoformat())
 if args.sqlite:export_sqlite(tables,args.sqlite)
 print('Normalized schema v2:',', '.join(f'{k}={len(v)}' for k,v in tables.items()))
 print('Legacy files preserved:',d/'conferences.json',d/'sections.json')
if __name__=='__main__':main()
