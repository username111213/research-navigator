#!/usr/bin/env python3
"""Build static, crawlable conference pages and sitemap from Research Navigator JSON.

No external dependencies or network calls. Execute from the repository root:
    python scripts/generate_seo.py
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
from html import escape
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

BASE = "https://username111213.github.io/research-navigator/"
NOT_PUBLISHED = {"", "unknown", "unconfirmed", "not_confirmed", "unverified", "not_verified", "false", "none", "pending"}
REJECTED = {"rejected", "invalid", "year_mismatch", "false_positive", "withdrawn", "canceled", "cancelled", "duplicate"}


def txt(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    return str(value).strip()


def valid_date(value: object) -> str:
    s = txt(value)
    try:
        date.fromisoformat(s)
        return s
    except (ValueError, TypeError):
        return ""


def nice_date(value: object) -> str:
    d = valid_date(value)
    return date.fromisoformat(d).strftime("%d.%m.%Y") if d else "Не указана"


def source_url(value: object) -> str:
    s = txt(value)
    p = urlparse(s)
    return s if p.scheme == "https" and p.netloc and not p.username and not p.password else ""


def clean_title(value: object) -> str:
    return re.sub(r"\s+", " ", txt(value))[:220]


def safe_id(value: object) -> str:
    # Stable conference identifier; never use external slugs as filesystem paths.
    s = txt(value).lower()
    s = re.sub(r"[^a-z0-9_-]", "-", s).strip("-_")[:90]
    return s


def accepted(conf: dict, today: date, include_past: bool) -> bool:
    cid = safe_id(conf.get("id"))
    name = clean_title(conf.get("name"))
    start = valid_date(conf.get("start_date"))
    src = source_url(conf.get("url"))
    if not cid or not name or not start or not src:
        return False
    if not include_past and valid_date(conf.get("end_date")) and date.fromisoformat(valid_date(conf.get("end_date"))) < today:
        return False
    if not include_past and not valid_date(conf.get("end_date")) and date.fromisoformat(start) < today:
        return False
    if str(date.fromisoformat(start).year) not in name and not re.search(r"(?:20\d{2})", name):
        # No year in title is acceptable; year mismatch checked below when year explicit.
        pass
    mentioned = set(re.findall(r"\b20\d{2}\b", name))
    if mentioned and str(date.fromisoformat(start).year) not in mentioned:
        return False
    statuses = [txt(conf.get(k)).lower() for k in ("review_status", "automatic_quality_status")]
    if any(x in REJECTED for x in statuses):
        return False
    if conf.get("exclude_from_recommendations") is True or conf.get("do_not_publish") is True:
        return False
    return True


def section_title(section: dict) -> str:
    return clean_title(section.get("title") or section.get("topic_title"))


def collect_topics(conf: dict, external: list[dict]) -> tuple[list[tuple[str, list[str]]], list[str]]:
    tracks = []
    seen = set()
    for track in conf.get("tracks") or []:
        if not isinstance(track, dict):
            continue
        heading = clean_title(track.get("title") or track.get("name"))
        items = []
        for topic in track.get("topics") or []:
            text = clean_title(topic.get("title") if isinstance(topic, dict) else topic)
            if text and text.casefold() not in seen:
                seen.add(text.casefold())
                items.append(text)
        if heading and items:
            tracks.append((heading, items))
    sections = []
    for row in (conf.get("sections") or []) + external:
        title = section_title(row) if isinstance(row, dict) else clean_title(row)
        if title and title.casefold() not in seen:
            seen.add(title.casefold())
            sections.append(title)
    return tracks, sections


def element(label: str, value: object) -> str:
    s = txt(value)
    return f'<dt>{escape(label)}</dt><dd>{escape(s) if s else "Не указано"}</dd>'


def render(conf: dict, sections: list[dict], base: str) -> str:
    name = clean_title(conf.get("name"))
    desc = txt(conf.get("description")) or txt(conf.get("topic"))
    desc = re.sub(r"\s+", " ", desc)[:290]
    id_ = safe_id(conf["id"])
    url = base + "conferences/" + id_ + "/"
    org = source_url(conf.get("url"))
    loc = ", ".join(v for v in [txt(conf.get("city")), txt(conf.get("country"))] if v)
    tracks, flat = collect_topics(conf, sections)
    topics_html = "".join(
        "<section class='topic'><h3>" + escape(group) + "</h3><ul>" + "".join("<li>" + escape(i) + "</li>" for i in items) + "</ul></section>"
        for group, items in tracks
    )
    if flat:
        topics_html += "<section class='topic'><h3>Тематические секции</h3><ul>" + "".join("<li>" + escape(i) + "</li>" for i in flat) + "</ul></section>"
    if not topics_html:
        topics_html = "<p>Подробные секции пока не извлечены из официального источника.</p>"
    lang = conf.get("event_languages") or []
    languages = ", ".join(map(txt, lang)) if isinstance(lang, list) else txt(lang)
    start = valid_date(conf.get("start_date"))
    end = valid_date(conf.get("end_date")) or start
    metadata = {
        "@context": "https://schema.org", "@type": "Event", "name": name,
        "startDate": start, "endDate": end,
        "url": url,
        "description": desc or name,
    }
    if loc and txt(conf.get("city")):
        metadata["location"] = {"@type": "Place", "name": loc}
    # Only documented event data. No claims about indexing or guaranteed acceptance.
    structured = json.dumps(metadata, ensure_ascii=False).replace("<", "\\u003c")
    meta_desc = (desc or f"Информация о конференции {name}: даты, тематические секции и официальный источник.")[:155]
    title = f"{name} — сроки, секции и условия | Research Navigator"
    notice = "Сведения автоматически собраны из опубликованных источников; сроки, тарифы и возможность публикации необходимо проверить у организатора."
    fee = "Не указана"
    if txt(conf.get("fee_status")).lower() in ("confirmed", "known", "paid") and conf.get("fee_amount") is not None:
        fee = f"{txt(conf.get('fee_amount'))} {txt(conf.get('fee_currency'))}".strip()
    return f'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><meta name="description" content="{escape(meta_desc, quote=True)}">
<link rel="canonical" href="{escape(url, quote=True)}"><meta name="robots" content="index,follow">
<meta property="og:type" content="article"><meta property="og:title" content="{escape(name, quote=True)}"><meta property="og:description" content="{escape(meta_desc, quote=True)}"><meta property="og:url" content="{escape(url, quote=True)}">
<script type="application/ld+json">{structured}</script>
<style>body{{margin:0;background:#f4f8fb;color:#153149;font:16px/1.65 system-ui,-apple-system,Segoe UI,sans-serif}}header{{background:#143d5c;color:white;padding:24px max(18px,calc((100% - 950px)/2))}}header a{{color:#d9f3ff}}main{{max-width:950px;margin:25px auto;padding:0 18px 48px}}article{{background:white;padding:clamp(18px,4vw,35px);border:1px solid #dbe5eb;border-radius:14px}}h1{{line-height:1.25;font-size:clamp(24px,4vw,34px)}}h2{{margin-top:30px}}h3{{font-size:18px}}dl{{display:grid;grid-template-columns:minmax(145px,230px) 1fr;gap:12px;border-top:1px solid #e2e9ee;padding-top:20px}}dt{{font-weight:650}}dd{{margin:0}}a{{color:#08678b;overflow-wrap:anywhere}}.warn{{background:#fff7e7;border:1px solid #ead8a9;padding:14px;border-radius:8px}}ul{{padding-left:23px}}@media(max-width:560px){{dl{{grid-template-columns:1fr;gap:3px}}dt{{margin-top:8px}}}}</style></head>
<body><header><a href="{escape(base, quote=True)}">Research Navigator</a> · <a href="{escape(base+'conferences/', quote=True)}">Каталог конференций</a></header>
<main><article><h1>{escape(name)}</h1>
<p>{escape(desc or txt(conf.get('topic')) or 'Описание необходимо уточнить у организатора.')}</p>
<dl>{element('Место проведения', loc)}{element('Начало конференции', nice_date(start))}{element('Окончание', nice_date(end))}{element('Прием материалов до', nice_date(conf.get('deadline')))}{element('Языки', languages)}{element('Стоимость участия', fee)}</dl>
<h2>Научные направления и тематики</h2>{topics_html}
<p class="warn"><strong>Важно.</strong> {escape(notice)}</p>
<p><a href="{escape(org, quote=True)}" rel="noopener noreferrer">Официальный источник конференции</a></p>
<p><a href="{escape(base, quote=True)}">Перейти к ИИ-подбору конференций</a></p>
</article></main></body></html>'''


def build(root: Path, base: str, include_past: bool, today: date) -> dict:
    raw = json.loads((root / "data/conferences.json").read_text(encoding="utf-8"))
    conferences = raw.get("conferences", raw) if isinstance(raw, dict) else raw
    section_file = root / "data/sections.json"
    sections_data = json.loads(section_file.read_text(encoding="utf-8")) if section_file.exists() else {}
    all_sections = sections_data.get("sections", []) if isinstance(sections_data, dict) else sections_data
    by_id = defaultdict(list)
    for s in all_sections:
        if isinstance(s, dict):
            by_id[txt(s.get("conference_id"))].append(s)
    if not conferences:
        raise ValueError("Каталог пуст: генерация остановлена для защиты существующих SEO-страниц")
    out = root / "conferences"
    out.mkdir(parents=True, exist_ok=True)
    seen = set()
    published = []
    for conf in conferences:
        if not isinstance(conf, dict) or not accepted(conf, today, include_past):
            continue
        id_ = safe_id(conf["id"])
        if id_ in seen:
            continue
        seen.add(id_)
        folder = out / id_
        folder.mkdir(parents=True, exist_ok=True)
        page = render(conf, by_id.get(txt(conf.get("id")), []), base)
        (folder / "index.html").write_text(page, encoding="utf-8")
        published.append({"id": id_, "title": clean_title(conf.get("name")), "url": base + "conferences/" + id_ + "/"})
    # Delete ONLY generated event directories with sentinel, never hand-written pages.
    for folder in out.iterdir():
        if folder.is_dir() and folder.name not in seen and (folder / ".generated-by-research-navigator").exists():
            shutil.rmtree(folder)
    for item in published:
        (out / item["id"] / ".generated-by-research-navigator").write_text("Generated automatically; do not edit.\n", encoding="utf-8")
    links = "".join(f'<li><a href="{escape(x["url"], quote=True)}">{escape(x["title"])}</a></li>' for x in sorted(published, key=lambda x: x["title"].casefold()))
    (out / "index.html").write_text('''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Научные конференции Центральной Азии и Кавказа — Research Navigator</title><meta name="description" content="Каталог научных конференций, сроков подачи и тематических направлений с первоисточниками."><link rel="canonical" href="'''+escape(base+'conferences/', quote=True)+'''"><style>body{font:16px/1.6 system-ui;margin:25px auto;max-width:960px;padding:0 20px;color:#153149;background:#f4f8fb}a{color:#08749b}li{margin:12px 0}</style></head><body><p><a href="'''+escape(base, quote=True)+'''">← Research Navigator</a></p><h1>Каталог научных конференций</h1><p>Ниже приведены конференции с известной датой проведения и ссылкой на источник. Проверяйте условия подачи на официальных сайтах.</p><ul>'''+links+'''</ul></body></html>''', encoding="utf-8")
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    sitemap = ET.Element(f"{{{ns}}}urlset")
    for url in [base, base + "conferences/"] + [x["url"] for x in published]:
        u = ET.SubElement(sitemap, f"{{{ns}}}url")
        ET.SubElement(u, f"{{{ns}}}loc").text = url
    ET.ElementTree(sitemap).write(root / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    return {"published":len(published), "skipped":len(conferences)-len(published),"urls":len(published)+2}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--base-url", default=BASE)
    p.add_argument("--include-past", action="store_true")
    p.add_argument("--today", help="ISO date, for testing")
    args = p.parse_args()
    base = args.base_url.rstrip("/") + "/"
    if not source_url(base):
        p.error("--base-url must be an absolute HTTPS URL")
    today = date.fromisoformat(args.today) if args.today else datetime.now(timezone.utc).date()
    print(json.dumps(build(Path(args.root), base, args.include_past, today), ensure_ascii=False))

if __name__ == "__main__":
    main()
