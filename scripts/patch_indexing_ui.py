#!/usr/bin/env python3
"""Patch live UI in-place, avoiding replacement by an old app.js snapshot."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'app.js'; HTML=ROOT/'index.html'
MARK='/* RN-v12.9 evidence status filtering */'

def patch(app,html):
    if MARK in app:return app,html
    anchor='function renderCatalog(){'
    if app.count(anchor)!=1:raise RuntimeError('renderCatalog signature changed; inspect manually. No files written.')
    helper=r'''/* RN-v12.9 evidence status filtering */
function indexingKind(c,db){
 if(c.indexing_status==='confirmed' && (c.indexing||[]).includes(db))return 'confirmed';
 const route=(c.publication_routes||{})[db];
 if(route && route!=='unknown')return route;
 if((c.indexing||[]).includes(db))return c.indexing_status==='confirmed'?'confirmed':'claimed';
 return 'unknown';
}
function matchesIndexing(c,value){
 if(!value)return true;
 if(value==='scopus'||value==='wos')return ['confirmed','claimed'].includes(indexingKind(c,value));
 const m=/^(scopus|wos)_(confirmed|claimed|historical_only|partner_journal|submitted)$/.exec(value);
 if(m)return indexingKind(c,m[1])===m[2] || (m[2]==='confirmed' && c.indexing_status==='confirmed' && (c.indexing||[]).includes(m[1]));
 return (c.indexing||[]).includes(value);
}
function indexingEvidenceHTML(c){
 const items=(c.indexing_evidence||[]).filter(e=>e&&e.source_url&&/^https:\/\//.test(e.source_url));
 if(!items.length)return '';
 const labels={organizer_claim:'Заявление организатора',historical_claim:'Прошлые выпуски (заявлено)',submitted:'Подано на рассмотрение',partner_journal:'Партнерский журнал'};
 const links=items.slice(0,5).map(e=>`<li><strong>${esc((e.database||'').toUpperCase())}:</strong> ${esc(labels[e.evidence_type]||e.evidence_type||'Источник')} — <a href="${esc(e.source_url)}" target="_blank" rel="noopener noreferrer">доказательство ↗</a><small> ${esc((e.excerpt||'').slice(0,180))}</small></li>`).join('');
 return `<details class="rn-indexing-evidence"><summary>Публикация и индексация · источники (${items.length})</summary><ul>${links}</ul><p class="hint">Сведения с сайта организатора не подтверждают включение конкретного выпуска в Scopus или Web of Science.</p></details>`;
}
function fillIndexingOptions(){
 const sel=$('catalogIndex');if(!sel||sel.dataset.rn129)return;
 const opts=[['scopus','Scopus — заявлено или подтверждено'],['scopus_confirmed','Scopus — подтверждено'],['scopus_claimed','Scopus — заявлено'],['scopus_historical_only','Scopus — прежние выпуски'],['scopus_partner_journal','Scopus — партнерские журналы'],['wos','Web of Science — заявлено или подтверждено'],['wos_confirmed','WoS — подтверждено'],['wos_claimed','WoS — заявлено'],['wos_submitted','WoS — подано на рассмотрение'],['wos_partner_journal','WoS — партнерские журналы']];
 const previous=sel.value;sel.replaceChildren(new Option('Любая',''));
 for(const [value,label] of opts)sel.append(new Option(label,value));
 sel.value=[...sel.options].some(o=>o.value===previous)?previous:'';sel.dataset.rn129='1';
}
'''
    app=app.replace(anchor,helper+'\n'+anchor,1)
    old="(!index||(c.indexing||[]).includes(index))"
    if app.count(old)!=1:raise RuntimeError('Index filter changed; no files written.')
    app=app.replace(old,'matchesIndexing(c,index)',1)
    start=app.find('function createCard(c){');end=app.find('function showTab(',start)
    if start<0 or end<0:raise RuntimeError('createCard bounds not found')
    segment=app[start:end]
    find="node.querySelector('.star').addEventListener('click',()=>favorite(c.id));return node;"
    if segment.count(find)!=1:raise RuntimeError('createCard footer changed; no files written')
    segment=segment.replace(find,"node.querySelector('.star').addEventListener('click',()=>favorite(c.id));node.insertAdjacentHTML('beforeend',indexingEvidenceHTML(c));return node;",1)
    app=app[:start]+segment+app[end:]
    # Only inject after catalogue dataset is loaded, so options are always up to date.
    match='fillAreas();fillCities();'
    if app.count(match)!=1:raise RuntimeError('load initialization changed')
    app=app.replace(match,'fillAreas();fillCities();fillIndexingOptions();',1)
    if 'indexing-evidence.css' not in html:
        if '</head>' not in html:raise RuntimeError('Missing </head>')
        html=html.replace('</head>','<link rel="stylesheet" href="indexing-evidence.css?v=12.9.0">\n</head>',1)
    return app,html

def main():
    app=APP.read_text(encoding='utf-8');html=HTML.read_text(encoding='utf-8')
    updated_app,updated_html=patch(app,html)
    if updated_app!=app:APP.write_text(updated_app,encoding='utf-8')
    if updated_html!=html:HTML.write_text(updated_html,encoding='utf-8')
    print('Indexing evidence UI updated (idempotent).')
if __name__=='__main__':main()
