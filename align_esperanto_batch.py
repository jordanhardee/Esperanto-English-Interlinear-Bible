#!/usr/bin/env python3
"""Resumable, offline Esperanto alignment review. Generates JSON, never modifies audio."""
import argparse, array, difflib, hashlib, json, math, statistics, subprocess, sys
from pathlib import Path
from collections import defaultdict
from audio_index import chapters, parse, PROVISIONAL, write_json
from align_esperanto import words, MODEL_URL
from importlib.metadata import version

ALGORITHM = 'vosk-pause-v1'
RATE=16000
WINDOW=320

def pcm_and_words(path, model):
    from vosk import KaldiRecognizer
    r=KaldiRecognizer(model, RATE);r.SetWords(True)
    pcm=subprocess.check_output(['ffmpeg','-nostdin','-loglevel','error','-i',str(path),'-map','0:a:0','-ac','1','-ar',str(RATE),'-f','s16le','pipe:1'])
    samples=array.array('h',pcm)
    if sys.byteorder!='little':samples.byteswap()
    rms=[]
    for i in range(0,len(samples),WINDOW):
        x=samples[i:i+WINDOW]
        rms.append(math.sqrt(sum(v*v for v in x)/len(x)))
    result=[]
    for i in range(0,len(pcm),8000):
        if r.AcceptWaveform(pcm[i:i+8000]):result.extend(json.loads(r.Result()).get('result',[]))
    result.extend(json.loads(r.FinalResult()).get('result',[]))
    return result,rms,len(samples)/RATE

def pause(rms,a,b):
    """Look for a quiet run inside the gap, relative to nearby speech."""
    hz=RATE/WINDOW; lo=max(0,math.ceil(a*hz));hi=min(len(rms),math.floor(b*hz))
    flank=rms[max(0,lo-40):lo]+rms[hi:hi+40]
    if hi-lo<6 or not flank:return None
    threshold=max(1,statistics.median(flank))*10**(-10/20)
    runs=[];start=None
    for i in range(lo,hi+1):
        if i<hi and rms[i]<=threshold:
            if start is None:start=i
        elif start is not None:
            if i-start>=6:runs.append((start,i))
            start=None
    if not runs:return None
    s,e=max(runs,key=lambda se:se[1]-se[0])
    return round((s+e)/(2*hz),3)

def propose(expected,heard,rms,duration):
    flat=[];bounds=[]
    for ref,text in expected:
        start=len(flat);flat.extend(words(text));bounds.append((ref,start,len(flat)))
    matches={}
    for a,b,n in difflib.SequenceMatcher(None,flat,[w['word'] for w in heard],autojunk=False).get_matching_blocks():
        for i in range(n):matches[a+i]=b+i
    coverage=[sum(i in matches for i in range(s,e))/max(1,e-s) for _,s,e in bounds]
    cuts=[0.0];review=[]
    for j in range(len(bounds)-1):
        _,_,e=bounds[j]
        left,right=matches.get(e-1),matches.get(e)
        reason='missing or low-confidence anchor'
        cut=None
        if left is not None and right is not None and right>left and min(coverage[j:j+2])>=.85 and min(heard[left].get('conf',0),heard[right].get('conf',0))>=.8:
            between=heard[left+1:right]
            # One short, low-confidence insertion may be noise or a split word.
            # Never discard it: put the entire ambiguous sound on one side of a quiet cut.
            if not between or (len(between)==1 and between[0].get('conf',1)<.4 and between[0]['end']-between[0]['start']<=.4):
                a=between[-1]['end'] if between else heard[left]['end']
                b=heard[right]['start']
                cut=pause(rms,a,b)
                reason='no sufficiently quiet gap' if cut is None else ('low-confidence insertion; quiet gap' if between else 'exact anchors; quiet gap')
            else:reason='additional recognized speech'
        cuts.append(cut);review.append({'after':bounds[j][0],'before':bounds[j+1][0],'cut_seconds':cut,'reason':reason})
    cuts.append(round(duration,3))
    rows=[]
    for i,(ref,s,e) in enumerate(bounds):
        a,b=cuts[i:i+2]
        ok=(a is not None and b is not None and b>a and coverage[i]>=.85
            and s in matches and e-1 in matches
            and min(heard[matches[s]].get('conf',0),heard[matches[e-1]].get('conf',0))>=.8)
        rows.append(dict(ref=ref,start=a if ok else None,end=b if ok else None,matched_fraction=round(coverage[i],3),status='candidate_listen_required' if ok else 'needs_manual_review'))
    complete=all(r['start'] is not None for r in rows)
    return dict(verses=rows,boundaries=review,duration_seconds=round(duration,3),complete_candidate=complete)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def model_sha(path):
    h=hashlib.sha256()
    for f in sorted(p for p in path.rglob('*') if p.is_file()):
        h.update(f.relative_to(path).as_posix().encode()+b'\0'+sha(f).encode())
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('audio_dir',type=Path)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--text',type=Path,default=Path(__file__).resolve().parent/'inputs/epo_vpl.txt')
    p.add_argument('--output',type=Path,required=True)
    select=p.add_mutually_exclusive_group(required=True)
    select.add_argument('--limit',type=int,help='Number of clips to test')
    select.add_argument('--all',action='store_true',help='Process every indexed clip locally')
    a=p.parse_args()
    root=a.audio_dir.resolve(); out=a.output.resolve()
    if not root.is_dir() or not a.model.is_dir():p.error('Audio or model directory missing')
    if out==root or root in out.parents:p.error('Output must be outside original audio directory')
    if a.limit is not None and a.limit<=0:p.error('--limit must be positive')
    books,groups=chapters(a.text)
    corpus={}
    for line in a.text.read_text(encoding='utf-8-sig').splitlines():
        book,cv,txt=line.split(' ',2);corpus[book+' '+cv]=txt
    files=[];rejected=[]
    for f in sorted(root.rglob('*')):
        if f.suffix.lower() != '.mp3' or not f.is_file():continue
        r=f.relative_to(root)
        if any(part.startswith('.') for part in r.parts):continue
        if f.is_symlink() or any(parent.is_symlink() for parent in f.parents if parent!=root and root in parent.parents):
            rejected.append(dict(path=r.as_posix(),reason='symlink'));continue
        m=parse(f.name,books,groups)
        if not m or f.name.lower() in PROVISIONAL:
            rejected.append(dict(path=r.as_posix(),reason='filename mapping requires review'));continue
        files.append((f,m))
    if a.limit is not None:files=files[:a.limit]
    if not files:p.error('No matching MP3 files')
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    model=Model(str(a.model)); meta=dict(algorithm=ALGORITHM,model=MODEL_URL,model_sha256=model_sha(a.model),vosk=version('vosk'),text_sha256=sha(a.text))
    records=[];errors=[];unresolved=[];covered=set(); sources_by_ref=defaultdict(list)
    for i,(f,(k,s,e)) in enumerate(files,1):
        rel=f.relative_to(root); dest=out/'clips'/rel.with_suffix('.json')
        try:
            identity=dict(**meta,source=rel.as_posix(),audio_sha256=sha(f))
            existing=json.loads(dest.read_text()) if dest.exists() else {}
            if existing.get('identity')==identity:
                result=existing
            else:
                expected=[(f'{k}:{n}',corpus[f'{k}:{n}']) for n in range(s,e+1)]
                heard,rms,dur=pcm_and_words(f,model)
                result=dict(identity=identity,**propose(expected,heard,rms,dur),recognized=heard)
                write_json(dest,result)
            records.append(dict(source=rel.as_posix(),complete_candidate=result['complete_candidate'],report=dest.relative_to(out).as_posix()))
            for v in result['verses']:
                sources_by_ref[v['ref']].append(rel.as_posix())
                if v['status']=='candidate_listen_required':covered.add(v['ref'])
                else:unresolved.append(dict(source=rel.as_posix(),ref=v['ref']))
            print(f'[{i}/{len(files)}] {rel} — {sum(v["start"] is not None for v in result["verses"])}/{len(result["verses"])} candidates',flush=True)
        except Exception as exc:
            errors.append(dict(source=rel.as_posix(),error=str(exc)));print(f'ERROR {rel}: {exc}',file=sys.stderr,flush=True)
    missing=sorted(set(corpus)-covered)
    write_json(out/'review-summary.json',dict(mode='all' if a.all else 'pilot',files=len(files),completed=len(records),candidates=len(covered),corpus_references=len(corpus),missing_candidate_refs=missing,requires_listening_review=True,overlapping_refs={k:v for k,v in sources_by_ref.items() if len(v)>1},clips=records,unresolved=unresolved,rejected=rejected,errors=errors))
    print(f'{len(covered)} unique candidate verses; {len(unresolved)} unresolved clip/verse mappings; {len(errors)} failed recordings. Original audio unchanged. All candidates require listening review.')
if __name__=='__main__':main()
