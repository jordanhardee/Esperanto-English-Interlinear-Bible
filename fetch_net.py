import json,urllib.parse,urllib.request,time,pathlib,concurrent.futures,sys
import re
source=pathlib.Path('reader.py').read_text()
books=re.search(r'^books="([^"]+)"',source,re.M)[1].split()
names=re.search(r'^names="([^"]+)"',source,re.M)[1].split('|')
D={'names':dict(zip(books,names)), 'verses':[{'ref':' '.join(x.split(' ')[:2])} for x in pathlib.Path('inputs/epo_vpl.txt').read_text(encoding='utf-8-sig').splitlines()]}
folder=pathlib.Path(sys.argv[1])
folder.mkdir(exist_ok=True)
def fetch(item):
 code,name=item
 end=max(int(v['ref'].split()[1].split(':')[0]) for v in D['verses'] if v['ref'].startswith(code+' '))
 p=folder/(code+'.json')
 if p.exists():return
 for suf in ['&type=json&formatting=plain','&type=json']:
  try:
   url='https://labs.bible.org/api/?passage='+urllib.parse.quote(name+(' 1-'+str(end) if end>1 else ' 1'))+suf
   a=json.loads(urllib.request.urlopen(url,timeout=24).read())
   assert a and int(a[-1]['chapter'])==end
   p.write_text(json.dumps(a,ensure_ascii=False))
   return
  except Exception as e:err=str(e)
 print(name,err,flush=True)
with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(fetch,D['names'].items()))

if len(list(folder.glob('*.json')))!=66:raise SystemExit('NET download incomplete; rerun to resume')
