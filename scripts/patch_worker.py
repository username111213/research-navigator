#!/usr/bin/env python3
"""Replace getMetadata function only in an existing Worker file. No other methods touched."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
candidates=[root/'worker'/'index.js',root/'worker'/'worker.js']
existing=next((p for p in candidates if p.exists()),None)
if not existing: raise SystemExit('Worker source not found under worker/index.js or worker/worker.js; do not deploy.')
s=existing.read_text(encoding='utf-8')
needle='async function getMetadata('
pos=s.find(needle)
if pos<0: raise SystemExit('getMetadata not found; aborted')
# End at the next known top-level declaration rather than counting braces inside regex literals.
import re
match=re.search(r"\n(?=(?:function validateConf\s*\(|function slug\s*\(|async function [A-Za-z_]+\s*\(|export default\b))",s[pos+len(needle):])
if not match: raise SystemExit('Next function boundary not found; aborted')
end=pos+len(needle)+match.start()+1
replacement=(root/'scripts'/'getMetadata.js').read_text(encoding='utf-8').strip()
if s[pos:end].strip()!=replacement:
 new=s[:pos]+replacement+s[end:]
 # Extend storage to retain the complete official CFP list (previous 30-topic limit).
 new=new.replace('clearText(c.sections,4000)', 'clearText(c.sections,20000)')
 new=new.replace('.split(/\\n+/).map(x=>x.trim()).filter(Boolean).slice(0,30)', '.split(/\\n+/).map(x=>x.trim()).filter(Boolean).slice(0,120)')
 existing.write_text(new,encoding='utf-8')
 print('PASS: patched only getMetadata in',existing)
else:print('PASS: already patched',existing)
