#!/usr/bin/env python3
"""Research Navigator v12.9: conservative, source-grounded indexing audit.

Adds evidence and routes without rewriting verified indexing or deleting any fields.
A publisher/organizer statement never proves actual database inclusion of the 2027 volume.
"""
import argparse
import datetime as dt
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
INDEX_RE=re.compile(r'\bscopus\b|\b(?:web\s+of\s+science|wos|cpc[iI]|conference proceedings citation index)\b',re.I)
CLAIM_RE=re.compile(r'\b(indexed|indexing|indexation|included|abstracted|covered|submitted|published|publication|proceedings|accepted|selected|listed)\b|индексир|индексац|публикац|сборник',re.I)
PARTNER_RE=re.compile(r'(?:selected|extended|invited|recommended|special issue|partner|cooperat|journal|отобранн|расширенн|партнерск|журнал)',re.I)
PAST_RE=re.compile(r'(?:20(?:1\d|2[0-6])|previous|past editions?|prior years?|last years?|former|прошл|предыдущ)',re.I)
FUTURE_RE=re.compile(r'(?:will be|will\s+be\s+indexed|expected|planned|planning|intend|aim|submitted|under review|approval pending|subject to|будут|планиру|ожида|предполага)',re.I)
NEG_RE=re.compile(r'(?:not indexed|is not indexed|not guaranteed|no guarantee|cannot guarantee|not\s+yet\s+indexed|не индексиру|не гарант|не подтвержден)',re.I)
DIRECT_RE=re.compile(r'(?:indexed\s+(?:by|in)|indexing\s+(?:by|in)|included\s+in|covered\s+by|scopus-indexed|scopus\s+indexing|indexing\s+in\s+scopus|индексир\w*\s+в|будут\s+индексир)',re.I)
LINK_RE=re.compile(r'(?:publication|proceeding|indexing|journal|c[fp]|call.for.paper|important.date|about|публикац|сборник|индексац)',re.I)
UA='ResearchNavigator-EvidenceAudit/12.9 (+public academic catalogue; limited requests)'
TODAY=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def allowed_url(url):
    try:
        p=urlparse(url)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):return False
        if p.hostname.lower() in ('localhost',) or p.hostname.lower().endswith(('.local','.internal')):return False
        # Explicit DNS resolution protects requests from SSRF via malicious catalogue entries.
        for entry in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM):
            if not ipaddress.ip_address(entry[4][0]).is_global:return False
        return True
    except (ValueError,OSError):return False


def read_page(session,url,max_bytes=900000,redirects_left=3):
    if not allowed_url(url):raise ValueError('Blocked untrusted or local URL')
    response=session.get(url,timeout=(7,14),allow_redirects=False,headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml'},stream=True)
    try:
        if response.status_code in (301,302,303,307,308):
            # Resolve redirects only after independently validating the new HTTPS destination.
            location=response.headers.get('Location','')
            target=urljoin(url,location)
            if target==url or not allowed_url(target):raise ValueError('Unsafe redirect destination')
            return read_page(session,target,max_bytes=max_bytes,redirects_left=redirects_left-1) if redirects_left>0 else (_ for _ in ()).throw(ValueError('Too many redirects'))
        response.raise_for_status()
        if not ('html' in response.headers.get('Content-Type','').lower()):raise ValueError('Not HTML')
        buf=bytearray()
        for part in response.iter_content(32768):
            buf.extend(part)
            if len(buf)>max_bytes:raise ValueError('Page exceeds safety limit')
        response._content=bytes(buf)
        response.encoding=response.apparent_encoding if response.encoding is None else response.encoding
        return response.text
    finally:response.close()


def page_lines(soup):
    for t in soup(['script','style','noscript','svg','nav','footer','form']):t.decompose()
    main=soup.select_one('main') or soup.select_one('article') or soup.body or soup
    # Lines retain enough context for evidence snippets without mixing unrelated sections.
    lines=[re.sub(r'\s+',' ',x).strip() for x in main.stripped_strings]
    lines=[x for x in lines if x and len(x)<600]
    return lines


def classify(snippet,db,current_year):
    s=snippet.lower()
    if NEG_RE.search(s):return None
    if not INDEX_RE.search(s) or not CLAIM_RE.search(s):return None
    if db=='scopus' and not re.search(r'\bscopus\b',s):return None
    if db=='wos' and not re.search(r'web\s+of\s+science|\bwos\b|\bcpci\b|conference proceedings citation index',s):return None
    if PARTNER_RE.search(s) and re.search(r'journal|special issue|selected|extended|partner|журнал|расширенн|отобранн',s):
        if not re.search(r'conference\s+proceedings\s+(?:will\s+be\s+)?indexed',s):return 'partner_journal'
    # Old edition claims are reported separately from the new edition's promise.
    years=[int(y) for y in re.findall(r'\b20(?:1\d|2\d)\b',s)]
    if PAST_RE.search(s) and any(y<current_year for y in years) and not FUTURE_RE.search(s):return 'historical_claim'
    # One sentence can promise Scopus while only submitting to WoS for review.
    if db=='scopus' and re.search(r'indexed\s+(?:by|in)[^.]{0,100}scopus',s):return 'organizer_claim'
    if db=='wos' and re.search(r'(?:submitted|under review|approval pending|subject to)[^.]{0,130}(?:web\s+of\s+science|wos|cpci)',s):return 'submitted'
    if re.search(r'submitted|under review|approval pending|subject to|пода(?:н|ется).*рассмотр',s):return 'submitted'
    if DIRECT_RE.search(s) or (FUTURE_RE.search(s) and INDEX_RE.search(s)):return 'organizer_claim'
    return None


def evidence_from_page(url,html,year):
    soup=BeautifulSoup(html,'html.parser'); lines=page_lines(soup); found=[]
    for i,line in enumerate(lines):
        if not INDEX_RE.search(line):continue
        # Nearby strings may contain essential 'will be indexed' or 'proceedings'.
        windows=[line, ' '.join(lines[max(0,i-1):min(len(lines),i+2)])]
        for db in ('scopus','wos'):
            e=None
            for snippet in windows:
                status=classify(snippet,db,year)
                if status:
                    e={'database':db,'evidence_type':status,'source_url':url,
                       'excerpt':snippet[:450],'observed_at':TODAY,
                       'verification':'organizer_statement_unverified'}
                    break
            if e:found.append(e)
    links=[];base=urlparse(url)
    for a in soup.find_all('a',href=True):
        target=urldefrag(urljoin(url,a['href']))[0]
        t=urlparse(target)
        if t.scheme=='https' and t.hostname==base.hostname and LINK_RE.search((a.get_text(' ',strip=True)+' '+t.path)):
            if target!=url and target not in links and len(target)<700:links.append(target)
    return found,links[:12]


def best_kind(items,db):
    entries=[e for e in items if e['database']==db]
    if any(e['evidence_type']=='organizer_claim' for e in entries):return 'claimed'
    if any(e['evidence_type']=='submitted' for e in entries):return 'submitted'
    if any(e['evidence_type']=='historical_claim' for e in entries):return 'historical_only'
    if any(e['evidence_type']=='partner_journal' for e in entries):return 'partner_journal'
    return 'unknown'


def audit_conference(session,c,max_extra=3):
    original=c.get('url') or c.get('source_url')
    if not isinstance(original,str) or not original.startswith('https://'):return [],'No HTTPS source',0
    try:
        page=read_page(session,original); all_evidence,links=evidence_from_page(original,page,int(str(c.get('start_date') or '2027')[:4]))
        pages=1
        # Prioritize proceedings/publication routes over generic CFP.
        links.sort(key=lambda x:0 if re.search('publication|proceedings|index',x,re.I) else 1)
        for link in links[:max_extra]:
            time.sleep(0.25)
            try:
                html=read_page(session,link);ev,_=evidence_from_page(link,html,int(str(c.get('start_date') or '2027')[:4]));all_evidence.extend(ev);pages+=1
            except (requests.RequestException,ValueError,OSError):continue
        unique={}
        for e in all_evidence:
            key=e['database'],e['evidence_type'],e['source_url'],hashlib.sha1(e['excerpt'].encode()).hexdigest()[:12]
            unique[key]=e
        return list(unique.values())[:25],None,pages
    except (requests.RequestException,ValueError,OSError) as ex:return [],f'{type(ex).__name__}: {str(ex)[:100]}',0


def merge_record(c,new,apply):
    """Never downgrade confirmed or overwrite editor-verified fields."""
    after=dict(c)
    old=after.get('indexing_evidence') or []
    existing={(x.get('database'),x.get('evidence_type'),x.get('source_url'),x.get('excerpt')):x for x in old if isinstance(x,dict)}
    for item in new:
        key=(item['database'],item['evidence_type'],item['source_url'],item['excerpt'])
        existing[key]=item
    combined=list(existing.values())[-70:]
    routes={db:best_kind(combined,db) for db in ('scopus','wos')}
    if apply:
        after['indexing_evidence']=combined
        after['publication_routes']=dict(after.get('publication_routes') or {},**routes)
        after['indexing_audited_at']=TODAY
        # Claims can be surfaced in the old filter, but NEVER turn them into 'confirmed'.
        existing_tags={str(v).lower() for v in after.get('indexing',[]) if isinstance(v,str)}
        if after.get('review_status')!='verified':
            for db in ('scopus','wos'):
                if routes[db]=='claimed':existing_tags.add(db)
        if after.get('review_status')!='verified':after['indexing']=sorted(existing_tags)
        # Only UNKNOWN/EMPTY legacy statuses may be enriched; verified statuses are immutable.
        if after.get('indexing_status') in (None,'','unknown') and any(x=='claimed' for x in routes.values()):
            if after.get('review_status')!='verified' and not (after.get('field_provenance') or {}).get('indexing_status',{}).get('verification')=='editor_verified':
                after['indexing_status']='claimed'
                if not after.get('indexing_note') or re.search('не провер|не подтвержд|unknown',after.get('indexing_note',''),re.I):
                    after['indexing_note']='Индексация заявлена организатором; индексация материалов данного выпуска независимо не подтверждена.'
    return after,routes


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',default=str(ROOT/'data/conferences.json'))
    ap.add_argument('--report',default=str(ROOT/'data/indexing_audit_report.json'))
    ap.add_argument('--limit',type=int,default=30,help='Daily rotational batch; 0=all')
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args()
    path=Path(args.input);data=json.loads(path.read_text(encoding='utf-8'))
    confs=data['conferences'];batch=args.limit
    # Stable round robin by day: each daily audit visits a different slice, preserving order.
    offset=((dt.date.today().toordinal()//1)*batch)%len(confs) if batch and confs else 0
    chosen=(confs[offset:offset+batch]+confs[:max(0,offset+batch-len(confs))]) if batch and len(confs)>batch else confs
    selected_ids={str(c.get('id')) for c in chosen};result=[];changed=0;failed=0;pages=0;errors=[]
    session=requests.Session();session.trust_env=True
    for c in confs:
        if str(c.get('id')) not in selected_ids:result.append(c);continue
        ev,error,n=audit_conference(session,c);pages+=n
        if error:
            failed+=1;errors.append({'id':c.get('id'),'source':c.get('url'),'error':error})
        updated,routes=merge_record(c,ev,apply=bool(ev) and not args.dry_run)
        if updated!=c:changed+=1
        result.append(updated)
        print(f"{c.get('id','unknown')}: {routes} evidence={len(ev)}, pages={n}"+(f' error={error}' if error else ''))
    summary={'audit_version':'12.9','audited_at':TODAY,'total_conferences':len(confs),
             'checked':len(chosen),'pages_loaded':pages,'errors':failed,
             'changed_records':changed,'dry_run':args.dry_run,'unavailable_sources':errors,'results':[
                {'id':c.get('id'),'routes':(c.get('publication_routes') or {}),'evidence_count':len(c.get('indexing_evidence') or [])} for c in result]}
    Path(args.report).parent.mkdir(parents=True,exist_ok=True)
    Path(args.report).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if not args.dry_run and changed:
        data['conferences']=result
        # preserve unrelated root metadata, sections and all manually curated fields.
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'AUDIT checked={len(chosen)} changed={changed} failed={failed} pages={pages}')
    with open(os.environ.get('GITHUB_STEP_SUMMARY','/dev/null'),'a',encoding='utf-8') as f:
        f.write(f'## Research Navigator v12.9 — индексирование\nПроверено: {len(chosen)} / {len(confs)}; страниц: {pages}; обновлено: {changed}; ошибок: {failed}.\n\nЗаявление организатора не означает подтверждение индексации конкретного выпуска.\n')
    return 0

if __name__=='__main__':sys.exit(main())
