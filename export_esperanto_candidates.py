#!/usr/bin/env python3
"""Export unverified verse MP3 previews from local batch reports; never publish."""
import argparse
import json
import math
import re
import subprocess
from collections import Counter
from pathlib import Path
from audio_index import chapters, write_json
from align_esperanto_batch import sha

def within(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError(f'Unsafe path: {p}')
    return p

def encode_interval(source, dest, start, end, bitrate=48):
    """The same physical MP3 cut for corpus export and the offline listening pilot."""
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',str(source),
                    '-ss',str(start),'-t',str(end-start),'-map','0:a:0',
                    '-map_metadata','-1','-ac','1','-ar','24000',
                    '-c:a','libmp3lame','-b:a',f'{bitrate}k',str(dest)],check=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('audio_dir', type=Path)
    p.add_argument('review_dir', type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--text', type=Path, default=Path(__file__).resolve().parent/'inputs/epo_vpl.txt')
    p.add_argument('--bitrate', type=int, choices=[32,48,64], default=48)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--limit', type=int)
    choice.add_argument('--all-candidates', action='store_true')
    a = p.parse_args()
    root, review, out = [x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    if any(x==out or x in out.parents or out in x.parents for x in (root,review)):
        p.error('Output must be separate from both audio and review directories')
    if a.limit is not None and a.limit < 1:p.error('Positive limit required')
    if out.exists():p.error('Choose a new output directory; existing exports are never overwritten')
    summary = json.loads((review/'review-summary.json').read_text())
    books, groups = chapters(a.text)
    text_hash = sha(a.text)
    reports=[]
    counts=Counter()
    resolutions=summary.get('resolved_overlaps',{})
    occurrences=Counter()
    for row in summary['clips']:
        report=json.loads(within(review,row['report']).read_text())
        identity=report['identity']
        if identity['source'] != row['source'] or identity['text_sha256'] != text_hash:
            raise ValueError(f'Stale or inconsistent report: {row["report"]}')
        counts.update(v['ref'] for v in report['verses'])
        occurrences.update((v['ref'],row['source']) for v in report['verses'])
        reports.append(report)
    for ref, chosen in resolutions.items():
        if ref in summary.get('overlapping_refs',{}) or occurrences[(ref,chosen['source'])]!=1:
            raise ValueError(f'Invalid overlap selection: {ref}')
    out.mkdir(parents=True)
    manifest=[]
    skipped=[]
    errors=[]
    stop=False
    for report in reports:
        if stop:break
        identity=report['identity']
        source=within(root,identity['source'])
        if not source.is_file() or sha(source)!=identity['audio_sha256']:
            errors.append({'source':identity['source'],'error':'source missing or changed'})
            continue
        for v in report['verses']:
            ref=v['ref']
            chosen=resolutions.get(ref)
            if chosen:
                if identity['source']!=chosen['source']:
                    skipped.append({'ref':ref,'reason':'alternate overlap source not selected'})
                    continue
                if (identity['audio_sha256'],v['start'],v['end'])!=(chosen['audio_sha256'],chosen['start'],chosen['end']):
                    raise ValueError(f'Selected overlap interval changed: {ref}')
            if (not chosen and (counts[ref]!=1 or ref in summary.get('overlapping_refs',{}))) or v['status']!='candidate_listen_required':
                skipped.append({'ref':ref,'reason':'overlap or unresolved boundary'})
                continue
            m=re.fullmatch(r'([A-Z0-9]+) (\d+):(\d+)',ref)
            if not m:raise ValueError(f'Invalid reference: {ref}')
            book,c,n=m.groups(); c,n=int(c),int(n)
            start,end=v['start'],v['end']
            if (book not in books or not 1<=n<=groups.get(f'{book} {c}',0) or
                not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (start,end)) or
                not 0<=start<end<=report['duration_seconds']):
                skipped.append({'ref':ref,'reason':'invalid interval or verse'});continue
            folder=f'{books.index(book)+1:02d}-{book}'
            rel=f'{folder}/{c:03d}/{folder}-{c:03d}-{n:03d}.mp3'
            dest=out/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            try:
                encode_interval(source, dest, start, end, a.bitrate)
                manifest.append(dict(ref=ref,path=rel,source=identity['source'],start=start,end=end,
                                     source_sha256=identity['audio_sha256'],mp3_sha256=sha(dest),
                                     status='unverified_preview'))
                if chosen:
                    manifest[-1]['overlap_resolution']={'selected_source':chosen['source'],'checks':chosen['checks']}
                if v.get('recorded_text_variant'):
                    manifest[-1]['recorded_text_variant']=v['recorded_text_variant']
            except (OSError,subprocess.CalledProcessError) as exc:
                dest.unlink(missing_ok=True)
                errors.append({'ref':ref,'error':str(exc)})
            if len(manifest)%100==0 and manifest:print(f'{len(manifest)} preview files',flush=True)
            if a.limit is not None and len(manifest)>=a.limit:stop=True;break
    write_json(out/'UNVERIFIED-preview-manifest.json',dict(
        status='unverified_previews_only',bitrate_kbps=a.bitrate,mode='limited' if a.limit else 'all_candidates',
        files=manifest,skipped=skipped,errors=errors,
        missing_candidate_refs=summary['missing_candidate_refs'],alignment_errors=summary['errors'],
        rejected_sources=summary['rejected']))
    print(f'{len(manifest)} unverified previews, {len(skipped)} skipped, {len(errors)} export errors. Do not publish as verified.')
    if errors:raise SystemExit(1)
if __name__=='__main__':main()

