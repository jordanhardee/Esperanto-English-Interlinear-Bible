#!/usr/bin/env python3
"""Download the five original Aŭdebla Biblio archives to a local worker."""
import argparse
import hashlib
import json
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from audio_index import write_json

BASE="https://archive.org"
ITEM="audeblabiblio"
CURL=["curl","--fail","--location","--retry","4","--connect-timeout","30",
      "--proto","=https","--proto-redir","=https"]
GIB=1024**3

def ensure_space(path,needed):
    if shutil.disk_usage(path).free < needed+3*GIB:
        raise RuntimeError("Insufficient disk space (preserving 3 GiB for results)")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("--downloads",type=Path,required=True)
    a=p.parse_args()
    audio,downloads=a.audio_dir.resolve(),a.downloads.resolve()
    if audio==downloads or audio in downloads.parents or downloads in audio.parents:
        p.error("Use separate directories")
    audio.mkdir(parents=True,exist_ok=True);downloads.mkdir(parents=True,exist_ok=True)
    metadata=json.loads(subprocess.check_output(CURL+["--silent",f"{BASE}/metadata/{ITEM}"]))
    files=[f for f in metadata["files"] if f["name"].lower().endswith(".zip")]
    if len(files)!=5 or metadata.get("metadata",{}).get("identifier")!=ITEM:
        raise RuntimeError("Unexpected archive metadata")
    seen=set()
    for f in files:
        name=f["name"]
        leaf=PurePosixPath(name).name
        if not leaf or name.startswith("/") or ".." in PurePosixPath(name).parts or "\\" in name or leaf in seen:
            raise RuntimeError("Unsafe archive name")
        seen.add(leaf)
        if len(f.get("sha1",""))!=40 or int(f["size"])<=0:raise RuntimeError("Missing archive checksum/size")
    write_json(downloads/"archive-metadata.json",metadata)
    print(f"Source: {BASE}/details/{ITEM}; {sum(int(f['size']) for f in files)/GIB:.2f} GiB ZIPs")
    for f in sorted(files,key=lambda f:int(f["size"]),reverse=True):
        name=f["name"];path=downloads/PurePosixPath(name).name;dest=audio/path.stem
        stage=dest.with_name("."+dest.name+".partial")
        ident=dict(item=ITEM,name=name,size=int(f["size"]),sha1=f["sha1"].lower())
        if any(x.is_symlink() for x in (path,dest,stage)):raise RuntimeError("Unexpected symbolic link")
        if dest.exists():
            marker=dest/".biblio-extracted.json"
            if not marker.is_file() or json.loads(marker.read_text())!=ident:
                raise RuntimeError(f"Refusing to replace {dest}")
            print(f"Already extracted: {name}");continue
        size=path.stat().st_size if path.exists() else 0
        if size>ident["size"]:raise RuntimeError(f"Oversized download: {path}")
        ensure_space(downloads,ident["size"]-size)
        if size!=ident["size"]:
            subprocess.run(CURL+["--continue-at","-","--output",str(path),
                                  f"{BASE}/download/{ITEM}/{quote(name)}"],check=True)
        with path.open("rb") as fp:digest=hashlib.file_digest(fp,"sha1").hexdigest()
        if path.stat().st_size!=ident["size"] or digest!=ident["sha1"]:
            raise RuntimeError(f"Size/checksum mismatch: {path}")
        with zipfile.ZipFile(path) as z:
            entries=z.infolist();names=set()
            for i in entries:
                n=PurePosixPath(i.filename)
                if (not n.parts or n.is_absolute() or ".." in n.parts or "\\" in i.filename
                    or n in names or str(n)==".biblio-extracted.json"
                    or stat.S_IFMT(i.external_attr>>16) not in (0,stat.S_IFREG,stat.S_IFDIR)):
                    raise RuntimeError(f"Unsafe ZIP entry {i.filename!r}")
                names.add(n)
            if not entries:raise RuntimeError("Empty archive")
            # Only this script's staging folder is disposable; final directories are untouched.
            if stage.exists():shutil.rmtree(stage)
            ensure_space(audio,sum(i.file_size+8192 for i in entries))
            stage.mkdir()
            z.extractall(stage)
            write_json(stage/".biblio-extracted.json",ident)
            stage.rename(dest)
        path.unlink()
        print(f"Verified and extracted {name}",flush=True)
    print("All five original archives are present.")

if __name__=="__main__":
    main()
