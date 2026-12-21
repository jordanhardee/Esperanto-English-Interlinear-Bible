# La Sankta Biblio

[Open Biblio at biblio.jordanhardee.com](https://biblio.jordanhardee.com/)

A free Esperanto–English interlinear **website**, version 17 beta. Includes all 66 books plus the Apocrypha, a book-like reading layout, tap-to-read definitions, chapter and passage reading, search, bookmarks, learning modes, and offline browser support.

The illustrated reader defaults to Burgundy & Gold and interlinear text. Aa offers Esperanto green and Dark. The reading mode and theme are saved in browser local storage. The website streams recordings from the existing audio index. File selection is available only when opening the reader as a local file.

The homepage offers bilingual search, a book, chapter and verse picker, and a complete testament index. The same compact, centered top bar offers Read, About, FAQ, Saved and a search icon on every interactive page. Read resumes the saved verse, or opens John 1 for a first-time reader. The homepage also offers Start reading or Continue reading. Save an individual verse using the bookmark button below it or the verse-number menu. Saved → Verses lists the bookmarks; select one to return to it, or remove it from the list. Bookmarks persist locally in the browser; legacy between-verse bookmarks are converted to their reference verse. Saved also opens Words and History; clearing history leaves bookmarks and saved words untouched. The reader also offers Listen, Focus and Aa. Choose the bottom, left or right reading toolbar in Aa; narrow screens use the bottom layout automatically. Select the site title to return home, or open `#read` to resume the reader. The interlinear daily reading uses the local calendar date and the bundled `bible-gateway-votd-2026.json` references. The schedule repeats annually, using February 28 on leap day.

## Website build

Run `python3 build.py` from this repository. It restores the public-domain text and dictionary inputs from the numbered archive parts, restores the included pinned public-domain WEBP snapshot (originally from eBible.org), generates the reader, and creates Biblio-By-Verse.zip. Extract the ZIP to the root of a static web host such as GitHub Pages. No application server is required. The generated index.html is the website entry point. Open Interactive.html for private offline use. The original [GitHub corner ribbon](https://github.blog/news-insights/the-library/github-ribbons/) is downloaded once during the build and served locally. The optional script-free chapter directory is in Chapters.html. Start.html redirects old bookmarks to the current reader.

The website uses the public-domain World English Bible, American English 66-book edition (WEBP), as the default and includes ASV and KJV (1769 text, from https://ebible.org/details.php?id=eng-kjv2006) as alternatives, chosen under Aa → Translation. The KJV snapshot is bundled in `data/engkjv_vpl.txt.gz.part*` and checked by SHA-256 in `kjv_layer.py`. The vocabulary glosses and the English audio stay based on the WEB/ASV whichever translation is shown. No NET or BSB text or recorded audio is bundled in the source or generated website. See https://ebible.org/engwebp/copyright.htm. The WEB source is bundled in numbered compressed archive parts and checked by SHA-256; if the publisher updates it, use the reviewed snapshot or explicitly update the pin.

## Apocrypha

The 14 Apocrypha books of the 1611 King James Bible (1–2 Esdras, Tobit, Judith, Rest of Esther, Wisdom of Solomon, Sirach, Baruch with the Letter of Jeremiah as chapter 6, Song of the Three Children, Susanna, Bel and the Dragon, Prayer of Manasses, 1–2 Maccabees) follow Revelation in the data and appear as their own Apocrypha section on the homepage and in Chapters.html. The Esperanto is "Esperanto – The Apocrypha" (Free Gospel Tracts, 2023), a translation of the KJV Apocrypha published with a Public Domain Mark at https://archive.org/details/esperanto-the-apocrypha . No translator is named. The English is the KJV Apocrypha from https://ebible.org/Scriptures/eng-kjv_vpl.zip (public domain); it is shown whichever translation is selected, because the WEB and ASV editions used here have no Apocrypha.

The PDF has embedded text, so no OCR is involved. `extract_apocrypha.py` reads its two columns, splits chapters and verses against the KJV numbering, converts the PDF's x-system spellings ("cx" for "ĉ") and wrongly encoded letters to Unicode, and puts back 2 Esdras 1:26–38, which the PDF's text layer has out of place inside 2:39 and 3:29. The Prayer of Manasses is one unnumbered paragraph in the PDF and is divided at the KJV verse openings. The Sirach prologue is left out because the KJV source has no verse to pair it with. The results are pinned in `data/apocrypha_epo_vpl.txt.gz` and `data/apocrypha_kjv_vpl.txt.gz` and checked by SHA-256 in `apocrypha.py`. 5,718 of the 5,720 KJV references have Esperanto text; Sirach 44:23 (folded into 44:22) and Prayer of Manasses 6 are missing from the Esperanto book and show the English only. The translation reads as machine-assisted in places: some names stay in English (for example "Jeremy"), and a number of Sirach verses give only the first half of the KJV verse. Words are glossed by the same engine as the 66 books; a capitalized name the dictionaries lack is glossed as itself when the KJV verse spells it the same way. Run `python3 test_apocrypha.py` after building (set CHROMIUM for the browser part).

## Visitor counts

The website is counted by self-hosted [GoatCounter](https://www.goatcounter.com/) on the VPS, shared with jordanhardee.com: no cookies, and no IP addresses are stored. `pack.py` adds the GoatCounter script to `index.html`, `about.html` and `faq.html` (the script-free chapter pages stay script-free, and offline `file://` copies are never counted). The About page reads the published totals from `/visitors.json` and colours `world-map.svg` (Natural Earth, public domain) by visitor country. The dashboard is https://biblio-stats.jordanhardee.com. The server setup lives in [jordanhardee.github.io/infrastructure/goatcounter](https://github.com/jordanhardee/jordanhardee.github.io/tree/master/infrastructure/goatcounter).

## WEB translation footnotes

All 1,231 regular translation footnotes from the publisher's WEBP USFX source are displayed beneath the corresponding English verses, including notes for the four empty main-text verses. The three Psalm-heading notes are attached to verse 1, because the pinned VPL includes those headings in verse 1. The two doxology notes retain their source references. Separately encoded cross-references are not imported. Footnotes are hidden when ASV, KJV or Esperanto-only reading is selected, and are available in the WEB verse-number dialog and script-free chapter pages.

`web-footnotes.json` is an offline, reproducible note snapshot. `extract_web_footnotes.py` extracts the publisher's regular USFX notes from https://ebible.org/Scriptures/engwebp_usfx.zip and checks note-bearing verse references against the pinned VPL text. The publisher's December 19, 2026 snapshot contains seven main-text differences compared with the pinned VPL; none is a note-bearing verse. No Scripture text has been replaced. Source checksums and import counts are recorded in the JSON. To reproduce the snapshot, supply those two ZIP files and the unpacked pinned VPL to `python3 extract_web_footnotes.py --usfx engwebp_usfx.zip --vpl engwebp_vpl.zip --pinned inputs/engwebp_vpl.txt`. Run `node test_web_footnotes.js` to check the reader integration.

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

### English recordings

On the website, Listen → Listen in offers Esperanto, English, Esperanto then English, or English then Esperanto. The choice is remembered on the device. The alternating modes pair each Esperanto recording with the same verses in English; verses with no Esperanto recording play in English only, and the player says so.

The English audio is synthesized speech reading exactly the WEBP text shown on screen, with "LORD" and "GOD" read as "Lord" and "God". `generate_english_audio.py` reads every verse with Kokoro (Apache 2.0, voice `bm_george`), joins each chapter into one MP3 with a short pause between verses, and writes `english-audio-index.json` with the start and end second of every verse. A run can be stopped and resumed; a GPU makes it much faster. The MP3s go to `english-audio/` on the server beside `english-audio-index.json`; neither is part of the website ZIP. An index entry may also be `[start, end, src]` for a verse heard in another file.

La Aŭdebla Biblio has no Apocrypha, so its Esperanto audio is synthesized. `generate_esperanto_apocrypha_audio.py` reads each of the 5,718 Apocrypha verses with Kokoro (voice `im_nicola`, espeak-ng's Esperanto pronunciation) into its own MP3 under `apokrifoj/` and writes `apokrifoj/index.json` in the `audio-index.json` track format, marked `synthetic`. It can be stopped and resumed, and rests the GPU part of the time (`--duty`). Upload `apokrifoj/` into `/srv/biblio/audio/` and run `sudo python3 merge_apocrypha_audio.py`: it adds those tracks to `/var/www/biblio/audio-index.json`, keeps every other track and saves the previous index as `audio-index.json.bak`. `audio_index.py` skips `apokrifoj/` when scanning and adds the same tracks, so rebuilding the index keeps them. `test_apocrypha_audio.py` checks the names, index and merge.

`english_audio_index.py` instead times an existing chapter-by-chapter human recording by forced alignment (wav2vec2). It was used to test David Williams' public-domain WEB reading, which follows an earlier WEB edition ("Yahweh" for "LORD" and other wording) and splits a few chapters differently; `MOVED` and `NOT_READ` record those differences. `test_english_audio.py` checks the four listening modes in Chromium.

## Audio checks

After building, run `python3 test_audio.py` and `node test_audio.cjs`. These use synthetic fixtures for the index, coverage, URL escaping, selection and clip sequencing; they cannot establish the accuracy of real audio filenames or the recording contents. Verify the generated report on the server and listen to a few actual clips before release.

## Sources

Londona Biblio and ASV from https://ebible.org/ (public domain). The WEB is supplied by https://ebible.org/Scriptures/engwebp_vpl.zip (public domain). WEB Romans 14:24–26 aligns with Esperanto Romans 16:25–27 and is labeled with its original WEB references; four empty WEB main-text verses are retained as gaps. Dictionary-derived learning aids are AI-assisted and provisional. See ATTRIBUTION.md for prior source credits and license details.
