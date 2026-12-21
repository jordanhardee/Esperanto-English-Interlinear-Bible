"""Browser test for the Listen in setting (Esperanto, English and alternating).

Serves the built index.html with small generated recordings: a fake English
chapter for Jude 1 with known verse times, and Esperanto clips for Jude 1:1-4,
1:5-11 and 1:15-25 (1:12-14 has no Esperanto clip). Set CHROMIUM to a
Chromium or Chrome executable.
"""
import functools
import http.server
import json
import math
import os
import re
import shutil
import struct
import tempfile
import threading
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
INTRO, VERSE = 0.5, 1.2


def tone(path, seconds, hz):
    """A WAV tone saved under an .mp3 name; browsers sniff the real format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 8000
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(2 * math.pi * hz * i / rate)))
                               for i in range(int(seconds * rate))))


def site(tmp):
    shutil.copy(ROOT / 'index.html', tmp / 'index.html')
    tone(tmp / 'english-audio' / '65_Jude.mp3', INTRO + 25 * VERSE + 0.5, 330)
    times = [[round(INTRO + VERSE * i, 2), round(INTRO + VERSE * (i + 1), 2)] for i in range(25)]
    # Jude 1:25 as if read at the start of another chapter's file.
    tone(tmp / 'english-audio' / '66_Revelation_01.mp3', VERSE + 1, 440)
    times[24] = [0.2, round(0.2 + VERSE, 2), 'english-audio/66_Revelation_01.mp3']
    (tmp / 'english-audio-index.json').write_text(json.dumps(
        {'source': 'test', 'chapters': {'JUD 1': {'src': 'english-audio/65_Jude.mp3', 't': times}}}))
    clips = []
    for a, b in ((1, 4), (5, 11), (15, 25)):
        src = f'audio/65-judaso-01-{a:02}-{b:02}.mp3'
        tone(tmp / src, 0.6, 520)
        clips.append({'k': 'JUD 1', 'start': a, 'end': b, 'src': src})
    (tmp / 'audio-index.json').write_text(json.dumps({'tracks': clips}))


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Static files with byte ranges, which audio seeking needs (nginx does this)."""

    def log_message(self, *args):
        pass

    def send_head(self):
        m = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
        path = Path(self.translate_path(self.path))
        if not m or not path.is_file():
            return super().send_head()
        data = path.read_bytes()
        start = int(m[1])
        end = min(int(m[2]) if m[2] else len(data) - 1, len(data) - 1)
        self.send_response(206)
        self.send_header('Content-Type', self.guess_type(str(path)))
        self.send_header('Content-Range', f'bytes {start}-{end}/{len(data)}')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.end_headers()
        import io
        return io.BytesIO(data[start:end + 1])


def heard(page):
    """Run until playback ends; return the distinct 'now playing' labels as (verses, language)."""
    page.evaluate("""() => {
      window.heard = []
      const record = () => {
        const t = document.getElementById('now').textContent
        if (window.heard[window.heard.length - 1] !== t) window.heard.push(t)
      }
      window.recorder = setInterval(record, 20)
    }""")
    page.wait_for_function("/^End of/.test(document.getElementById('feedback').textContent)", timeout=60000)
    labels = page.evaluate("clearInterval(window.recorder), window.heard")
    out = []
    for t in labels:
        m = re.search(r'(\d+)(?:–(\d+))? · (Esperanto|English)$', t)
        if m:
            out.append((m[1] + ('-' + m[2] if m[2] else ''), m[3][:2]))
    return out


def main():
    with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
        tmp = Path(d)
        site(tmp)
        handler = functools.partial(RangeHandler, directory=str(tmp))
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        args = {'args': ['--no-sandbox', '--autoplay-policy=no-user-gesture-required']}
        if os.getenv('CHROMIUM'):
            args['executable_path'] = os.environ['CHROMIUM']
        browser = p.chromium.launch(**args)
        page = browser.new_page(viewport={'width': 390, 'height': 844})
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(f'http://127.0.0.1:{server.server_port}/index.html#read')
        page.wait_for_function("english && tracks.size === 3 && !hostedLoading")
        page.evaluate("go('JUD 1:1')")
        page.click('#listen')
        assert page.locator('#listenInRow').is_visible()
        page.evaluate("""() => { const s = $('speed'); const o = document.createElement('option'); o.textContent = '2'; s.append(o); s.value = '2' }""")

        english = [(str(n), 'En') for n in range(1, 26)]
        page.select_option('#listenLang', 'en')
        page.click('#playHere')
        got = heard(page)
        assert got == english, got
        assert page.locator('#feedback').inner_text() == 'End of chapter.'

        page.select_option('#listenLang', 'eo-en')
        page.click('#playHere')
        got = heard(page)
        want = ([('1-4', 'Es')] + english[0:4] + [('5-11', 'Es')] + english[4:11] + english[11:14]
                + [('15-25', 'Es')] + english[14:25])
        assert got == want, got

        page.select_option('#listenLang', 'en-eo')
        page.select_option('#sectionRange', '5-11')
        page.click('#playPassage')
        got = heard(page)
        assert got == english[4:11] + [('5-11', 'Es')], got
        assert page.locator('#feedback').inner_text() == 'End of passage.'

        # Esperanto only is the original player, unchanged.
        page.select_option('#listenLang', 'eo')
        page.click('#playHere')
        page.wait_for_function("active && active.start === 1 && audio.src.includes('judaso')")
        page.click('#stop')
        assert page.evaluate("localStorage.getItem('listenLang')") == 'eo'
        assert not errors, errors
        browser.close()
        server.shutdown()
    print('PASS English and alternating playback')


if __name__ == '__main__':
    main()
