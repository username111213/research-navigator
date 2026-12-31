#!/usr/bin/env python3
"""Research Navigator SEO URL consistency checker (no third-party packages).

Verifies sitemap <loc>, canonical, OpenGraph URL, and schema.org Event.url.
--check performs read-only validation; no deletion or network calls.
"""
from __future__ import annotations
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

BASE = 'https://username111213.github.io/research-navigator/'

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical=[]; self.og=[]; self.scripts=[]; self.in_jsonld=False; self.buffer=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='link' and a.get('rel','').lower()=='canonical': self.canonical.append(a.get('href',''))
        if tag=='meta' and a.get('property','').lower()=='og:url': self.og.append(a.get('content',''))
        if tag=='script' and a.get('type','').lower()=='application/ld+json':
            self.in_jsonld=True; self.buffer=[]
    def handle_data(self,data):
        if self.in_jsonld:self.buffer.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.in_jsonld:
            self.scripts.append(''.join(self.buffer));self.in_jsonld=False;self.buffer=[]

def inspect(root:Path,base:str):
    errors=[]; sitemap=root/'sitemap.xml'
    if not sitemap.is_file(): return ['sitemap.xml отсутствует']
    try:
        tree=ET.parse(sitemap)
        locs=[el.text.strip() for el in tree.iter() if el.tag.endswith('}loc') and el.text]
    except (ET.ParseError, OSError) as ex: return [f'Ошибка XML: {ex}']
    if len(locs)!=len(set(locs)): errors.append('В sitemap.xml есть дубли URL')
    if not locs: errors.append('Sitemap пуст')
    required={base,base+'conferences/'}
    for url in required:
        if url not in locs:errors.append('В sitemap отсутствует '+url)
    for loc in locs:
        if not loc.startswith(base):errors.append('Внешний URL в sitemap: '+loc);continue
        if not loc.endswith('/'):errors.append('Отсутствует завершающий /: '+loc);continue
        rel=loc[len(base):]
        path=root/rel/'index.html' if rel else root/'index.html'
        if not path.is_file():errors.append(f'В Sitemap указан отсутствующий файл: {path}');continue
        page=PageParser()
        try:page.feed(path.read_text(encoding='utf-8'))
        except Exception as ex:errors.append(f'Не удалось прочитать {path}: {ex}');continue
        if page.canonical!=[loc]:errors.append(f'canonical не совпадает с sitemap для {loc}: {page.canonical}')
        if rel.startswith('conferences/') and rel!='conferences/':
            if page.og!=[loc]:errors.append(f'og:url не совпадает: {loc}')
            event_urls=[]
            for script in page.scripts:
                try: data=json.loads(script)
                except json.JSONDecodeError:errors.append(f'Некорректный JSON-LD: {loc}');continue
                nodes=data if isinstance(data,list) else [data]
                for node in nodes:
                    if not isinstance(node,dict):continue
                    if node.get('@type')=='Event' or 'Event' in (node.get('@type') if isinstance(node.get('@type'),list) else []):
                        event_urls.append(node.get('url'))
            if event_urls!=[loc]:errors.append(f'Event.url не совпадает: {loc}, найдено {event_urls}')
    if not (root/'app.js').is_file(): errors.append('app.js отсутствует')
    else:
        app=(root/'app.js').read_text(encoding='utf-8')
        if 'canonicalConfUrl(c)' not in app or 'href="${esc(canonicalConfUrl(c)||url)}"' not in app:
            errors.append('В app.js нет ссылок из названия карточки на канонические страницы конференций')
    return errors

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='.');p.add_argument('--base-url',default=BASE)
    args=p.parse_args();base=args.base_url.rstrip('/')+'/'
    if not(base.startswith('https://') and urlparse(base).netloc):p.error('Требуется HTTPS base URL')
    errors=inspect(Path(args.root),base)
    if errors:
        print('SEO CONSISTENCY: FAILED')
        for e in errors:print(' -',e)
        sys.exit(1)
    print('SEO CONSISTENCY: PASS — все URL, canonical, og:url и Event.url согласованы')

if __name__=='__main__':main()
