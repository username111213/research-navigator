#!/usr/bin/env python3
"""Fail the workflow if catalog IDs, dates, or section relations are corrupted."""
import json,sys,re
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'data'
c=json.loads((root/'conferences.json').read_text(encoding='utf-8'))
s=json.loads((root/'sections.json').read_text(encoding='utf-8'))
rows=c.get('conferences',[]); ids=[r.get('id') for r in rows]; problems=[]
if not rows:problems.append('No conferences')
if len(ids)!=len(set(ids)):problems.append('Duplicate conference IDs')
for r in rows:
 for fld in ('deadline','start_date','end_date'):
  v=r.get(fld)
  if v is not None and not re.fullmatch(r'20\d\d-\d\d-\d\d',str(v)):problems.append(f"Invalid {fld} on {r.get('id')}")
sec=s.get('sections',[])
for x in sec:
 if x.get('conference_id') not in ids:problems.append('Orphan section: '+str(x.get('id')))
if len({r.get('id') for r in sec})!=len(sec):problems.append('Duplicate section IDs')
print('Validating',len(rows),'conferences and',len(sec),'sections')
if problems:
 print('\n'.join(problems));sys.exit(1)
print('Catalog and section references OK')
