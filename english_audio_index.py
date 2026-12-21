#!/usr/bin/env python3
"""Find where each verse starts in the David Williams World English Bible recording.

The recording (public domain, https://publicdomainaudiobibles.com/WEBD.html)
has one MP3 per chapter: 01_Genesis_01.mp3 ... 19_Psalm_119.mp3 ... 65_Jude.mp3.
This script lines up the known WEBP verse text with each chapter's audio
(CTC forced alignment with facebook/wav2vec2-base-960h) and writes
english-audio-index.json. The MP3s are only read, never changed.

    pip install torch transformers imageio-ffmpeg numpy
    python english_audio_index.py PATH/TO/WEBD_MP3_FOLDER

Use --only GEN,JUD to try a few books first. The report lists chapters and
verses whose alignment looks weak, for listening spot checks.
"""
import argparse
import difflib
import gzip
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RATE = 16000
STRIDE = 320            # wav2vec2 frame = 20 ms
FRAME = STRIDE / RATE
NAME = re.compile(r'^(\d{2})_(.+?)(?:_(\d+))?\.mp3$', re.I)
SOURCE = 'David Williams, World English Bible (public domain), publicdomainaudiobibles.com'

# Where the recording differs from the WEBP chapter layout (checked by listening).
# Verses read in another chapter's file, at its start or end:
MOVED = {
    'MAR 9:1': ('MAR 8', 'end'),
    'JOH 8:1': ('JOH 7', 'end'),
    'ROM 14:24': ('ROM 16', 'end'), 'ROM 14:25': ('ROM 16', 'end'), 'ROM 14:26': ('ROM 16', 'end'),
    '2CO 1:21': ('2CO 2', 'start'), '2CO 1:22': ('2CO 2', 'start'),
    '2CO 1:23': ('2CO 2', 'start'), '2CO 1:24': ('2CO 2', 'start'),
}
# Verses the narrator skipped: no English for these.
NOT_READ = {'EXO 18:27', 'EZE 22:22', 'ACT 3:9'}


def reading(key, chapters):
    """[(chapter key, verse index)] in the order they are read in key's file."""
    own = [(key, i) for i in range(len(chapters[key]))
           if f'{key}:{i + 1}' not in MOVED and f'{key}:{i + 1}' not in NOT_READ]
    moved = lambda where: [(r.split(':')[0], int(r.split(':')[1]) - 1)
                           for r, (k, w) in MOVED.items() if k == key and w == where]
    return moved('start') + own + moved('end')


def verses():
    """{'GEN 1': ['In the beginning...', ...]} in WEBP order, plus book order."""
    parts = sorted((HERE / 'data').glob('engwebp_vpl.txt.gz.part*'))
    text = gzip.decompress(b''.join(p.read_bytes() for p in parts)).decode('utf-8-sig')
    chapters, books = {}, []
    for line in text.splitlines():
        m = re.match(r'^([A-Z0-9]+) (\d+):(\d+) ?(.*)$', line)
        if not m:
            continue
        book, ch, v, words = m[1], int(m[2]), int(m[3]), m[4].strip()
        if book not in books:
            books.append(book)
        rows = chapters.setdefault(f'{book} {ch}', [])
        rows.extend([''] * (v - len(rows)))
        rows[v - 1] = words
    if len(books) != 66:
        raise SystemExit('Expected 66 books in the WEBP source')
    return books, chapters


def letters(text):
    """Upper-case letters and apostrophes, words joined by '|'."""
    text = text.upper().replace('\u2019', "'").replace('\u2018', "'")
    words = re.findall(r"[A-Z]+(?:'[A-Z]+)*", text)
    return '|'.join(words)


def decode(path, ffmpeg):
    import numpy as np
    raw = subprocess.run([ffmpeg, '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(RATE),
                          '-f', 's16le', '-'], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def emissions(audio, model, device, window=30, context=2):
    """Log-probabilities per 20 ms frame, computed in overlapping windows."""
    import numpy as np
    import torch
    win, ctx = window * RATE, context * RATE
    frames = math.ceil(len(audio) / STRIDE)
    padded = np.pad(audio, (ctx, ctx + win))
    out = []
    for start in range(0, len(audio), win):
        chunk = padded[start:start + win + 2 * ctx]
        x = torch.from_numpy((chunk - chunk.mean()) / (chunk.std() + 1e-7)).to(device)[None]
        with torch.inference_mode():
            logits = model(x).logits[0].float()
        lp = torch.log_softmax(logits, -1).cpu().numpy()
        c = ctx // STRIDE
        out.append(lp[c:c + win // STRIDE])
    lp = np.concatenate(out)[:frames]
    if len(lp) < frames:
        lp = np.pad(lp, ((0, frames - len(lp)), (0, 0)), constant_values=-30)
    return lp


def align(lp, tokens, blank):
    """CTC Viterbi with a free 'anything' state before and after the text.

    The free states absorb the spoken book and chapter announcement and any
    closing words. Returns (first frame, last frame, log-prob) per token.
    """
    import numpy as np
    T, L = len(lp), len(tokens)
    S = 2 * L + 1
    labels = np.full(S, blank)
    labels[1::2] = tokens
    skip = np.zeros(S, bool)
    skip[3::2] = labels[3::2] != labels[1:-2:2]
    NEG = -1e30
    score = np.full(S, NEG)
    head = 0.0                  # still in the free leading state
    tail = np.full(T, NEG)      # best score having finished the text at frame t
    tail_from = np.zeros(T, np.int8)
    back = np.zeros((T, S), np.int8)  # 0 stay, 1 from s-1, 2 from s-2, 3 from head
    tail_score = NEG
    for t in range(T):
        e = lp[t, labels]
        prev1 = np.concatenate(([NEG], score[:-1]))
        prev2 = np.where(skip, np.concatenate(([NEG, NEG], score[:-2])), NEG)
        stack = np.stack([score, prev1, prev2])
        choice = stack.argmax(0)
        best = stack.max(0)
        start = np.full(S, NEG)
        start[:2] = head        # leave the free state into blank or first letter
        use_start = start > best
        best = np.where(use_start, start, best)
        choice = np.where(use_start, 3, choice)
        back[t] = choice
        new = best + e
        # finished text: stay in the free trailing state or arrive from the last states
        arrive = max(score[-1], score[-2])
        if tail_score >= arrive:
            tail[t], tail_from[t] = tail_score, 0
        else:
            tail[t], tail_from[t] = arrive, 1 if score[-1] >= score[-2] else 2
        tail_score = tail[t]
        score = new
    # pick the end: finishing at the last frame directly or via the trailing state
    s_end = S - 1 if score[-1] >= score[-2] else S - 2
    t = T - 1
    if tail[t] > score[s_end]:
        while t >= 0 and tail_from[t] == 0:
            t -= 1
        s_end = S - 1 if tail_from[t] == 1 else S - 2
        t -= 1
    first = [None] * L
    last = [None] * L
    prob = [0.0] * L
    s = s_end
    while t >= 0:
        if s % 2:
            k = s // 2
            if last[k] is None:
                last[k] = t
            first[k] = t
            prob[k] += lp[t, labels[s]]
        c = int(back[t, s])
        if c == 3:
            break
        s -= c
        t -= 1
    return first, last, prob


def heard(lp, start, end, names):
    """What the model hears between two times, as plain letters."""
    out, prev = [], -1
    for x in lp[int(start / FRAME):int(end / FRAME)].argmax(1):
        token = names.get(int(x), '')
        if x != prev and len(token) == 1:   # letters, apostrophe, word gap
            out.append(token)
        prev = x
    return ' '.join(''.join(out).replace('|', ' ').split())


def similarity(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def check(lp, rows, times, vocab):
    """Verses whose timing looks wrong: [(verse, match)].

    Compares what the model hears in each verse's span with the text. Williams
    read an earlier WEB edition (some reworded verses, shall/will), so a
    match of 60-90% is normal. A verse is listed when the match is under 45%,
    or when the heard words fit the verse before or after it better, which is
    what a misplaced boundary looks like.
    """
    names = {v: k for k, v in vocab.items()}
    text = [letters(r).replace('|', ' ') for r in rows]
    weak = []
    for i, t in enumerate(times):
        if not t:
            continue
        got = heard(lp, t[0], t[1], names)
        own = similarity(got, text[i])
        near = max([similarity(got, text[j]) for j in (i - 1, i + 1) if 0 <= j < len(rows) and text[j]] or [0])
        if own < 0.45 or near > own + 0.1:
            weak.append((i + 1, round(own, 2)))
    return weak


def chapter_times(lp, rows, vocab, duration):
    """[[start, end] or None per verse], verses to check, and the unmatched
    seconds before the first verse and after the last."""
    tokens, owner = [], []
    for i, text in enumerate(rows):
        word = letters(text)
        if not word:
            continue
        if tokens:
            tokens.append(vocab['|'])
            owner.append(None)
        for ch in word:
            tokens.append(vocab[ch])
            owner.append(i)
    first, last, prob = align(lp, tokens, vocab['<pad>'])
    span = {}
    for k, i in enumerate(owner):
        if i is None or first[k] is None:
            continue
        a, b, p, n = span.get(i, (first[k], last[k], 0.0, 0))
        span[i] = (min(a, first[k]), max(b, last[k]), p + prob[k], n + 1)
    order = sorted(span)
    times = [None] * len(rows)
    for j, i in enumerate(order):
        a, b, p, n = span[i]
        start = a * FRAME
        start = max(0.0, start - 0.15) if j == 0 else (span[order[j - 1]][1] + 1 + a) * FRAME / 2
        end = min(duration, (b + 1) * FRAME + 0.4) if j == len(order) - 1 else (b + 1 + span[order[j + 1]][0]) * FRAME / 2
        times[i] = [round(start, 2), round(end, 2)]
    weak = check(lp, rows, times, vocab)
    lead = span[order[0]][0] * FRAME if order else 0
    trail = duration - (span[order[-1]][1] + 1) * FRAME if order else 0
    return times, weak, round(lead, 1), round(trail, 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', type=Path, help='folder with the extracted WEBD MP3s (searched recursively)')
    ap.add_argument('--out', type=Path, default=HERE / 'english-audio-index.json')
    ap.add_argument('--report', type=Path, default=HERE / 'english-audio-report.txt')
    ap.add_argument('--only', help='comma-separated book codes, e.g. GEN,JUD')
    ap.add_argument('--chapters', help='comma-separated chapters to redo in an existing index, e.g. "ROM 14,ROM 16"')
    ap.add_argument('--model', default='facebook/wav2vec2-base-960h')
    ap.add_argument('--check', action='store_true',
                    help='only rewrite the report for an existing index (no new alignment)')
    args = ap.parse_args()

    # Threaded weight loading crashes on Windows with Python 3.15; load in one thread.
    os.environ.setdefault('HF_DEACTIVATE_ASYNC_LOAD', '1')
    import torch
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        ffmpeg = 'ffmpeg'
    device = 'cuda' if torch.cuda.is_available() else 'mps' if torch.backends.mps.is_available() else 'cpu'
    model = Wav2Vec2ForCTC.from_pretrained(args.model).to(device).eval()
    vocab = Wav2Vec2Processor.from_pretrained(args.model).tokenizer.get_vocab()
    books, chapters = verses()
    only = set(args.only.upper().split(',')) if args.only else None

    files = {}
    for path in sorted(args.folder.rglob('*.mp3')):
        m = NAME.match(path.name)
        if not m or not 1 <= int(m[1]) <= 66:
            continue
        key = f'{books[int(m[1]) - 1]} {int(m[3] or 1)}'
        if key in chapters and key not in files:
            files[key] = path
    keys = [k for k in chapters if k in files and (not only or k.split()[0] in only)]
    missing = [k for k in chapters if k not in files and (not only or k.split()[0] in only)]
    if args.chapters:
        missing = []
    print(f'{len(keys)} chapters to align on {device}; {len(missing)} without a file', flush=True)

    index = {'source': SOURCE, 'chapters': {}}
    if (args.only or args.check or args.chapters) and args.out.exists():
        index = json.loads(args.out.read_text(encoding='utf-8'))
    if args.chapters:
        wanted = [k.strip().upper() for k in args.chapters.split(',')]
        keys = [k for k in wanted if k in files]
    if args.check:
        keys = [k for k in keys if k in index['chapters']]
    for key in chapters:
        entry = index['chapters'].setdefault(key, {'src': 'english-audio/' + files[key].name if key in files else None,
                                                   't': [None] * len(chapters[key])})
        if key in files:
            entry['src'] = 'english-audio/' + files[key].name
    report = io.StringIO()
    for n, key in enumerate(keys, 1):
        path = files[key]
        src = 'english-audio/' + path.name
        order = reading(key, chapters)
        rows = [chapters[c][i] for c, i in order]
        audio = decode(path, ffmpeg)
        duration = len(audio) / RATE
        lp = emissions(audio, model, device)
        if args.check:
            times = []
            for c, i in order:
                t = index['chapters'][c]['t'][i]
                times.append(t[:2] if t else None)
            weak = check(lp, rows, times, vocab)
            spans = [t for t in times if t]
            lead = round(spans[0][0], 1) if spans else 0
            trail = round(duration - spans[-1][1], 1) if spans else 0
        else:
            times, weak, lead, trail = chapter_times(lp, rows, vocab, duration)
            for (c, i), t in zip(order, times):
                index['chapters'][c]['t'][i] = t if not t or c == key else [*t, src]
            for ref in NOT_READ:
                c, v = ref.split(':')
                if c == key:
                    index['chapters'][c]['t'][int(v) - 1] = None
        notes = []
        if lead > 12:
            notes.append(f'{lead}s before verse 1')
        if trail > 8:
            notes.append(f'{trail}s after the last verse')
        if weak:
            name = lambda j: (f'{order[j][0]}:' if order[j][0] != key else '') + str(order[j][1] + 1)
            notes.append('check verses ' + ', '.join(f'{name(v - 1)} ({s:.0%} match)' for v, s in weak))
        if notes:
            print(f'{key}: ' + '; '.join(notes), file=report)
        print(f'[{n}/{len(keys)}] {key} {duration:.0f}s' + (' (check)' if notes else ''), flush=True)
    if missing:
        print(f'{len(missing)} chapters have no recording file: ' + ', '.join(missing), file=report)
    args.out.write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
    args.report.write_text(report.getvalue(), encoding='utf-8')
    print(f'Wrote {args.out} and {args.report}')


if __name__ == '__main__':
    sys.exit(main())
