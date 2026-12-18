"""Reviewed decisions for the fixed Bible corpus. No parallel text at lookup time."""
import csv
from pathlib import Path

with (Path(__file__).parent/'inputs/reviewed.csv').open(encoding='utf8') as f:
    rows=list(csv.DictReader(f))
vocab={r['form']:(r['meaning'],r['note'],r['method']) for r in rows}
assert len(vocab)==len(rows)

james=set('MAT4:21 MAT17:1 MAR1:19 MAR3:17 MAR3:18 MAR9:2 MAR14:33 LUK5:10 LUK6:14 LUK6:15 LUK9:28 ACT12:2 ACT12:17'.split())
hanoch={'GEN 25:4','GEN 46:9','EXO 6:14','NUM 26:5','1CH 1:33','1CH 5:3'}
def context(ref,w):
    if ref in ('MAT 27:46','MAR 15:34') and w in ('Eli','Eloi','lama','sabaĥtani'):
        return {'Eli':'my God','Eloi':'my God','lama':'why','sabaĥtani':'have you forsaken me'}[w],'Part of the quotation translated in this verse as “Mia Dio, mia Dio, kial Vi forlasis min?”'
    if w=='Sela':
        if ref.startswith(('PSA ','HAB ')):return 'Selah','A marker in biblical poetry. Its exact meaning is uncertain.'
        if ref in ('JDG 1:36','ISA 16:1','ISA 42:11'):return 'Sela','A place name in this passage.'
    if w=='Ĥanoĥ' and ref in hanoch:return 'Hanoch','In this genealogy English uses Hanoch. Elsewhere Ĥanoĥ can represent Enoch.'
    if w=='Babel' and ref in ('GEN 10:10','GEN 11:9'):return 'Babel','The city called Babel in Genesis.'
    if w=='Babelon':return 'Babylon','Accusative of Babel. Here the English name is Babylon.'
    if w=='Judas':return ('Jude' if ref=='JUD 1:1' else 'Judas'),'English form of the personal name here.'
    if (w=="Jakobo" and ref.split()[0] in ("MAT","MAR","LUK","ACT","1CO","GAL","JAM","JUD")) or (w=='Jakobon' and ref.replace(' ','') in james):
        return 'James','English uses James here. Jakobon can represent either James or Jacob in the accusative.'
    if w=='Eli' and ref=='LUK 3:23':return 'Heli','Personal name in the genealogy of Jesus.'
    if w=='Elon':return 'Elon','The n belongs to this biblical name.'
    if w=='forigo' and ref in ('ACT 2:38','ISA 27:9'):return 'removal','Forigi means to remove. Here the expression refers to taking sin away.'
    if w=='konkludas' and ref=='ROM 3:28':return 'conclude','From konkludi, to draw a conclusion. The ending -as marks present tense.'
    if w=='baptado':return 'baptism','From bapti, to baptize. Here -ado refers to the activity of baptizing.'
    if w=='praviĝas':return 'is / are justified','From praviĝi, to be justified. The ending -as marks present tense.'
    if w=='Plejpotenca':return 'Almighty','Plej means most and potenca means powerful. Here this is a divine title.'
    if w in ('Plejalta','Plejaltan'):return 'Most High','Plej means most and alta means high.'+(' The final -n marks the accusative.' if w.endswith('n') else '')
    if w=='laŭparte' and ref in ('1CO 13:9','1CO 13:12'):
        return 'in part','Here knowledge or prophecy is incomplete. Parto means part.'
    if w=='vantiĝis' and ref=='ROM 4:14':
        return 'was made void','Here the subject is a promise that would lose its force.'
    if w=='senfruktulino' and ref in ('PSA 113:9','ISA 54:1','GAL 4:27'):
        return 'barren woman','Here senfrukta refers to being unable to bear children.'
