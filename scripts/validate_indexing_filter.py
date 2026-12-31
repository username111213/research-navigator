#!/usr/bin/env python3
"""Fail the deployment when the actual catalog filter is not the approved six-option UI."""
from pathlib import Path
import re
import sys

p = Path(sys.argv[1] if len(sys.argv)>1 else 'app.js')
s = p.read_text(encoding='utf-8')
start = s.find('function fillIndexingOptions(){')
end = s.find('function renderCatalog(){', start)
if start < 0 or end < 0:
    raise SystemExit('FAIL: fillIndexingOptions not found')
block = s[start:end]
expected = [
 ('', 'Любая'), ('scopus', 'Scopus — все варианты'),
 ('scopus_confirmed', 'Scopus — подтверждено'),
 ('wos', 'Web of Science — все варианты'),
 ('wos_confirmed', 'Web of Science — подтверждено'),
 ('kkson', 'КОКНВО'),
]
actual = re.findall(r"\[\s*'([^']*)'\s*,\s*'([^']*)'\s*\]", block)
if actual != expected:
    raise SystemExit(f'FAIL: filter options are not the six approved options: {actual!r}')
if s.count('function fillIndexingOptions(){') != 1:
    raise SystemExit('FAIL: multiple definitions of fillIndexingOptions')
if 'function indexingSignals(c,db){' not in s or 'function matchesIndexing(c,value){' not in s:
    raise SystemExit('FAIL: improved Scopus/WoS matching missing')
if 'matchesIndexing(c,index)' not in s:
    raise SystemExit('FAIL: catalog does not call new matching function')
print('PASS: exactly six options; fixed indexing matching is active')
for v,l in actual:
    print(f'  {v or "(all)"}: {l}')
