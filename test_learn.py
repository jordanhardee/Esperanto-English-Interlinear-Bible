from pathlib import Path
from playwright.sync_api import sync_playwright
import sys,os
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium9'),args=['--no-sandbox'])
 t=b.new_page(viewport={'width':390,'height':844})
 t.set_default_timeout(4500)
 t.on('pageerror',lambda e: print(str(e),flush=True))
 t.goto(Path('index.html').resolve().as_uri()+'#read')
 t.screenshot(path='/tmp/reader10.png')
 t.click('.pair');t.click('#keepWord');t.click('.num');t.click('#bookmark')
 t.click('#library');t.click('#words');t.click('#results button')
 t.click('#find');t.fill('#query','John 3:16');t.click('#results button')
 assert t.locator('#heading').inner_text()=='John 3'
 t.click('#settingsButton');t.select_option('#mode','Advanced')
 assert not t.locator('.asv').first.is_visible()
 t.click('#settingsButton');t.click('#focus');t.click('#focus')
 t.click('#library');t.click('#results button')
 assert t.locator('#heading').inner_text()=='Genesis 1'
 if len(sys.argv)>1:
  t.click('#listen');t.set_input_files('#music',sys.argv[1:]);t.wait_for_function("!$('importer').open")
  print(t.evaluate("tracks.size"),t.evaluate("groups.size"),t.evaluate("[...groups].reduce((n,[k,vs])=>n+vs.filter((v,i)=>![...tracks.values()].some(t=>t.k===k&&i+1>=t.start&&i+1<=t.end)).length,0)"))
  t.click('#playHere');t.wait_for_timeout(850)
  print(t.locator('#feedback').inner_text(),t.evaluate('[audio.duration,audio.currentTime]'))
  assert t.locator('.playing').count()==5
  assert t.evaluate('audio.duration>48&&audio.currentTime>0')
  t.select_option('#speed','0.75');assert t.evaluate('audio.playbackRate')==.75
  t.click('#hidePlayer')
 print('PASS study features')
