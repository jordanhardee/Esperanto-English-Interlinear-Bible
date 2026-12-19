"""Browser layout regression test. Set CHROMIUM if using system Chromium."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    args = {'args': ['--no-sandbox']}
    if os.getenv('CHROMIUM'):
        args['executable_path'] = os.environ['CHROMIUM']
    browser = p.chromium.launch(**args)
    page = browser.new_page()
    page.goto(Path('index.html').resolve().as_uri()+'#read')
    page.locator('#glossMode').select_option('all', force=True)
    word = page.locator('#interlinear .unit').nth(1).locator('.pair').filter(has_text='senforma')
    wraps = word.evaluate('''pair=>{
        const gloss=pair.querySelector('.gloss');
        const range=document.createRange();
        range.selectNodeContents(gloss);
        const lines=new Set([...range.getClientRects()].map(rect=>rect.top));
        return gloss.textContent.includes('/') && lines.size>1 &&
            pair.getBoundingClientRect().width <= pair.firstElementChild.getBoundingClientRect().width+1;
    }''')
    assert wraps, 'The full gloss for senforma should wrap within the Esperanto word width'
    for width in (320, 390, 768, 1280):
        page.set_viewport_size({'width': width, 'height': 800})
        for size, gloss in ((16, 10), (24, 14), (42, 24)):
            page.locator('#size').evaluate('(e,v)=>{e.value=v;e.dispatchEvent(new Event("input"))}', size)
            page.locator('#glossSize').evaluate('(e,v)=>{e.value=v;e.dispatchEvent(new Event("input"))}', gloss)
            report = page.locator('#interlinear .unit').nth(1).evaluate('''unit=>{
                unit.classList.add('playing');
                const rect=e=>e.getBoundingClientRect(), u=rect(unit);
                const verse=rect(unit.querySelector('.verse'));
                const en=rect(unit.querySelector('.asv'));
                const num=rect(unit.querySelector('.num'));
                const words=[...unit.querySelectorAll('.pair')].map(rect);
                const tops=new Map();
                for(const r of words) tops.set(Math.round(r.top),Math.min(tops.get(Math.round(r.top))??Infinity,r.left));
                return {inside:words.every(r=>r.left>=verse.left-1&&r.right<=u.right+1),
                  aligned:[...tops.values()].every(x=>Math.abs(x-verse.left)<1),
                  english:Math.abs(en.left-verse.left)<1,
                  inset: num.left>u.left+2&&num.right<=verse.left,
                  noOverflow:document.documentElement.scrollWidth<=innerWidth+1}
            }''')
            assert all(report.values()), (width,size,gloss,report)
    browser.close()
print('PASS interlinear gutter, wrap alignment and responsive geometry')
