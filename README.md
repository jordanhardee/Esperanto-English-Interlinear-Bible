# La Sankta Biblio

A free Esperanto–English interlinear **website**, version 14.3 beta. Includes all 66 books, a book-like reading layout, tap-to-read definitions, chapter and passage reading, search, bookmarks, learning modes, and offline browser support.

## Website build

Run `python3 build.py` from this repository. It restores the public-domain text and dictionary inputs from the numbered archive parts, restores the included pinned public-domain WEBP snapshot (originally from eBible.org), generates the reader, and creates Biblio-By-Verse.zip. Extract the ZIP to the root of a static web host such as GitHub Pages. No application server is required. The generated index.html is the website entry point. Open Interactive.html for private offline use.

The website uses the public-domain World English Bible, American English 66-book edition (WEBP), as the default and includes ASV as an alternative. No NET or BSB text or recorded audio is bundled in the source or generated website. See https://ebible.org/engwebp/copyright.htm. The WEB source is bundled in numbered compressed archive parts and checked by SHA-256; if the publisher updates it, use the reviewed snapshot or explicitly update the pin.

## Audio on the VPS

The existing recordings are staged in `/srv/biblio/audio` by the VPS setup script. They do not need to be downloaded again, copied, or checked into Git. Build the reader and index the recordings where they already are:

```sh
python3 build.py
sudo install -d -m 755 /var/www/biblio
sudo unzip -o Biblio-By-Verse.zip -d /var/www/biblio
sudo python3 audio_index.py --audio-dir /srv/biblio/audio --output /var/www/biblio/audio-index.json --report /srv/biblio/audio-coverage.json
```

Run from the repository. This leaves the recordings untouched. Inspect the printed coverage and the private report (`sudo cat /srv/biblio/audio-coverage.json`); rejected filenames, missing ranges and overlapping ranges need review. The index is generated from the original filenames and exact Esperanto chapter/verse bounds, not from estimated durations. The site uses same-origin relative URLs and streams the selected MP3 using native audio controls. It does not load all recordings, and the offline service worker does not cache them. The manifest also accepts the older array-of-paths format.

After rights verification, configure Caddy to serve the static website from `/var/www/biblio` and route `/audio/*` (with the /audio prefix stripped) to `/srv/biblio/audio`. The existing staging directory is private (mode 0700); grant the Caddy service account only the traversal/read access needed for the indexed MP3s, and do not expose `/srv/biblio` as a document root. Do not enable directory listing. Caddy and DNS are intentionally not modified by these commands. Verify that the manifest returns JSON and that MP3 requests with a Range header return HTTP 206 before opening the beta to the public.

The recording redistribution rights must be established independently: the Internet Archive collection listing alone does not grant permission. No recordings are bundled, downloaded, or published by the build or index script.

Select a section using Read, then tap Listen. For Genesis 50, the expected recording ranges are 1–11, 12–21 and 22–26. Entire chapter advances through consecutive clips; selecting a section plays only its clip(s). Tapping a verse number and then Listen plays its enclosing clip, not an invented individual-verse cut. Playback highlights the actual recorded range; speed and loop controls are provided. Tapping outside the player hides the controls without stopping the recording; reopen Listen for pause/seek/stop. Missing recordings are reported instead of skipping over missing verses. For overlapping clip ranges, the player chooses a continuous route with the fewest repeated verses; if overlap is unavoidable the whole recording plays and the player warns that verses may repeat. Three exact filename exceptions (Ruth 1:16–22, Psalms 3 and 5) are exposed as provisional mappings, not verified recordings. The manifest, coverage report and UI label them as unverified until checked against the actual audio. Other gaps remain unfilled.

For optional private offline use, Listen → Add recordings also supports original extracted MP3s or ZIPs on the reader’s own device (no upload). Chromium can retain the selected directory handle, subject to browser permission.

## Audio checks

After building, run `python3 test_audio.py` and `node test_audio.cjs`. These use synthetic fixtures for the index, coverage, URL escaping, selection and clip sequencing; they cannot establish the accuracy of real audio filenames or the recording contents. Verify the generated report on the server and listen to a few actual clips before release.

## Sources

Londona Biblio and ASV from https://ebible.org/ (public domain). The WEB is supplied by https://ebible.org/Scriptures/engwebp_vpl.zip (public domain). WEB Romans 14:24–26 aligns with Esperanto Romans 16:25–27 and is labeled with its original WEB references; four empty WEB main-text verses are retained as gaps. Dictionary-derived learning aids are AI-assisted and provisional. See ATTRIBUTION.md for prior source credits and license details.

## Bilingual audio beta (historical WEB)

The additional **Historical WEB** text is the public-domain edition preserved in [Project Gutenberg #8294](https://www.gutenberg.org/ebooks/8294), not the current WEBP. The pinned source is compressed in `data/historic-web.txt.gz.part*`; `historical_web.py` removes editorial footnotes and maps the Romans doxology to the reader's references. The modern WEBP and ASV remain available.

English narration is David Williams (original recording public domain), verse segmentation by Kyubyong Park in [The World English Bible speech dataset](https://www.kaggle.com/datasets/bryanpark/the-world-english-bible-speech-dataset). The dataset and re-encoded clips are treated as **CC BY-NC-SA 4.0**, for this noncommercial beta. No audio or dataset transcript is bundled in Git. Transcript identity is pinned by SHA-256.

On a Mac with Python 3 and FFmpeg (`brew install ffmpeg`), download the dataset from Kaggle onto local storage, not the VPS. Keep the original ZIP and the separately downloaded transcript ZIP. From this repository:

```sh
python3 prepare_web_audio.py ~/Downloads/transcript.txt.zip
# Read web-audio-audit.json first. Small 12-clip listening pilot:
python3 prepare_web_audio.py ~/Downloads/transcript.txt.zip \
  --source ~/Downloads/the-world-english-bible-speech-dataset.zip \
  --output web-audio-pilot --book GEN --limit 12 --accept-gaps
# After listening/rights review, encode the transcript-matching corpus:
python3 prepare_web_audio.py ~/Downloads/transcript.txt.zip \
  --source ~/Downloads/the-world-english-bible-speech-dataset.zip \
  --output web-audio-staging --accept-gaps
```

The encoder reads individual WAVs from the ZIP without unpacking the entire collection. Output is mono MP3 at 32 kbps (approximately 1 GiB plus filesystem overhead), with `web-audio-index.json` and attribution. The report identifies the 19 missing nonblank references, two duplicated references, one transcript wording/segmentation mismatch and four blank historical verses. No inferred clips or silently substituted text are published. A transcript match is not a listening verification; review representative samples before release.

After confirming space with `df -h` (reserve at least 1 GiB for the OS), transfer **only** the staged MP3 directory and manifest via Tailscale SFTP or rsync to a staging location on the server. Install the directory as `/var/www/biblio/audio-web` and manifest as `/var/www/biblio/web-audio-index.json` after verifying permissions, license and manifest/MP3 HTTP access. Never expose the original corpus or private audit report. Existing Esperanto audio and Caddy routes are unchanged. The reader offers English only, Esperanto only, English then Esperanto, and the reverse; alternate modes play complete matching Esperanto recorded sections until there are verified verse cuts. Missing audio stops playback with a visible message. The English audio manifest and files are optional; the site still works without them.

## Esperanto verse alignment: offline listening pilot

Do not use an LLM to invent timestamps. The [Vosk Esperanto model](https://alphacephei.com/vosk/models) is a small CPU-based speech recognizer (42 MB, Apache 2.0). Download and extract `vosk-model-small-eo-0.42.zip` from that page on a local machine. Use a Python environment with `pip install vosk` and FFmpeg. First build the site or restore `inputs/epo_vpl.txt`, then choose **one** normally indexed Esperanto recording:

```sh
python3 align_esperanto.py /path/to/01-genezo-50-01-11.mp3 \
  --model /path/to/vosk-model-small-eo-0.42
```

It recognizes word timestamps and compares them to the exact Esperanto text. It emits conservative candidate verse intervals in `esperanto-alignment-pilot.json` with confidence and matching coverage; no source audio is altered, no clips are published and no cloud/LLM calls are made. Listen at the candidate boundaries and check proper names, gaps and truncated words. If the pilot is good, test several speakers/books and then scale up, retaining the original human narration. A larger Esperanto CTC acoustic model is a fallback if Vosk has difficulty. Prefer a reviewed timestamp index or replacement clips rather than keeping duplicate full-size audio on the VPS. Rights to redistribute the Esperanto recordings and derivatives must still be verified.


### Run the resumable local batch (no API or Ollama required)

On macOS, install FFmpeg and use a Python virtual environment. Vosk 0.3.42 has macOS wheels; Linux x86-64 can use 0.3.45 (the pilot was tested on Linux). The Mac setup itself has not been tested on the target machine. Start from the repository checkout:

```sh
brew install ffmpeg
python3 -m venv .audio-venv
source .audio-venv/bin/activate
pip install vosk==0.3.42
mkdir -p "$HOME/biblio-models"
curl -fL https://alphacephei.com/vosk/models/vosk-model-small-eo-0.42.zip -o "$HOME/biblio-models/eo.zip"
unzip -n "$HOME/biblio-models/eo.zip" -d "$HOME/biblio-models"
python3 build.py
```

Copy the existing Esperanto MP3 directory onto local storage with your existing SSH access (substitute your actual Tailscale hostname if necessary):

```sh
mkdir -p "$HOME/biblio-audio"
rsync -av --progress root@my-vps:/srv/biblio/audio/ "$HOME/biblio-audio/"
```

Run a limited local test first, then the full corpus only when ready:

```sh
python3 align_esperanto_batch.py "$HOME/biblio-audio" \
  --model "$HOME/biblio-models/vosk-model-small-eo-0.42" \
  --output "$HOME/biblio-alignment-review" --limit 10
# Once satisfied, replace --limit 10 with --all to run the corpus.
```

The batch reads the exact Esperanto edition, matches recognized words and checks for an acoustic pause between confident boundary words. One short low-confidence insertion is allowed only if there is a quiet gap after it; the audio is not removed. Three actual source clips (Genesis 1:1–5, Psalm 23:1–6 and John 3:16–21) yielded 17/17 *candidate* verse intervals after this check, rather than the original 15/17. None were certified by human review. This is not an accuracy estimate for the full Bible. The recognizer can mishear words and a quiet gap is not proof of a verse boundary; a single-verse file has no internal boundary to check.

Each source file gets an atomic JSON report with original audio SHA-256, model and text identity, timestamps, recognized words, and explicit candidate/review statuses. Restarting the same command reuses reports when inputs and algorithm version match. The summary lists missing, overlapping, rejected and unresolved references and failed files; review every proposed boundary and resolve gaps or conflicting references before treating the index as verified. Source files are never rewritten, and no audio is uploaded, re-encoded, published, or generated by the batch. For listening, open the original clip at each proposed cut and check the displayed verse text, including the start and end of each clip. A production timestamp index should be built only from reviewed intervals; that integration is not part of this tool. Retain original recordings and verify their redistribution rights before deployment.

### Proxmox/Debian local worker and optional per-verse MP3 previews

A Debian 12 x86-64 container with 2–4 vCPUs, 2–4 GiB RAM and 15–20 GiB storage is a reasonable starting point. Run as your normal local user; install packages with root or sudo. Clone this beta branch, then from the checkout:

```sh
sudo apt install -y python3 python3-venv ffmpeg curl unzip rsync openssh-client
python3 -m venv .audio-venv
source .audio-venv/bin/activate
pip install vosk==0.3.45
mkdir -p "$HOME/biblio-models"
curl -fL https://alphacephei.com/vosk/models/vosk-model-small-eo-0.42.zip -o "$HOME/biblio-models/eo.zip"
unzip -n "$HOME/biblio-models/eo.zip" -d "$HOME/biblio-models"
python3 -c 'from pathlib import Path; import io,zipfile; zipfile.ZipFile(io.BytesIO(b"".join(p.read_bytes() for p in sorted(Path("data").glob("inputs.zip.part*"))))).extract("inputs/epo_vpl.txt")'
```

Transfer the original MP3s using the existing SSH connection (the worker needs access to the VPS or the MP3s copied from another machine). Then align with the command above, using `--all` instead of `--limit 10`. Use tmux or an equivalent session manager for an unattended run. The 186.67-second sample processed in about 12 seconds on one test server CPU; this is not a benchmark of the user's hardware. Measure a larger local sample for a better estimate.

If desired, additionally export *unverified preview* MP3s on the worker (not the VPS):

```sh
python3 export_esperanto_candidates.py "$HOME/biblio-audio" \
  "$HOME/biblio-alignment-review" --output "$HOME/biblio-verse-previews" \
  --all-candidates --bitrate 48
```

Use `--limit 10` instead for a small test. The exporter reads the original MP3 and uses the candidate start and end times, encoding mono at 48 kbps by default (32 or 64 are optional). Example: `01-GEN/001/01-GEN-001-001.mp3`. It requires a new output directory, checks source and text hashes, excludes ambiguous overlapping and unresolved references, and writes an explicitly unverified manifest. It does not overwrite source audio or publish anything. A pilot using all three source clips generated 17 previews without export errors. Actual listening verification and a reviewed production export/index remain separate steps. For storage-limited deployments, prefer the reviewed timestamp index over a second copy of the audio.

### Experimental GPU forced-alignment pilot

The first ten Genesis recordings gave 45/77 Vosk candidates on the user's worker; 21 internal boundaries lacked confident word anchors. Test a second method before running the corpus. This pilot uses the Esperanto-specific Apache-2.0 [XLSR-53 Wav2Vec2 acoustic model](https://huggingface.co/mrm8488/wav2vec2-large-xlsr-53-esperanto) on local CUDA. It aligns the known text using CTC Viterbi timestamps, and independently compares the model's unconstrained greedy decode, character acoustic support, and waveform pauses. This is not a proof of accurate timing: forced alignment can place text even when the narrator deviates from it. Keep thresholds provisional and compare to the Vosk pilot. No full batch, production export, or publication is enabled here.

In a fresh Python virtual environment on the GPU worker (tested dependency setup: Debian 13, Python 3.13, PyTorch 2.9.1 CUDA 12.6), install FFmpeg, PyTorch and `transformers==4.57.3 numpy`. Put the same ten original Genesis MP3s in a separate sample directory and restore `inputs/epo_vpl.txt` from the archive as above. Then:

```sh
python align_esperanto_ctc.py /path/to/sample --output ctc-pilot.json --limit 10
```

The first run downloads model weights; inference is local. `--chunk-seconds 10` reduces device memory usage if necessary. The report contains provisional intervals, per-verse metrics, acoustic boundaries, input hashes, and errors; no audio is modified. The CTC path implementation was exercised on synthetic repeated-letter data, but the model and thresholds have not yet been validated on real recordings.

### GPU full corpus (provisional)

The first ten Genesis recordings gave 77/77 CTC candidates on the user's GTX 1660 Ti in 24.57 s of processing (17.8 minutes of audio), versus 45/77 Vosk candidates. This is candidate coverage, not measured boundary accuracy. The full batch uses exactly the same score/cut checks and produces an atomic per-track report, resumable by source hash, model revision, text hash and processing settings. It explicitly counts missing references, rejected filenames, overlapping references, and failures. No generated files are published.

```sh
python download_esperanto_audio.py ~/biblio-audio --downloads ~/biblio-downloads
python align_esperanto_ctc_batch.py ~/biblio-audio --output ~/biblio-ctc-review --all --offline
```

Use the existing CUDA environment and cached model. The download checks all five original ZIPs against Archive.org metadata and deletes each ZIP only after extraction. The alignment generates no MP3s; its report format is compatible with the provisional MP3 exporter. Wait for the coverage report before exporting. The full-corpus wrapper has been tested on synthetic discovery and summary fixtures, not on the user's entire corpus.

### Private MP3 listening pilot before any full export

Once the compact-decode integrated reports and Conformer diagnostic exist, cut actual MP3s locally with exactly the same encoder settings as the corpus exporter. No model inference or website deployment is performed:

```sh
python3 listen_esperanto_pilot.py ~/biblio-audio ~/biblio-compact-decode-integrated \
  --conformer ~/biblio-conformer-review.json \
  --output ~/biblio-listening-pilot
```

The pilot selects consecutive passages in five areas of the Bible (where eligible), 20 reproducibly random alignment candidates, and every still-unintegrated, exact dual-model Conformer candidate. It checks the report, pinned text and selected source hashes, copies the original recordings unchanged, and cuts 24 kHz mono, 48 kbps MP3s using the same FFmpeg function as `export_esperanto_candidates.py`. The ZIP contains `index.html`, the original recordings, actual verse MP3s and a private manifest. Transfer the ZIP privately to a listening computer and unzip it; open `index.html` to compare each original passage with individual and sequential verse playback. Download listening notes after review. Use a new output name for a repeated pilot. No generated replacement narration is included. Test the encoder/packaging against synthetic audio with `python3 test_listen_pilot.py`; that is not a substitute for listening to the real recordings. Do not publish a pilot or claim human verification based on model scores alone.

### Complete local verse export (staged, not deployed)

After the human listening pilot, use the Debian Esperanto RHVoice package to synthesize the remaining missing verses locally. The voice is Spomenka, a statistical speech synthesizer; listen to the actual synthetic outputs and review its licensing before publication.

```sh
sudo apt install rhvoice rhvoice-esperanto ffmpeg
python3 export_esperanto_full.py ~/biblio-audio ~/biblio-compact-decode-integrated \\
  --conformer ~/biblio-conformer-review.json \\
  --output ~/biblio-verse-export --jobs 4
````

The exporter checks the expected plan (31,102 verses, 30,850 human candidates and 252 synthetic replacements); if it differs, it stops before generating files. Use `--synthetic-only` for just the synthetic portion and rerun the identical command without that option to resume. The full command synthesizes the gaps first and writes `synthetic-listening-samples.zip` containing actual exported MP3 samples. It then cuts the human recordings with the same FFmpeg settings as the listening pilot (24 kHz mono, 48 kbps). It retains the original silence within each candidate interval and does not perform silence-removal. Each resulting MP3 is fully decoded, checked and hashed, and interrupted exports resume against an immutable plan. The final `audio-index.json` uses the existing hosted reader's format, with one track per verse and deterministic paths such as `audio/01-GEN/001/01-GEN-001-001.mp3`; the per-track narration kind is included for the next reader update. No site is deployed. Keep the private audit and plan files off the public host. Spot-check synthetic pronunciations and continuous playback in a private staging site, and confirm recording and voice redistribution rights before publication. Independent MP3 loading can introduce pauses on the current browser player even when candidate intervals are contiguous.

Run `python3 test_export_esperanto_full.py` to test the export logic with small generated tones (not actual speech).
