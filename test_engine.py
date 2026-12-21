"""Targeted lexical-policy checks and full-corpus integrity; not an accuracy estimate."""
import json,pathlib,unittest,inspect,collections
from gloss_engine import Engine,PUNCT,morph
P=pathlib.Path(__file__).resolve().parent
ns={'__file__':str(P/'baseline_reader.py')};exec((P/'baseline_reader.py').read_text().split('pilot=')[0],ns)
E=Engine(ns['lex'],ns['manual']); D=json.JSONDecoder().raw_decode((P/'index.html').read_text().split('const DATA=',1)[1])[0]
D['verses']=[v for v in D['verses'] if not v.get('ap')]  # the Apocrypha is checked by test_apocrypha.py
from linguistic import context
from enrichment import names
from gloss_engine import PUNCT
class Tests(unittest.TestCase):
 def test_lexical_examples(self):
  for word,expected in {'kreis':'created / made / produced','feliĉaj':'happy / fortunate / lucky','fidi':'to trust / to have faith in','vojo':'way / road / path','karno':'flesh / meat','ĉielon':'heaven / sky','teron':'earth / land / soil','nomis':'named / called','kolektiĝojn':'gatherings / assemblies','senforma':'formless / shapeless','Tago':'day','Eternulo':'Eternal One','enblovis':'blew into','naskiĝis':'was born','pacigantoj':'peacemakers','robojn':'robes / gowns','foririgis':'sent away','mortigu':'kill / slay'}.items():
   with self.subTest(word=word):self.assertEqual(E.choose(word)[0],expected)
 def test_no_context_input(self):
  self.assertEqual(list(inspect.signature(E.choose).parameters),['raw'])
  self.assertNotIn('engine.context', (P/'reader.py').read_text())
  self.assertNotIn('pilot=', (P/'reader.py').read_text())
 def test_source_and_stability(self):
  seen={};n=0
  self.assertEqual([v['ref'] for v in D['verses']],list(ns['eo']))
  for v in D['verses']:
   r=v['ref'];self.assertEqual(v['text'],ns['eo'][r]);self.assertEqual(v['asv'],ns['en'][r]);self.assertEqual(len(v['g']),len(v['text'].split()))
   for w,g in zip(v['text'].split(),v['g']):
    self.assertTrue(0<=g<len(D['entries']));key=(w,context(r,w.strip(PUNCT)),names.get((r,w.strip(PUNCT))));self.assertEqual(seen.setdefault(key,g),g);n+=1
  self.assertEqual(n,685739);self.assertEqual(sum(not v['asv'] for v in D['verses']),16)
 def test_dictionary_details(self):
  g,s=E.choose('kreis');self.assertIn('ESPDIC (krei):',s);self.assertIn('to compose',s);self.assertTrue(s.startswith('Multiple senses'));self.assertNotIn('?',g)
  self.assertEqual(E.choose('zzznekonatazzz')[0],'—')
 def test_inflections(self):
  for base,kind,expected in [('to create','past','created'),('to blow','past','blew'),('to give','passive participle','given'),('to forgive','past','forgave'),('to call','future','will call'),('child','noun plural','children'),('to love','conditional','would love')]:
   with self.subTest(base=base,kind=kind):self.assertEqual(morph(base,kind),expected)
if __name__=='__main__':unittest.main(verbosity=2)
