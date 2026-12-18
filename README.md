# La Sankta Biblio

A free Esperanto–English interlinear **website**, version 11 beta. Includes all 66 books, a book-like reading layout, tap-to-read definitions, chapter and passage reading, search, bookmarks, learning modes, and offline browser support.

## Website build

Run `python3 build.py` from this repository. It restores the public-domain text and dictionary inputs from the numbered archive parts, retrieves the NET Bible from Bible.org if necessary, generates the reader, and creates Biblio-By-Verse.zip. Extract the ZIP to the root of a static web host such as GitHub Pages. No application server is required. The generated index.html is the website entry point. Open Interactive.html for private offline use.

This source repository excludes the NET text and recorded audio. The published website should be free and noncommercial. The generated reader includes the publisher's acknowledgement and linked chapter attribution. See https://netbible.com/copyright/; confirm that the chapter-level attribution satisfies the publisher's website/app wording before publicly deploying the NET edition. The NET text is not included in any open license for code or dictionary data.

## Audio

The website can access original extracted La Aŭdebla Biblio MP3s on the reader's own computer. Choose Listen → Connect audio folder once in a supported browser. Chromium can retain the folder handle (it may require reconfirmation). Other browsers use a local folder selection. Files stay on the device. No upload or local web server is required.

If recording redistribution rights are established, a website operator can host the files under audio/ using their original names and supply an audio-index.json containing an array of relative MP3 paths. The reader automatically indexes that manifest and only retrieves the recording being played. The Internet Archive collection listing alone does not establish redistribution rights. No audio recordings or remote manifest are bundled in the release.

For Genesis 50, Play chapter advances through clips 1–11, 12–21 and 22–26. Play passage stops after the selected passage. The corresponding verses highlight while a clip plays. No invented word-level timings. Audio controls remain usable after returning to the reading view.

## Sources

Londona Biblio and ASV from https://ebible.org/ (public domain). The NET Bible is retrieved from https://labs.bible.org/api_web_service. Dictionary-derived learning aids are AI-assisted and provisional. See ATTRIBUTION.md for prior source credits and license details.
