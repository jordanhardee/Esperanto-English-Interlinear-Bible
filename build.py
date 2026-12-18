"""Build the website and desktop assets locally, without a server."""
from pathlib import Path
import sys,subprocess,zipfile,io
p=Path(__file__).resolve().parent
parts=sorted((p/'data').glob('inputs.zip.part*'))
if not (p/'inputs/epo_vpl.txt').exists():
 if not parts:raise SystemExit('Missing source input archive parts')
 with zipfile.ZipFile(io.BytesIO(b''.join(x.read_bytes() for x in parts))) as z:z.extractall(p)
def run(*args):subprocess.run([sys.executable,*args],cwd=p,check=True)
if len(list((p/'net-source').glob('*.json')))!=66:run('fetch_net.py','net-source')
run('upgrade.py');run('reader.py');run('pack.py')
with zipfile.ZipFile(p/'Biblio-By-Verse.zip') as z:z.extractall(p/'desktop/site')
print('Built Biblio-By-Verse.zip and desktop/site.')
