import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from audit_indexing import classify,evidence_from_page,merge_record,best_kind
class AuditTests(unittest.TestCase):
 def test_organizer_claim(self):
  self.assertEqual(classify('Accepted papers will be indexed by Scopus.', 'scopus', 2027),'organizer_claim')
 def test_wos_submitted(self):
  self.assertEqual(classify('Submitted to be reviewed by Web of Science CPCI.', 'wos', 2027),'submitted')
 def test_partner(self):
  self.assertEqual(classify('Selected extended papers will be recommended for Scopus indexed partner journals.', 'scopus', 2027),'partner_journal')
 def test_past(self):
  self.assertEqual(classify('2024 proceedings indexed by Scopus.', 'scopus', 2027),'historical_claim')
 def test_no_false_claim(self):
  self.assertIsNone(classify('Scopus indexing not guaranteed.', 'scopus',2027))
 def test_mixed_scopus_and_wos(self):
  statement='Accepted papers will be published in ACM Conference Proceedings, indexed by Ei Compendex and Scopus and submitted to be reviewed by Web of Science CPCI.'
  self.assertEqual(classify(statement,'scopus',2027),'organizer_claim')
  self.assertEqual(classify(statement,'wos',2027),'submitted')
 def test_page_link(self):
  s='<html><body><main><p>Accepted papers will be indexed by Scopus.</p><a href="/proceedings.html">Proceedings</a></main></body></html>'
  ev,links=evidence_from_page('https://www.iccde.org/',s,2027)
  self.assertEqual(best_kind(ev,'scopus'),'claimed');self.assertIn('https://www.iccde.org/proceedings.html',links)
 def test_preserve_confirmed(self):
  c={'id':'x','indexing':['scopus'],'indexing_status':'confirmed','review_status':'verified','indexing_note':'Verified','custom':42}
  new=[{'database':'wos','evidence_type':'organizer_claim','source_url':'https://example.com/','excerpt':'indexed by WoS','observed_at':'now'}]
  d,_=merge_record(c,new,True)
  self.assertEqual(d['indexing_status'],'confirmed');self.assertEqual(d['indexing_note'],'Verified');self.assertEqual(d['custom'],42)
  self.assertEqual(c['indexing'],['scopus'])
if __name__=='__main__':unittest.main()
