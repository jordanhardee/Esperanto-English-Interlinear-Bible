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

The Scriptures quoted are from the NET Bible® http://netbible.com copyright ©1996, 2019 used with permission from Biblical Studies Press, L.L.C. All rights reserved.

NET Bible® text from https://labs.bible.org/api_web_service without the translators’ notes. This release is for free noncommercial use. The NET text is excluded from any open licenses for dictionary content. Each chapter is presented as a single continuous quotation interleaved with the Esperanto, with a linked NET credit at its end. See https://netbible.com/copyright/ for app terms and commercial licensing. The publisher has not reviewed this layout. Obtain confirmation before public redistribution if relying on chapter-level attribution. Do not use this edition in fundraising or for sales without applicable permission.

## Alignment

The engine reads the archived API responses in net-source. Run python fetch_net.py with a new directory path for a separate data refresh after building. The audit in net-audit.json includes checksums and the 16 absent main-text references. For 2 Corinthians 13 the app splits NET 13:12 at the sentence boundary and displays NET 13:13 under Esperanto 13:14. The test in net_layer.py rejoins the two parts and verifies every nonempty source verse. The previous ASV-based reading clues stay fixed across translation switches. No text is inferred for missing verses.

After packaging run python test_net.py with the path to Biblio-Website-v8.1.zip for the differential. Run python test_browser.py with Playwright and CHROMIUM set to a local browser path for optional UI tests.

Extract the website archive and open Interactive.html in a browser. Settings → Word meanings switches between Reading and All meanings. Select a word to see the available alternatives. Start.html offers offline chapter pages with expandable notes.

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

ESPDIC by Paul Denisowski via Zach Low (https://www.zachlow.com/), CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ . Definitions adapted to vocabulary glosses. The user-supplied Kaikki archive is stored as inputs/kaikki.zip. English Wiktionary contributors via https://kaikki.org/dictionary/Esperanto/ . See https://en.wiktionary.org/wiki/Category:Esperanto_lemmas and the respective headword's page history. Adapted lexical material, including selected senses, headword pronunciations, inflection matches and merged dictionary data, is shared under CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ . Keep credits and notices with redistributions. No change to the Scripture texts.

ReVo contributors, https://github.com/revuloj/revo-fonto/tree/57ef73a06f2464bc56e505e3e9a672895bebb2b5 (see sources/ReVo-LICENSE). To regenerate the compact lookup run python sources/import_revo.py with the extracted revo directory as its argument. A headword can lack English equivalents.

Parseo, https://github.com/Rieselhilfe/parseo/tree/39dbb99168d2a144782188e96416b850a9d7b017 (see sources/parseo/LICENSE). Runtime sources and precomputed analyses included. Optional regeneration uses sources/parse_words.py with lark, fire and rich. A possible segmentation alone cannot establish meaning.
