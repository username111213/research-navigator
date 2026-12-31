#!/usr/bin/env python3
"""Write authoritative set of available canonical conference pages (no guesses)."""
from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
ids=sorted(p.parent.name for p in (root/'conferences').glob('*/index.html') if (p.parent/'.generated-by-research-navigator').exists())
(root/'seo-pages.json').write_text(json.dumps(ids,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'Indexed {len(ids)} generated conference pages for internal linking')
