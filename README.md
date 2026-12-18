# La Sankta Biblio

A free Esperanto–English interlinear **website**, version 12 beta. Includes all 66 books, a book-like reading layout, tap-to-read definitions, chapter and passage reading, search, bookmarks, learning modes, and offline browser support.

## Website build

Run `python3 build.py` from this repository. It restores the public-domain text and dictionary inputs from the numbered archive parts, retrieves the pinned public-domain BSB snapshot from BereanBible.com if necessary, generates the reader, and creates Biblio-By-Verse.zip. Extract the ZIP to the root of a static web host such as GitHub Pages. No application server is required. The generated index.html is the website entry point. Open Interactive.html for private offline use.

The website uses the public-domain Berean Standard Bible (BSB) as the trial default and includes ASV as an alternative. No NET text or recorded audio is bundled in the source or generated website. See https://berean.bible/terms.htm. The BSB source is checked by SHA-256; if the publisher updates it, use the reviewed snapshot or explicitly update the pin.

## Audio

The website can access original extracted La Aŭdebla Biblio MP3s on the reader's own computer. Choose Listen → Connect audio folder once in a supported browser. Chromium can retain the folder handle (it may require reconfirmation). Other browsers use a local folder selection. Files stay on the device. No upload or local web server is required.

If recording redistribution rights are established, a website operator can host the files under audio/ using their original names and supply an audio-index.json containing an array of relative MP3 paths. The reader automatically indexes that manifest and only retrieves the recording being played. The Internet Archive collection listing alone does not establish redistribution rights. No audio recordings or remote manifest are bundled in the release.

For Genesis 50, Play chapter advances through clips 1–11, 12–21 and 22–26. Play passage stops after the selected passage. The corresponding verses highlight while a clip plays. No invented word-level timings. Audio controls remain usable after returning to the reading view.

## Sources

Londona Biblio and ASV from https://ebible.org/ (public domain). The BSB is supplied by https://bereanbible.com/bsb.txt (public domain). Dictionary-derived learning aids are AI-assisted and provisional. See ATTRIBUTION.md for prior source credits and license details.
