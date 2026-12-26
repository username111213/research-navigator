#!/usr/bin/env python3
"""Validate all normalized output relationships."""
import json
from pathlib import Path
from normalize_catalog import validate
D=Path(__file__).resolve().parents[1]/'data'/'normalized'
TABLES=['countries','conferences','tracks','topics','sections','sources','conference_sources','fees','deadlines']
tables={n:json.loads((D/(n+'.json')).read_text(encoding='utf-8'))['items'] for n in TABLES}
validate(tables)
print('Validated normalized catalog:',', '.join(f'{k}={len(v)}' for k,v in tables.items()))
