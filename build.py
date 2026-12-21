"""Build the static website files."""
from pathlib import Path
import sys,subprocess,zipfile,io
p=Path(__file__).resolve().parent
parts=sorted((p/'data').glob('inputs.zip.part*'))
if not (p/'inputs/epo_vpl.txt').exists():
 if not parts:raise SystemExit('Missing source input archive parts')
 with zipfile.ZipFile(io.BytesIO(b''.join(x.read_bytes() for x in parts))) as z:z.extractall(p)
def run(*args):subprocess.run([sys.executable,*args],cwd=p,check=True)
# Fetch GitHub's published corner ribbon once, then include the local PNG in the ZIP.
from deploy_about import RIBBON_NAME, RIBBON_URL, validate_ribbon
ribbon = p / RIBBON_NAME
if not ribbon.exists():
 from urllib.request import urlopen
 with urlopen(RIBBON_URL, timeout=30) as response:
  ribbon.write_bytes(validate_ribbon(response.read(1000000)))
else:
 validate_ribbon(ribbon.read_bytes())
from web_layer import read_source
read_source()
import kjv_layer
kjv_layer.read_source()
run('upgrade.py');run('reader.py');run('pack.py')
print('Built Biblio-By-Verse.zip. Extract its contents to a static web host.')
