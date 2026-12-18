"""Build the static website files."""
from pathlib import Path
import sys,subprocess,zipfile,io
p=Path(__file__).resolve().parent
parts=sorted((p/'data').glob('inputs.zip.part*'))
if not (p/'inputs/epo_vpl.txt').exists():
 if not parts:raise SystemExit('Missing source input archive parts')
 with zipfile.ZipFile(io.BytesIO(b''.join(x.read_bytes() for x in parts))) as z:z.extractall(p)
def run(*args):subprocess.run([sys.executable,*args],cwd=p,check=True)
from web_layer import read_source
read_source()
run('upgrade.py');run('reader.py');run('pack.py')
print('Built Biblio-By-Verse.zip. Extract its contents to a static web host.')
