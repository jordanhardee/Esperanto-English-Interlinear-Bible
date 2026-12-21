# La Sankta Biblio · 10 beta

Extract the website ZIP and open Interactive.html in a modern browser. For the hosted progressive web app, serve the extracted site over HTTPS or localhost. Wait for the initial cache to finish while online. The interactive reader stores both English translations and the whole Esperanto text offline. Basic chapter pages require the local download or a connection.

## Listen

Choose Listen, then Add recordings. Select one or more of the five original La Aŭdebla Biblio ZIP files, or extracted MP3s with their original names. Press Play here or tap a verse number and choose Listen. ZIPs require a browser supporting raw deflate streams. No recordings are supplied or uploaded. Re-select your files after reloading. If any file fails, try the extracted MP3. Passage ranges come from file names. Overlapping ranges can repeat part of a reading. The player continues to the end of the chapter or a gap. Loop repeats the recording. Speech for individual words and unmatched verses requires an installed Esperanto speech voice. Word highlighting during synthesized speech depends on browser support for speech boundary events. The recorded MP3s have no word timings in the index.

All five directory listings were checked, covering 3,430 tracks. 42 references lack a matching filename. No claim about the contents of those recordings is implied. The audio test used the directory data and only the first Genesis MP3 payload. The recordings have separate rights and no redistribution permission is assumed.

## Study

Use Aa to change modes, font sizes and translations. In Advanced mode tap a word for a definition or a verse number to see English. Tap a verse number to bookmark it, or a word to save it. Saved includes recent chapters. Search covers both translations and Esperanto. Swipe horizontally to change chapters. Focus hides the tools until you exit. History, saved items and settings use local browser storage when available.

## Building version 10

Run python upgrade.py before python reader.py to combine base9.html, learn.css, tools.html and learn.js into reader.html. Run python pack.py to create the website ZIP. Optional tests use Playwright with CHROMIUM set to a Chromium executable. test_learn.py accepts optional paths to the five original audio ZIPs in order. test_offline.py checks the service worker on a loopback server. The engine archive contains the Bible texts and dictionary sources, with the same terms as version 9.


## Acknowledgements

The World English Bible, American English 66-book edition (WEBP), is public domain. Source: https://ebible.org/Scriptures/engwebp_vpl.zip. The World English Bible name is a trademark of eBible.org; the source text is unchanged. See https://ebible.org/engwebp/copyright.htm.

## Alignment

All 31,102 Esperanto references remain intact. The WEB source has 31,103 references including five blank placeholders. The closing doxology is placed at WEB Romans 14:24–26 and is displayed alongside Esperanto Romans 16:25–27, explicitly labeled with its original WEB numbering. The extra blank WEB Romans 16:25 placeholder is not displayed. Four corresponding main-text gaps (Luke 17:36, Acts 8:37, 15:34, 24:7) are identified without substitution. No words have been added, removed, or rewritten in the WEB text. The separately displayed regular translation footnotes are from the public-domain publisher USFX source (https://ebible.org/Scriptures/engwebp_usfx.zip); they are not AI-generated or part of the main text. The ASV-based vocabulary choices remain fixed.

Extract the website archive and open Interactive.html in a browser. Settings → Word meanings switches between Reading and All meanings. Select a word to see the available alternatives. Chapters.html offers offline chapter pages with expandable notes.

Reading mode uses passage overrides, phrases, grammatical cues, common biblical meanings and matches against the ASV verse. A match anywhere in a parallel verse can be incidental. The choices are suggestions. All meanings displays the full stored gloss, which can still omit dictionary senses.

## Rebuild and test

From this directory with Python 3.11 and Node.js, using the supplied offline inputs, run

    python reader.py
    python review_queue.py
    python triage.py
    python test_engine.py
    node test.cjs
    python test_dual.py
    python test_families.py
    python pack.py
    python verify_changes.py
    python audit_v7.py

The output is Biblio-By-Verse.zip. To regenerate review-diff.csv run python test_review.py with the previous 6.1 Interactive.html path as its argument. Some tests lock release counts.

## Vocabulary review

This release supplies suggested glosses for all 2,225 blank word positions in version 7. The 102 translation flags refer to words in those same positions. Another 1,312 dictionary comparisons and 628 derivations have explicit decisions. Some decisions retain the old reading. No Scripture text was edited. The 16 absent ASV main-text verses are unchanged.

Use changes-v8.csv to compare actual changes with v7, including nearby Esperanto and the parallel verse. The full set of decisions is in inputs/eight.csv, applied by eight.py after the earlier layers. Passage entries match the exact verse and lowercased form. Other decisions match the flagged spelling and issue type. The family table corrects additional English inflections. The previous queue, candidate glosses and headwords remain in inputs/v7-context.csv and inputs/v7-flags.csv. The file v7-edits.csv is a cumulative log including v8 changes. Run python check8.py with the path to the v7 website ZIP to regenerate changes-v8.csv and check source identity.

All new choices are AI-assisted learning suggestions. An empty automatic queue means every flagged item has a decision. It does not establish that all readings are correct. A short gloss may miss idioms or a different sense in another verse. English verb number may differ from the subject because Esperanto does not mark it on the verb. All meanings shows stored learner alternatives, not a complete dictionary. For independent review, start with the passage entries, especially textual irregularities, technical terms and ambiguous readings. History and original data notices are retained.

## Attribution

Esperanto and ASV 1901 text supplied from https://ebible.org/details.php?id=epo and https://ebible.org/details.php?id=eng-asv . All 16 empty ASV references are retained.

The optional King James Version is the 1769 standardized text from https://ebible.org/details.php?id=eng-kjv2006 (eng-kjv2006_vpl.zip, public domain outside the United Kingdom, courtesy of CrossWire and eBible.org). A pinned snapshot is bundled in data/engkjv_vpl.txt.gz.part* and checked by SHA-256. Its 31,102 references match the Esperanto references one to one. Paragraph marks (¶) and the square brackets around translator-supplied italic words are removed for display; no words are changed.

ESPDIC by Paul Denisowski via Zach Low (https://www.zachlow.com/), CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ . Definitions adapted to vocabulary glosses. The user-supplied Kaikki archive is stored as inputs/kaikki.zip. English Wiktionary contributors via https://kaikki.org/dictionary/Esperanto/ . See https://en.wiktionary.org/wiki/Category:Esperanto_lemmas and the respective headword's page history. Adapted lexical material, including selected senses, headword pronunciations, inflection matches and merged dictionary data, is shared under CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ . Keep credits and notices with redistributions. No change to the Scripture texts.

ReVo contributors, https://github.com/revuloj/revo-fonto/tree/57ef73a06f2464bc56e505e3e9a672895bebb2b5 (see sources/ReVo-LICENSE). To regenerate the compact lookup run python sources/import_revo.py with the extracted revo directory as its argument. A headword can lack English equivalents.

Parseo, https://github.com/Rieselhilfe/parseo/tree/39dbb99168d2a144782188e96416b850a9d7b017 (see sources/parseo/LICENSE). Runtime sources and precomputed analyses included. Optional regeneration uses sources/parse_words.py with lark, fire and rich. A possible segmentation alone cannot establish meaning.

## Esperanto audio recordings

The human recordings are from the [Aŭdebla Biblio](https://archive.org/details/audeblabiblio) volunteer project coordinated by Dr. Ken Caviness at Southern Adventist University (2011–2013). John Beckett and collaborators developed the original listening website. See the [archived original website](https://web.archive.org/web/20130604054641/http://hw.cs.southern.edu/eb/) and the [university's 2012 project article](https://www.southern.edu/administration/marketing/docs/columns/2012_Fall.pdf#page=24). Thanks to every volunteer reader and contributor. Biblio's alignment and segmentation are independent modifications. No explicit license for redistribution or derivatives of the recordings has been located; the public-domain status of the underlying Scripture does not establish the recording rights.

The Apocrypha has no human recording. Its Esperanto audio is synthesized speech: Kokoro v1.0 (Apache 2.0, https://github.com/hexgrad/kokoro, ONNX build by thewh1teagle/kokoro-onnx) with espeak-ng's Esperanto pronunciation (GPL-3.0, used as a tool; not distributed).

The Esperanto Apocrypha is "Esperanto – The Apocrypha" (Free Gospel Tracts, 2023), from https://archive.org/details/esperanto-the-apocrypha , where it is published with a Creative Commons Public Domain Mark (https://creativecommons.org/publicdomain/mark/1.0/). Its English counterpart is the King James Version Apocrypha from https://ebible.org/Scriptures/eng-kjv_vpl.zip (public domain outside the United Kingdom, courtesy of CrossWire and eBible.org). Pinned snapshots are bundled in data/apocrypha_epo_vpl.txt.gz and data/apocrypha_kjv_vpl.txt.gz; extract_apocrypha.py documents every change made to the Esperanto text, which are spelling and encoding repairs and the reordering of 2 Esdras 1:26–38.
