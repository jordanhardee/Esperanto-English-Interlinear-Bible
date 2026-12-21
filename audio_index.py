#!/usr/bin/env python3
"""Index existing La Aŭdebla Biblio MP3s without copying or modifying them."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import tempfile

from merge_apocrypha_audio import apocrypha_tracks

HERE = Path(__file__).resolve().parent
# Exact exceptions from the VPS coverage report. These are proposed mappings,
# not a certification of the recording contents. Do not globally clamp ranges.
PROVISIONAL = {
    '08-rut-01-16-23.mp3': ('RUT 1', 16, 22, 'Filename ends at 23; source ends at 22.'),
    '19-psalmaro-003-01-09.mp3': ('PSA 3', 1, 8, 'Full psalm; heading may be counted separately.'),
    '19-psalmaro-005-01-13.mp3': ('PSA 5', 1, 12, 'Full psalm; heading may be counted separately.'),
}

def chapters(source):
    groups = defaultdict(int)
    books = []
    for line in source.read_text(encoding='utf-8-sig').splitlines():
        m = re.match(r'^([A-Z0-9]+) (\d+):(\d+) ', line)
        if not m:
            continue
        book, chapter, verse = m.groups()
        if book not in books:
            books.append(book)
        groups[f'{book} {int(chapter)}'] = max(groups[f'{book} {int(chapter)}'], int(verse))
    if len(books) != 66:
        raise ValueError('Expected all 66 books in Esperanto source')
    return books, groups

def parse(name, books, groups):
    f = re.sub(r'(-mp3)?\.mp3$', '', name.lower()).replace('-o1-', '-01-').replace('-1a-', '-01-')
    m = re.fullmatch(r'(\d{2})-.+?-(\d+(?:-\d+){0,2})', f)
    if not m:
        return None
    no = int(m[1])
    if not 1 <= no <= len(books):
        return None
    nums = list(map(int, m[2].split('-')))
    if no in (31, 57) and len(nums) == 2:
        nums.insert(0, 1)
    k = f'{books[no-1]} {nums[0]}'
    if k not in groups:
        return None
    start = nums[1] if len(nums) > 1 else 1
    end = nums[2] if len(nums) > 2 else start if len(nums) == 2 else groups[k]
    if not 1 <= start <= end <= groups[k]:
        return None
    return k, start, end

def scan(root, books, groups):
    tracks, rejected, duplicates = [], [], []
    seen = set()
    provisional = []
    for path in sorted(root.rglob('*')):
        if path.suffix.lower() != '.mp3' or not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part.startswith('.') for part in rel.parts) or rel.parts[0] == 'apokrifoj':
            continue
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != root and root in p.parents):
            rejected.append(str(rel))
            continue
        parsed = parse(path.name, books, groups)
        note = PROVISIONAL.get(path.name.lower())
        if not parsed and note and note[0] in groups and note[2] == groups[note[0]]:
            parsed = note[:3]
        if not parsed or path.stat().st_size == 0:
            rejected.append(str(rel))
            continue
        k, start, end = parsed
        if parsed in seen:
            duplicates.append(str(rel))
            continue
        seen.add(parsed)
        track = dict(k=k, start=start, end=end, src='audio/'+rel.as_posix())
        if note:
            track['provisional'] = True
            provisional.append(dict(path=str(rel), k=k, start=start, end=end, reason=note[3]))
        tracks.append(track)
    tracks.sort(key=lambda t: (books.index(t['k'].split()[0]), int(t['k'].split()[1]), t['start'], t['end']))
    covered = defaultdict(set)
    for t in tracks:
        covered[t['k']].update(range(t['start'], t['end']+1))
    missing = {k: sorted(set(range(1, n+1))-covered[k]) for k,n in groups.items() if len(covered[k])<n}
    overlaps = sum(t['end']-t['start']+1 for t in tracks)-sum(map(len,covered.values()))
    report = dict(tracks=len(tracks), verses_covered=sum(map(len,covered.values())),
                  verses_total=sum(groups.values()), rejected=rejected, duplicates=duplicates,
                  overlapping_verse_occurrences=overlaps, missing=missing, provisional=provisional,
                  provisional_verse_occurrences=sum(r["end"]-r["start"]+1 for r in provisional))
    return tracks, report

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    temp.chmod(0o644)
    temp.replace(path)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audio-dir', type=Path, default=Path('/srv/biblio/audio'))
    p.add_argument('--output', type=Path, default=Path('/var/www/biblio/audio-index.json'))
    p.add_argument('--report', type=Path, default=Path('audio-coverage.json'))
    p.add_argument('--source', type=Path, default=HERE/'inputs/epo_vpl.txt')
    args = p.parse_args()
    if not args.audio_dir.is_dir():
        p.error(f'Audio directory not found: {args.audio_dir}')
    tracks, report = scan(args.audio_dir.resolve(), *chapters(args.source))
    write_json(args.report, report)
    print(f"{report['tracks']} clips; {report['verses_covered']}/{report['verses_total']} verses covered; "
          f"{len(report['rejected'])} rejected; {len(report['duplicates'])} duplicate ranges; "
          f"{report['overlapping_verse_occurrences']} overlapping verse occurrences")
    print(f"{len(report['provisional'])} provisional clips ({report['provisional_verse_occurrences']} verse occurrences) require listening verification")
    print(f"Coverage report: {args.report}")
    if not tracks:
        p.error('No usable MP3s; existing manifest left unchanged')
    # Synthesized Apocrypha verses (generate_esperanto_apocrypha_audio.py) live in apokrifoj/.
    extra = apocrypha_tracks(args.audio_dir.resolve())
    write_json(args.output, dict(version=1, tracks=tracks + extra))
    print(f"Manifest: {args.output}" + (f" (plus {len(extra)} synthesized Apocrypha verses)" if extra else ""))
    if report['missing'] or report['rejected'] or report['overlapping_verse_occurrences'] or report['provisional']:
        print('Review the coverage report before public release. Provisional mappings are marked; other gaps remain unfilled.')

if __name__ == '__main__':
    main()
