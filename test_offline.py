import tempfile,zipfile,functools
root=tempfile.TemporaryDirectory()
with zipfile.ZipFile("Biblio-By-Verse.zip") as z:z.extractall(root.name)
from playwright.sync_api import sync_playwright
import threading,os,http.server
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=root.name))
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium9'),args=['--no-sandbox'])
 t=b.new_page();t.set_default_timeout(10000)
 t.goto('http://127.0.0.1:%s/index.html'%server.server_port)
 t.wait_for_function('Boolean(navigator.serviceWorker.controller)')
 t.context.set_offline(True);t.reload();t.wait_for_selector('#daily .unit');t.click('#oldBooks button:first-child');t.select_option('#book','REV');t.select_option('#chapter','REV 22')
 assert t.locator('.unit').count()==21
 print('Offline reload and navigation passed')
server.shutdown()
