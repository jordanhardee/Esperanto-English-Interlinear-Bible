import os
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
 for width,height in [(390,844),(1280,900)]:
  page=b.new_page(viewport={'width':width,'height':height});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(Path('index.html').resolve().as_uri()+'#read',wait_until='load');page.locator('.unit').first.wait_for();assert page.locator('.unit').count()==31
  assert page.locator('#theme').input_value()=='burgundy'
  assert page.locator('.unit .asv').first.inner_text().startswith('In the beginning')
  page.select_option('#book','JOH');page.select_option('#chapter','JOH 3');assert page.locator('.unit').count()==36
  page.locator('.pair').first.click();assert page.locator('#dict').is_visible();page.locator('#dict form button').click()
  page.locator('#settingsButton').click();page.locator('#showGloss').uncheck();assert not page.locator('.gloss').first.is_visible();page.locator('#showGloss').check();page.locator('#showASV').uncheck();assert not page.locator('.asv').first.is_visible();page.locator('#showASV').check()
  page.select_option('#theme','dark');assert page.locator('html').get_attribute('data-theme')=='dark'
  page.locator('#size').evaluate('(e)=>{e.value=32;e.dispatchEvent(new Event("input"))}');assert page.locator('.pair').first.evaluate('(e)=>getComputedStyle(e).fontSize')=='32px'
  page.reload();assert page.locator('#heading').inner_text()=='John 3';assert page.locator('html').get_attribute('data-theme')=='dark'
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
  assert page.locator('#translation').input_value()=='web'
  assert 'God so loved' in page.locator('.unit .asv').nth(15).inner_text()
  page.locator('#settingsButton').click()
  page.select_option('#translation','asv')
  assert 'God so loved' in page.locator('.unit .asv').nth(15).inner_text()
  page.reload()
  assert page.locator('#translation').input_value()=='asv'
  page.locator('#settingsButton').click()
  page.select_option('#translation','web')
  page.select_option('#book','2CO')
  page.select_option('#chapter','2CO 13')
  assert page.locator('.unit .asv').nth(13).inner_text().startswith('The grace')
  assert page.locator('#edition').inner_text()=='World English Bible (US)'
  for view in ('en','eo','parallel'):
   page.click('#'+view)
   assert page.locator('.pair').first.is_visible()==(view!='en')
   assert page.locator('.asv').first.is_visible()==(view!='eo')
   assert page.locator('.gloss').first.is_visible()==(view=='parallel')
   page.reload()
   assert page.locator('#'+view).get_attribute('aria-pressed')=='true'
  assert not errors,errors
  print('PASS Chromium',width,height,'navigation, dictionary, toggles, typography, persistence, viewport, no JS errors')
  page.close()
 b.close()
