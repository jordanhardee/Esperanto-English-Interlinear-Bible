import re,csv
from pathlib import Path
decisions={(r['reference'],r['form']):r for r in csv.DictReader((Path(__file__).parent/'inputs/eight.csv').open(encoding='utf8'))}
def revise(ref,w,g,n,why,key):
 if w.lower() in ("cidaro","cidaron"):
  note="A turban is a cloth head covering. The BSB uses “turban” and the ASV uses “mitre.”"
  if w.lower()=="cidaron":note+=" Base word — cidaro. The ending -n marks the accusative. After sur it can indicate movement onto something."
  return "turban",note,"corrected"
 if w.lower() in family and why not in ("different senses","check derivation"):
  return family[w.lower()], "Anointing with oil for a sacred purpose." if w.lower().startswith("sanktole") else "Suggested biblical sense.","corrected"
 if g=='—':
  r=decisions.get((ref,w.lower()))
  if r:return r['gloss'],r['note'],'added'
 r=decisions.get(('',w))
 if not r or why!=r['category']:return
 if why=='check derivation':
  m=re.fullmatch(re.escape(key.lower()[:-1])+r'(ant|int|ont|at|it|ot)([ao]j?n?|e)',w.lower()) if key.endswith('i') else None
  if w=='Markoto':n='A plant shoot used as a title, often translated “Branch.”'
  elif w.lower().startswith('arogant'):n='An adjective describing pride or presumption.'
  elif m:
   s,end=m.groups()
   kinds=dict(ant='active, ongoing',int='active, completed',ont='active, prospective',at='passive, ongoing',it='passive, completed',ot='passive, prospective')
   n=f'From {key}. The participle -{s}- is {kinds[s]}.'
   if 'j' in end:n+=' Plural.'
   if end.endswith('n'):n+=' Accusative.'
  else:
   suffix='in' if w.startswith('najbar') else 'et' if w.startswith('nebul') else 'eg'
   assert w.lower().startswith(key[:-1]+suffix)
   n=f'From {key}. The suffix -{suffix}- '+{'in':'indicates a female.','et':'indicates small size.','eg':'adds size or intensity.'}[suffix]
 else:
  n='\n'.join(x for x in n.splitlines() if ' · /' in x or x.startswith(('Plural','The -n','Past tense','Future tense','Present tense')))
  if w in ('Kvarto','Lino','Julio','Bartolomeo','Elizabeto','Aŭgusto'):n='Personal name.'
  if w.startswith('sanktole'):n='To anoint with oil for a sacred purpose.'
  if w=='negro':n='The ASV uses the word Ethiopian.'
 return r['gloss'],n or 'Suggested biblical sense.','corrected'

family=dict(disĵetis='scattered',disvolvis='unrolled / unfolded',sanktoleitaj='anointed',sanktoleita='anointed',sanktoleataj='being anointed',sanktoleado='anointing',sanktoleadon='anointing',kontraŭdiris='contradicted',kaŝita='hidden',kaŝiĝis='hid',kaŝintaj='having hidden',kaŝinte='having hidden',kaŝata='being hidden',batita='beaten / struck',batataj='being beaten',batate='being beaten',verŝita='poured out / shed',verŝitajn='poured out / shed',larmis='shed tears',ploris='wept / cried',erarigis='misled',erarigitaj='misled',elpelis='drove out',tradormis='slept through',elsendis='sent out',enterigis='buried',forkuris='fled',dissendis='sent out / distributed',demamigis='weaned',demamigita='weaned')
family.update(trompita='deceived',frapita='struck',frapataj='being struck',batis='beat / struck',trompataj='being deceived',kaŝis='hid',frapitaj='struck',frapata='being struck',frapis='struck / knocked',batinte='having struck',trompis='deceived',trompite='having been deceived')
