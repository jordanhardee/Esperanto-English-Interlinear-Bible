from pathlib import Path
from playwright.sync_api import sync_playwright
import os, tempfile,wave
with tempfile.TemporaryDirectory() as tmp:
 files=[]
 for name in ('01-genezo-50-01-11.mp3','01-genezo-50-12-21.mp3','01-genezo-50-22-26.mp3'):
  f=Path(tmp)/name
  with wave.open(str(f),'w') as w:w.setparams((1,2,8000,0,'NONE','not compressed'));w.writeframes(bytes(16000))
  files.append(str(f))
 with sync_playwright() as p:
  b=p.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium11'),args=['--no-sandbox'])
  t=b.new_page(viewport={'width':390,'height':844});t.set_default_timeout(10000)
  errors=[];t.on('pageerror',lambda e:errors.append(str(e)))
  t.goto(Path('index.html').resolve().as_uri()+'#read')
  t.locator('.pair').first.click();assert t.locator('#dict').is_visible()
  t.mouse.click(3,3);assert not t.locator('#dict').is_visible()
  t.click('#listen');t.mouse.click(3,3);assert not t.locator('#player').is_visible()
  t.select_option('#chapter','GEN 50');t.click('#listen');t.set_input_files('#music',files)
  t.wait_for_function("tracks.size===3")
  t.select_option('#sectionRange','12-21');assert t.locator('.unit:visible').count()==10
  t.click('#playPassage');t.wait_for_function("active && active.start===12")
  t.wait_for_function("audio.ended")
  assert t.locator('#feedback').inner_text()=='End of passage.'
  t.click('#playHere');t.wait_for_function("active && active.start===1")
  t.wait_for_function("active && active.start===12")
  t.wait_for_function("active && active.start===22")
  t.wait_for_function("audio.ended")
  assert t.locator('#feedback').inner_text()=='End of chapter.'
  assert not errors,errors
  t.click('#hidePlayer');t.screenshot(path='/tmp/biblio11.png')
  print('PASS outside dismissal, section reading, passage stop, chapter clip sequence')
