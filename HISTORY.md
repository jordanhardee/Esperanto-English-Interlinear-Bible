# La Sankta Biblio • 6.1 beta

Run `python reader.py` from the extracted folder with Python 3.10+ and assertions enabled. It produces the interactive index.html, audit.json, dictionary-review.csv and gloss-changes.csv. Run `python review_queue.py` for the occurrence-level list of blanks. Run `python pack.py` to generate Biblio-By-Verse.zip. In that archive index.html and Start.html are the chapter directory. Interactive.html contains the adjustable reader. The individual chapters support word lookup without JavaScript.

## Version 6.1 linguistic review

This release adds corrections for irregular English verbs and explicit verse-dependent readings. For example, lama in Acts 3:2 is an Esperanto adjective, while in Matthew 27:46 it is part of a quotation. The distinction follows the translation in the verse itself. Laŭparte has the sense “in part” in 1 Corinthians 13 and “in portions” in Nehemiah 9:22.

The table inputs/reviewed.csv applies only to previously empty forms and is case-sensitive. The parallel spelling rows are automated name candidates accepted when the same capitalized English spelling appeared in every corresponding blank’s ASV verse after limited spelling normalization. This is evidence of a spelling correspondence, not proof of identity. Some names and titles have the same spelling in both languages. The name list rows use additional explicit correspondences. Vocabulary rows contain AI-selected glosses based on the Esperanto wording and example contexts. Repeat occurrences may differ in sense. The runtime reader does not infer meanings from the ASV. The build applies linguistic.py by reference and exact token, subject to user corrections. The older engine layers follow when no rule applies.

After building, run python review_queue.py and python triage.py. Run python test_review.py for regression checks. Providing the v6 Interactive.html file as a command-line argument also regenerates review-diff.csv. That file compares each changed lookup with v6. The separate linguistic-decisions.csv records the applied table and context rules. The earlier gloss-changes.csv and word-families.csv describe individual layers only.

The comparison checked every verse and word position for changes. 4,231 former blanks received glosses. Of these, 2,993 were parallel spelling matches and 490 came from the additional name list. The remaining 748 used vocabulary or context decisions. Another 687 previously populated lookups changed. Automated tests check output consistency and selected meanings. They cannot certify all glosses. This is a targeted AI-assisted review, with no independent human sign-off.

For the remaining 7,211 blanks start with review-priorities.csv. Its 4,933 entries group case and punctuation variants. The check column is a heuristic prompt, not a linguistic classification. Each entry links the spelling to verse references and one or two context snippets. Of these forms, 3,685 appear just once. Consult the complete verse in review-queue.csv before suggesting a change. The reviewer columns are for notes and do not automatically change the website.

External cross-checks include https://classic.net.bible.org/dictionary.php?word=selah for Selah and https://www.biblegateway.com/passage/?search=Genesis%2046%3A9&version=ASV for Hanoch. The primary comparison materials are the two bundled Scripture texts.

## Policy

Each raw word goes through the existing lexical engine, followed by dual.py. The English verse is kept separate. Kaikki headwords and their explicit variant lists are indexed, with a limited verb-ending fallback. The engine can add a gloss from a selected vocabulary list or a constrained number entry. It promotes existing options shared by both dictionaries without discarding alternatives. It protects curated mappings and existing short meanings from direct substitution. Extra senses are restricted by headword. A pronunciation between slashes belongs to the adjacent headword, often the base form. IPA is phonetic notation, not sound playback.

See dictionary-review.csv for differences, multiple candidate headwords, derivations needing checking and untranslated matches. Different wording does not prove a real disagreement. Review spelling, case, contextual sense and inflection. gloss-changes.csv tracks the supplemental layer relative to this build's primary engine, excluding primary inflection fixes. Counts describe occurrences, not accuracy. The queue covers blanks only. No independent linguistic review is claimed.

## Tests

Run python test_engine.py, node test.cjs, python test_dual.py, and after packing run python verify_changes.py. These check lexical examples, stable output, source equality, lookup notes, a simulated DOM traversal, and static chapter output. They do not check visual presentation or establish translation accuracy.

## Attribution

Esperanto and ASV 1901 text supplied from https://ebible.org/details.php?id=epo and https://ebible.org/details.php?id=eng-asv . All 16 empty ASV references are retained.

ESPDIC by Paul Denisowski via Zach Low (https://www.zachlow.com/), CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ . Definitions adapted to vocabulary glosses. The user-supplied Kaikki archive is stored as inputs/kaikki.zip. English Wiktionary contributors via https://kaikki.org/dictionary/Esperanto/ . See https://en.wiktionary.org/wiki/Category:Esperanto_lemmas and the respective headword's page history. Adapted lexical material, including selected senses, headword pronunciations, inflection matches and merged dictionary data, is shared under CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ . Keep credits and notices with redistributions. No change to the Scripture texts.

## Correcting a word
Edit inputs/corrections.csv in UTF-8. Keep the header. For one exact word form, enter the word, short English meaning and explanation, and leave the plural column empty. Lookup ignores case and punctuation. For a regular noun in -o, supplying an English plural also covers Esperanto -n, -j and -jn. Duplicate forms stop the build. Use this only for meanings suitable across all occurrences. Use the build and test commands above to regenerate both readers. The changes appear in gloss-changes.csv. The word entries affect only the learning layer.

## Historical notes on version 6 word analysis

When the earlier layers leave a blank, families.py tries known names, licensed compound pairs, word stems and grammatical endings. This includes combinations such as sen + fort + iĝ + is and pac + ofer + o + j + n. The rules use limited vocabulary lists. A missing gloss means the reader lacks an accepted match. It does not imply a word is absent from every dictionary. Existing glosses are unchanged, including any earlier errors. Treat the new suggestions as beta learning aids. A form can have different meanings in different verses.

To extend coverage, start with unresolved-forms.csv, ranked by frequency. Check individual contexts in review-queue.csv. For one-off corrections use inputs/corrections.csv. For a reusable rule add a stem or pairing to families.py and cases to test_families.py. Inspect word-families.csv for every new form, explanation, rule and frequency. Run python test_families.py after rebuilding. The v6.1 differential test is described above.

The v5.1 comparison found 10,292 new gloss occurrences including 5,378 in the name category. Remaining blanks total 11,442 across 6,363 normalized forms. These figures measure coverage only.
