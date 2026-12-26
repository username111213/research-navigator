#!/usr/bin/env python3
"""Research Navigator: weekly discovery on official Kazakhstani university pages.

The tool discovers candidate conference announcements, without inventing metadata.
It never infers Scopus/WoS status, fees or deadlines from generic page text.
"""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse, urlsplit, urlunsplit
from urllib.request import Request, urlopen

DATA = Path(__file__).resolve().parents[1] / 'data' / 'conferences.json'
YEARS = ('2027', '2028', '2029')
# Initial official discovery pages. They are sources to scan, not confirmed
# pages dedicated to conferences. Some can be temporarily inaccessible.
SOURCES = [
    ('https://ksu.edu.kz/ru/conferences/', 'Костанай'),
    ('https://ksu.edu.kz/en/conferences/', 'Костанай'),
    ('https://farabi.university/', 'Алматы'),
    ('https://enu.kz/', 'Астана'),
    ('https://astanait.edu.kz/', 'Астана'),
    ('https://iitu.edu.kz/', 'Алматы'),
    ('https://satbayev.university/', 'Алматы'),
    ('https://almau.edu.kz/', 'Алматы'),
    ('https://nu.edu.kz/', 'Астана'),
    ('https://sdu.edu.kz/', 'Каскелен'),
    ('https://kbtu.edu.kz/', 'Алматы'),
    ('https://kaznaru.edu.kz/', 'Алматы'),
    ('https://kaznmu.edu.kz/', 'Алматы'),
    ('https://ab.aiu.edu.kz/', 'Астана'),
    ('https://auezov.edu.kz/', 'Шымкент'),
    ('https://ayu.edu.kz/', 'Туркестан'),
    ('https://zhetysu.edu.kz/', 'Талдыкорган'),
    ('https://toraighyrov.edu.kz/', 'Павлодар'),
    ('https://buketov.edu.kz/', 'Караганда'),
    ('https://shakarim.edu.kz/', 'Семей'),
    ('https://wku.edu.kz/', 'Уральск'),
    ('https://atyrau.edu.kz/', 'Атырау'),
    ('https://dulaty.edu.kz/', 'Тараз'),
    ('https://q-university.edu.kz/ru/about/news/events/', 'Алматы'),
    ('https://decai.almau.edu.kz/', 'Алматы'),
]
ALLOWED_HOSTS = tuple(sorted({urlparse(url).hostname.removeprefix('www.') for url, _ in SOURCES}))
CONF = re.compile(r'conference|congress|symposium|конференц|симпозиум|чтения|forum|форум|conf(?:erence)?[-/_]', re.I)
INDEX_LINK = re.compile(r'конференц|наук|мероприят|событи|event|conference|science|news|research', re.I)
MAX_EXTRA_INDEXES = 15
MAX_NEW = 25
TIMEOUT = 7

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.href = None; self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href'); self.parts = []
    def handle_data(self, data):
        if self.href is not None: self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == 'a':
            if self.href: self.links.append((self.href, ' '.join(' '.join(self.parts).split())))
            self.href = None; self.parts = []

def canonical(url):
    p = urlsplit(url)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(),p.path.rstrip('/') or '/', p.query, ''))

def trusted(url):
    p = urlparse(url)
    h = (p.hostname or '').lower().removeprefix('www.')
    return p.scheme == 'https' and any(h == x or h.endswith('.' + x) for x in ALLOWED_HOSTS)

def fetch(url):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; ResearchNavigator/4.0; academic conference index)', 'Accept':'text/html,application/xhtml+xml'})
    for attempt in range(2):
        try:
            with urlopen(req, timeout=TIMEOUT) as r:
                typ = r.headers.get('Content-Type', '').lower()
                if 'html' not in typ and 'xml' not in typ: raise ValueError('Unsupported content type')
                return r.read(900_000).decode(r.headers.get_content_charset() or 'utf-8',errors='replace')
        except (HTTPError,URLError,TimeoutError,OSError,ValueError):
            if attempt == 1: raise
            sleep(.4)

def scan(url, city):
    try:
        html = fetch(url)
        parser = LinkParser(); parser.feed(html)
        return url, city, parser.links, None
    except (HTTPError,URLError,TimeoutError,OSError,ValueError) as e:
        return url, city, [], type(e).__name__

def main():
    content = json.loads(DATA.read_text(encoding='utf-8'))
    entries = content['conferences']
    known = {canonical(c['url']) for c in entries if c.get('url')}
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    successful = 0; errors = 0; candidates = {}; second_level = {}

    def consume(url, city, links):
        for href, title in links:
            if not href or not title: continue
            target = canonical(urljoin(url, href))
            if not trusted(target) or target == canonical(url): continue
            text = (title + ' ' + urlparse(target).path)
            if any(y in text for y in YEARS) and CONF.search(text):
                if target not in known:
                    # Candidate, not independently validated as an actual CFP.
                    candidates.setdefault(target, (title.strip()[:180], city))
            elif INDEX_LINK.search(text) and len(second_level) < MAX_EXTRA_INDEXES:
                # Visit only index-like pages within the same official host.
                second_level.setdefault(target, city)

    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [pool.submit(scan, url,city) for url,city in SOURCES]
        for future in as_completed(tasks):
            url,city,links,error = future.result()
            if error: errors += 1; print('Ошибка источника:', url,error)
            else: successful += 1; consume(url,city,links)

    # One additional level for official event/news indices, never an unbounded crawl.
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks=[pool.submit(scan,url,city) for url,city in list(second_level.items())[:MAX_EXTRA_INDEXES]]
        for future in as_completed(tasks):
            url,city,links,error=future.result()
            if error: errors+=1; print('Ошибка второго уровня:',url,error)
            else: successful+=1; consume(url,city,links)

    added = 0
    for url,(title,city) in sorted(candidates.items()):
        if added >= MAX_NEW: break
        if canonical(url) in known: continue
        entries.append({
            'id':'auto-'+hashlib.sha256(url.encode()).hexdigest()[:12],
            'name':title, 'city':city,'start_date':None,'end_date':None,'deadline':None,
            'topic':'Требует проверки','description':'Ссылка автоматически обнаружена на официальном университетском сайте; сведения о мероприятии необходимо проверить.',
            'url':url,'indexing':[],'indexing_status':'unknown','indexing_note':'Нет подтвержденных сведений об индексации.',
            'discovery':'automatic','source_checked_at':now,
            'fee_status':'unknown','fee_amount':None,'fee_currency':None,
            'publication_fee_status':'unknown','publication_fee_amount':None,'publication_fee_currency':None,
            'participation_format':'unknown','categories':[],
        })
        known.add(canonical(url));added+=1
    entries.sort(key=lambda c:(c.get('start_date') is None,c.get('start_date') or '9999',c.get('name','')))
    content['updated_at']=now
    content['last_run_summary']={'sources_requested':len(SOURCES),'pages_checked_successfully':successful,'pages_failed':errors,'new_candidates_added':added,'total_entries':len(entries)}
    DATA.write_text(json.dumps(content,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Запрошено исходных источников:',len(SOURCES))
    print('Успешно прочитано страниц:',successful,'; ошибок:',errors)
    print('Новых кандидатов:',added,'; всего записей:',len(entries))
    print('Важно: автоматически найденные ссылки требуют ручной проверки.')

if __name__ == '__main__': main()
