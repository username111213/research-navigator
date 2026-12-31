#!/usr/bin/env python3
"""Idempotent, narrowly scoped filter repair for Research Navigator v12.9."""
from pathlib import Path
import re
import sys

p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('app.js')
s = p.read_text(encoding='utf-8')
start = s.find('function indexingSignals(c,db){')
if start < 0:
    start = s.find('function indexingKind(c,db){')
end = s.find('function indexingEvidenceHTML(c){', start)
if start < 0 or end < 0 or start >= end:
    raise SystemExit('Expected v12.9 indexingKind / indexingEvidenceHTML anchors not found. No changes made.')
replacement = '''function indexingSignals(c,db){
  // RN-v12.9.1: existing indexing evidence takes priority over inferred publication routes.
  const asserted = Array.isArray(c.indexing) && c.indexing.includes(db);
  const route = String((c.publication_routes||{})[db] || 'unknown');
  const evidence = (Array.isArray(c.indexing_evidence)?c.indexing_evidence:[])
    .filter(e => e && String(e.database||'').toLowerCase()===db);
  const meaningful = new Set(['confirmed','claimed','historical_only','partner_journal','submitted']);
  const fromEvidence = evidence.some(e=>meaningful.has(String(e.evidence_type||'').toLowerCase()) ||
    ['organizer_claim','historical_claim'].includes(String(e.evidence_type||'').toLowerCase()));
  return {asserted, route, fromEvidence};
}
function indexingKind(c,db){
  const x=indexingSignals(c,db);
  // Only explicit independent verification of the specific edition may be called confirmed.
  if(x.asserted && c.indexing_status==='confirmed')return 'confirmed';
  if(x.asserted)return 'claimed';
  if(['confirmed','claimed','historical_only','partner_journal','submitted'].includes(x.route))
    return x.route==='confirmed'?'claimed':x.route;
  return x.fromEvidence?'claimed':'unknown';
}
function matchesIndexing(c,value){
  if(!value)return true;
  if(value==='scopus'||value==='wos'){
    const x=indexingSignals(c,value);
    return x.asserted || x.fromEvidence || ['confirmed','claimed','historical_only','partner_journal','submitted'].includes(x.route);
  }
  if(value==='scopus_confirmed'||value==='wos_confirmed'){
    const db=value.split('_')[0];
    return Array.isArray(c.indexing) && c.indexing.includes(db) && c.indexing_status==='confirmed';
  }
  // Preserve legacy/other database selections if present.
  return Array.isArray(c.indexing) && c.indexing.includes(value);
}
'''
s = s[:start] + replacement + s[end:]
start = s.find('function fillIndexingOptions(){')
end = s.find('function renderCatalog(){', start)
if start < 0 or end < 0 or start >= end:
    raise SystemExit('Expected v12.9 fillIndexingOptions / renderCatalog anchors not found. No changes made.')
replacement = '''function fillIndexingOptions(){
  const sel=$('catalogIndex');if(!sel)return;
  const opts=[
    ['', 'Любая'],
    ['scopus','Scopus — все варианты'],
    ['scopus_confirmed','Scopus — подтверждено'],
    ['wos','Web of Science — все варианты'],
    ['wos_confirmed','Web of Science — подтверждено'],
    ['kkson','КОКНВО']
  ];
  const prev=sel.value;
  sel.replaceChildren(...opts.map(([v,l])=>new Option(l,v)));
  sel.value=opts.some(([v])=>v===prev)?prev:'';
  sel.dataset.rn129='1';
  let hint=document.getElementById('rn-index-filter-hint');
  if(!hint){hint=document.createElement('small');hint.id='rn-index-filter-hint';
    hint.style.cssText='display:block;margin-top:5px;color:#586b7c;font-size:.76rem;line-height:1.35';
    sel.closest('label')?.append(hint);}
  hint.textContent='«Все варианты» включает заявления организатора, прошлые выпуски и партнерские журналы; это не гарантия индексации текущего сборника.';
}
'''
s = s[:start] + replacement + s[end:]
# Prevent previous cached filter options from being mistaken for the new UI.
if 'RN-v12.9.1' not in s:
    raise SystemExit('Patch marker missing')
p.write_text(s, encoding='utf-8')
print('Updated', p, 'bytes', len(s.encode('utf-8')))
