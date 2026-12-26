#!/usr/bin/env python3
"""Еженедельное обновление каталога из официальных источников.

Стратегия: проверяем доступность/изменение источников, обнаруживаем ссылки на
объявления 2027/2028 годов на университетских страницах. Новые записи имеют
статус 'не проверено'; индексируемость никогда не определяется по ключевому слову.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError, HTTPError
from time import sleep
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'conferences.json'
YEARS = ('2027', '2028')
# Эти страницы вузов являются исходными точками. При необходимости список расширяется.
DISCOVERY_PAGES = [
    ('https://www.ksu.edu.kz/en/conferences/', 'Костанай'),
    ('https://www.ksu.edu.kz/ru/conferences/', 'Костанай'),
    ('https://farabi.university/', 'Алматы'),
    ('https://astanait.edu.kz/', 'Астана'),
    ('https://enu.kz/', 'Астана'),
    ('https://nu.edu.kz/', 'Астана'),
    ('https://almau.edu.kz/', 'Алматы'),
    ('https://iitu.edu.kz/', 'Алматы'),
    ('https://satbayev.university/', 'Алматы'),
]
ALLOWED_HOSTS = ('ksu.edu.kz', 'farabi.university', 'almau.edu.kz',
                 'astanait.edu.kz', 'nu.edu.kz', 'sdu.edu.kz', 'satbayev.university',
                 'enu.kz', 'iitu.edu.kz')
CONFERENCE_WORDS = re.compile(r'conference|congress|symposium|конференц|симпозиум|форум|conf[/-]', re.I)
MAX_NEW_PER_RUN = 15


def fetch(url):
    """Two attempts for transient errors; failed sites do not stop updating."""
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; ResearchNavigator/3.0; academic monitoring)'})
    for attempt in range(2):
        try:
            with urlopen(req, timeout=10) as response:
                content_type = response.headers.get('Content-Type', '')
                if not any(t in content_type.lower() for t in ('html', 'text/plain', 'xml')):
                    raise ValueError('Unsupported content type: ' + content_type)
                data = response.read(1_500_000)
                return data.decode(response.headers.get_content_charset() or 'utf-8', errors='replace')
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            if attempt: raise
            sleep(1)


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None
        self.text = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href')
            self.text = []
    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)
    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.links.append((self.href, ' '.join(' '.join(self.text).split())))
            self.href = None
            self.text = []


def trusted_host(url):
    h = (urlparse(url).hostname or '').lower()
    return urlparse(url).scheme == 'https' and any(h == a or h.endswith('.' + a) for a in ALLOWED_HOSTS)


def main():
    content = json.loads(DATA.read_text(encoding='utf-8'))
    entries = content['conferences']
    known_urls = {x['url'].split('#')[0].rstrip('/') for x in entries}
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    ok = 0
    failures = 0
    for c in entries:
        if c.get('discovery') == 'automatic':
            continue
        try:
            html = fetch(c['url'])
            digest = hashlib.sha256(html.encode('utf-8')).hexdigest()
            old = c.get('source_sha256')
            c['source_changed'] = bool(old and old != digest)
            c['source_sha256'] = digest
            c['source_checked_at'] = now
            c['source_error'] = None
            ok += 1
        except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
            c['source_error'] = type(exc).__name__
            failures += 1
            print('Недоступен источник:', c['name'], exc)

    added = 0
    for source_url, city in DISCOVERY_PAGES:
        try:
            parser = Anchors()
            parser.feed(fetch(source_url))
            for href, title in parser.links:
                target = urljoin(source_url, href).split('#')[0]
                key = target.rstrip('/')
                combined = title + ' ' + target
                if (not title or not any(y in combined for y in YEARS)
                        or not CONFERENCE_WORDS.search(combined)
                        or not trusted_host(target) or key in known_urls
                        or key == source_url.rstrip('/') or added >= MAX_NEW_PER_RUN):
                    continue
                # Не объявляем событие состоявшимся/индексируемым без проверки.
                new_id = 'auto-' + hashlib.sha256(key.encode()).hexdigest()[:12]
                entries.append({
                    'id': new_id, 'name': title[:180], 'city': city,
                    'start_date': None, 'deadline': None,
                    'topic': 'Тематика требует проверки',
                    'description': 'Автоматически обнаруженное объявление на официальном сайте. Даты и условия необходимо проверить.',
                    'url': target, 'indexing': [], 'indexing_status': 'unknown',
                    'indexing_note': 'Индексация не проверена.',
                    'discovery': 'automatic', 'source_checked_at': now,
                    'fee_status': 'unknown', 'fee_amount': None, 'fee_currency': None,
                    'publication_fee_status': 'unknown', 'publication_fee_amount': None,
                    'publication_fee_currency': None, 'participation_format': 'unknown',
                    'end_date': None, 'categories': [],
                })
                known_urls.add(key)
                added += 1
        except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
            failures += 1
            print('Не удалось прочитать страницу объявлений:', source_url, exc)

    entries.sort(key=lambda c: (c.get('start_date') is None, c.get('start_date') or '9999', c['name']))
    if ok or added:
        content['updated_at'] = now
        DATA.write_text(json.dumps(content, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Успешно проверено исходных карточек: {ok}; ошибок подключения: {failures}; новых объявлений: {added}; всего записей: {len(entries)}')


if __name__ == '__main__':
    main()
