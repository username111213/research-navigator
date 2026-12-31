#!/usr/bin/env python3
"""Minimal, idempotent frontend patch. Does not modify any catalog data."""
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
app_path=root/'app.js'
html_path=root/'index.html'
app=app_path.read_text(encoding='utf-8')
helper="const canonicalConfUrl=c=>{const id=String(c.id||'').trim();return /^[-_a-z0-9]+$/i.test(id)?`https://username111213.github.io/research-navigator/conferences/${id.toLowerCase()}/`:null;};\n"
# Keep existing external official site link in card footer; only change title link.
needle='href="${esc(url)}">${esc(c.name||\'Без названия\')}</a>'
replacement='href="${esc(canonicalConfUrl(c)||url)}">${esc(c.name||\'Без названия\')}</a>'
if 'const canonicalConfUrl=' not in app:
    where='const safeUrl=url=>'
    if where not in app:sys.exit('Не найдена ожидаемая функция safeUrl в app.js; остановлено без изменений')
    app=app.replace(where,helper+where,1)
if needle in app:app=app.replace(needle,replacement,1)
elif replacement not in app:sys.exit('Не найден шаблон ссылки названия конференции; остановлено без изменений')
# A conference may have no SEO page (e.g. unverified year). In that case we MUST NOT lead to 404.
# Leave title pointing to the official page when a generated SEO page is absent.
# The reference file conferences/<id>/index.html is created before this patch during workflow.
# For not-yet-generated records, safe fallback is the official URL.
app=app.replace('const canonicalConfUrl=c=>{const id=String(c.id||\'\').trim();return /^[-_a-z0-9]+$/i.test(id)?`https://username111213.github.io/research-navigator/conferences/${id.toLowerCase()}/`:null;};',
"const canonicalConfUrl=c=>{const id=String(c.id||'').trim();return /^[-_a-z0-9]+$/i.test(id)&&seoPageIds.has(id.toLowerCase())?`https://username111213.github.io/research-navigator/conferences/${id.toLowerCase()}/`:null;};")
# Dynamic link availability list authored by current SEO generator; fetched as ordinary static JSON.
if 'const seoPageIds=' not in app:
    app=app.replace('const canonicalConfUrl=',"const seoPageIds=new Set();fetch('seo-pages.json',{cache:'no-store'}).then(r=>r.ok?r.json():[]).then(ids=>{if(Array.isArray(ids)){ids.forEach(id=>seoPageIds.add(String(id)));if(typeof renderCatalog==='function')renderCatalog();}}).catch(()=>{});\nconst canonicalConfUrl=",1)
app_path.write_text(app,encoding='utf-8')
html=html_path.read_text(encoding='utf-8')
canonical='<link rel="canonical" href="https://username111213.github.io/research-navigator/">'
if '<link rel="canonical"' not in html:
    if '</head>' not in html:sys.exit('index.html без </head>')
    html=html.replace('</head>',canonical+'\n</head>',1)
html_path.write_text(html,encoding='utf-8')
print('Главная canonical и внутренние ссылки из карточек обновлены.')
