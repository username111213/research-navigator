#!/usr/bin/env python3
"""Non-destructive v12.8 UI migration for the current Research Navigator source."""
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'app.js'
INDEX=ROOT/'index.html'
EXTRAS=ROOT/'admin-extras.js'
TAG='/* RN-v12.8 dynamic geography */'


def replace_exact_once(src, old, new, what):
    count=src.count(old)
    if count!=1:
        raise RuntimeError(f'{what}: expected one anchor, found {count}. No files have been modified.')
    return src.replace(old,new,1)


def process():
    app=APP.read_text(encoding='utf-8')
    html=INDEX.read_text(encoding='utf-8')
    extras=EXTRAS.read_text(encoding='utf-8') if EXTRAS.exists() else None
    newapp=app
    if TAG not in newapp:
        # Upgrade the existing country list; keep monitored countries as default group.
        p=re.compile(r'const countryDefs=(\[\[\'Казахстан\'.*?\]\]);')
        m=p.search(newapp)
        if not m:
            raise RuntimeError('Could not find current countryDefs declaration. No files changed.')
        newapp=newapp[:m.start()]+f"{TAG}\nlet countryDefs={m.group(1)};\nconst monitoredCountries=countryDefs.slice();"+newapp[m.end():]
        newapp=replace_exact_once(newapp, 'const alias={kazakhstan:', "if(['china','китай','prc','中国','кнр'].includes(val))return 'Китай';const alias={kazakhstan:", 'China aliases')
        newapp=replace_exact_once(newapp, "return alias[val]||'';", "return alias[val]||(String(s||'').trim()&&!['не указана','unknown','n/a','null'].includes(val)?String(s).trim():'');", 'Country fallback')
        newapp=replace_exact_once(newapp, "const el=$('countryOptions'), previous=selectedCountries(), first=el.children.length===0;", """const el=$('countryOptions'), previous=selectedCountries(), first=el.children.length===0;
// Find countries in published records, not only in the monitored regional list.
const found=new Set(state.conferences.map(countryOf).filter(c=>c&&c!=='Не указана'&&c!=='Россия'));
const extraCountries=[...found].filter(c=>!monitoredCountries.some(([name])=>name===c)).sort((a,b)=>a.localeCompare(b,'ru')).map(c=>[c,c==='Китай'?'cn':'']);
countryDefs=[...monitoredCountries,...extraCountries];
// Also synchronize the country selector in the AI search form.
const paper=$('paperCountry');
if(paper){const selected=paper.value;paper.replaceChildren(new Option('Все страны',''));for(const [name] of countryDefs)paper.append(new Option(name,name));paper.value=[...paper.options].some(o=>o.value===selected)?selected:'';}
""", 'Country filter refresh')
        # Add flags for known countries and an accessible globe fallback for unknown ones.
        old="const flag=document.createElement('img');flag.src=`assets/flags/${code}.svg`;flag.alt='';flag.className='country-flag';flag.width=24;flag.height=16;flag.loading='lazy';"
        new="""let flag;
if(code){flag=document.createElement('img');flag.src=`assets/flags/${code}.svg`;flag.alt='';flag.className='country-flag';flag.width=24;flag.height=16;flag.loading='lazy';}
else{flag=document.createElement('span');flag.textContent='🌐';flag.className='country-flag-fallback';flag.setAttribute('aria-hidden','true');}
"""
        if old in newapp:
            newapp=replace_exact_once(newapp,old,new,'Flags in geography filter')
        else:
            # Older code used an emoji and no img. Do not patch it silently.
            if "const span=document.createElement('span');span.textContent=`${flag} " in newapp:
                raise RuntimeError('Old emoji-based app.js detected; apply the v12.8 update to the live app.js version.')
            raise RuntimeError('Unknown flag rendering block; no files changed.')
        newapp=replace_exact_once(newapp,"selected.size===countryDefs.length?'Все 7 стран'", "selected.size===countryDefs.length?`Все ${countryDefs.length} стран`", 'Dynamic count label')
        # Mark each theme's tracked or manually added country using the same filter.
        if 'function countryOf(c)' not in newapp:raise RuntimeError('Country detection missing after patch')
    newhtml=html
    newhtml=newhtml.replace('Все 7 стран</option>','Все страны</option>')
    if 'ui-refresh.css' not in newhtml:
        newhtml=replace_exact_once(newhtml,'</head>','<link rel="stylesheet" href="ui-refresh.css?v=12.8.0">\n</head>','Theme stylesheet link')
    # CSS styles existing nav, and rewritten nav JS places it above the tabs.
    if 'admin-links.js?v=12.3' in newhtml:
        newhtml=newhtml.replace('admin-links.js?v=12.3','admin-links.js?v=12.8.0')
    if 'app.js?v=' in newhtml:
        newhtml=re.sub(r'app\.js\?v=[\w.\-]+','app.js?v=12.8.0',newhtml)
    newextras=extras
    if extras is not None and "const others=entries.filter(c=>c.discovery==='admin'" in extras:
        newextras=re.sub(r"const others=entries\.filter\(c=>c\.discovery==='admin'[^;]+;", "const others=[]; // All countries now appear in the ordinary catalog with the same filters.", extras,count=1)
        if newextras==extras:raise RuntimeError('Could not disable former duplicate extra-country block')
    # Write only after all checks succeed.
    if newapp!=app:APP.write_text(newapp,encoding='utf-8')
    if newhtml!=html:INDEX.write_text(newhtml,encoding='utf-8')
    if newextras is not None and newextras!=extras:EXTRAS.write_text(newextras,encoding='utf-8')
    print('UI v12.8: patched app.js/index.html and removed extra country duplicate, without changing catalog JSON.')

if __name__=='__main__':process()
