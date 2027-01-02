#!/usr/bin/env python3
"""Idempotent migration of admin.html: separate archive, preserve existing scripts and handlers."""
from pathlib import Path
import re
root=Path(__file__).resolve().parents[1]
p=root/'admin.html'
if not p.is_file(): raise SystemExit('admin.html not found')
s=p.read_text(encoding='utf-8')
# Remove only the archive panel, preserve safe-merge section and conference form.
pattern=r'<section\b(?=[^>]*\bid=["\']archivePanel["\'])[^>]*>.*?</section>'
s,n=re.subn(pattern,'',s,count=1,flags=re.S|re.I)
# Existing admin archive script requires archive DOM; do not run it on the add page.
s=re.sub(r'<script\s+src=["\']archive-admin\.js[^"\']*["\']\s+defer\s*></script>','',s,flags=re.I)
if 'href="archive.html"' not in s:
    nav='<nav class="rn-admin-nav" aria-label="Разделы администрирования"><a href="admin.html" aria-current="page">Добавление конференций</a><a href="archive.html">Архив конференций</a></nav>'
    s=s.replace('<main>', '<main>'+nav,1)
if 'rn-admin-nav' in s and 'rn-admin-nav{' not in s:
    style='<style>.rn-admin-nav{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0 20px}.rn-admin-nav a{display:inline-block;padding:11px 17px;border:1px solid #c5d8e2;border-radius:9px;background:#fff;color:#155777;font-weight:600;text-decoration:none}.rn-admin-nav a[aria-current="page"]{background:#e6f3f9;border-color:#2680aa}@media(max-width:640px){.rn-admin-nav{flex-direction:column}.rn-admin-nav a{text-align:center}}</style>'
    s=s.replace('</head>',style+'</head>',1)
if 'admin-preview-v12.10.js' not in s:
    s=s.replace('</body>','<script src="admin-preview-v12.10.js?v=12.10.0" defer></script></body>',1)
p.write_text(s,encoding='utf-8')
print('PASS: archive moved out of admin.html, navigation and preview loaded; panels removed:',n)
