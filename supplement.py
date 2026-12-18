"""Reader explanations and selected vocabulary verified against the Kaikki upload."""
import re
from functools import lru_cache
from gloss_engine import PUNCT

BAPT = {
 'i': ('to be baptized','The ending -i gives the infinitive.'),
 'is': ('was / were baptized','The ending -is marks past tense. Use “was” or “were” according to the subject.'),
 'as': ('is / are baptized','The ending -as marks present tense.'),
 'os': ('will be baptized','The ending -os marks future tense.'),
 'us': ('would be baptized','The ending -us marks a condition.'),
 'u': ('be baptized','The ending -u expresses a command, wish or request.'),
}
NOTES={
 'ĉar':'Introduces a reason. “For” here means “because.”',
 'ĉiuj':'The plural of ĉiu (each). It can mean “all” or “everyone.”',
 'bapto':'The noun for baptism. Compare bapti (to baptize) and baptiĝi (to be baptized).',
 'bapti':'To baptize someone. Compare baptiĝi (to be baptized).',
 'baptis':'Past tense of bapti. The subject performed the baptism.',
 'baptadis':'The ending -ad- expresses an ongoing or repeated action. The ending -is marks past tense.',
}
KINDS={'present':'Present tense','past':'Past tense','future':'Future tense','conditional':'Conditional form','volitive':'Command, wish or request','proper name draft':'Name','noun object':'The ending -n marks the accusative, often the object of a verb.','noun plural':'Plural noun','adjective object':'Adjective with the accusative ending -n','adjective plural':'Plural adjective','active participle':'Active participle','passive participle':'Passive participle','possessive adjective':'Shows possession','question particle':'Introduces a question','reflexive pronoun':'Refers back to the subject'}
def select(raw,engine):
 w=raw.strip(PUNCT).lower()
 ending=w.removeprefix('baptiĝ')
 if w.startswith('baptiĝ') and ending in BAPT:
  return BAPT[ending][0],'Draft · baptism form'
 if w=='baptadis':return 'was / were baptizing','Draft · baptism form'
 return engine.choose(raw)

@lru_cache(None)
def explain(raw,g,status):
 w=raw.strip(PUNCT).lower()
 if status.startswith('Unresolved'):return 'No meaning is available yet.'
 if w.startswith('baptiĝ') and w[6:] in BAPT:
  return 'Baptiĝi means “to be baptized.” The subject receives baptism. '+BAPT[w[6:]][1]
 if w in NOTES:return NOTES[w]
 parts=status.split(' · ')
 notes=[KINDS.get(parts[1],'')] if len(parts)>1 else []
 m=re.search(r'ESPDIC \(([^)]+)\): (.*?)(?: · |$)',status)
 if m:
  base,definition=m.groups()
  if base.lower()!=w:notes.append('Base word — '+base)
  shown={x.strip().lower().removeprefix('to ') for x in g.split(' / ')}
  other=[x.strip() for x in re.split(r'[,;](?![^()]*\))',definition) if x.strip() and x.strip().lower().removeprefix('to ') not in shown]
  if other:notes.append('Dictionary meanings — '+', '.join(dict.fromkeys(other)))
 return '\n'.join(x for x in notes if x)
