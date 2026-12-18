# La Sankta Biblio

Esperanto–English interlinear Bible, version 11 beta. A book-like reader with tapped definitions, full-chapter and passage reading, search, bookmarks, learning modes and offline operation. All 66 books are supported.

## Run or build
nThe prebuilt Apple Silicon bundle opens with Launch-Biblio.command. Put the extracted recording directories in audio/ beside the launcher. Keep Electron.app and Biblio-app beside the launcher. No server or network access is needed for reading.

The website release opens directly with Interactive.html, and can also be deployed to an HTTPS static website. The desktop application runs from local files without a web server.

The repository includes Python sources, vocabulary rules, the public-domain Esperanto and ASV sources, and dictionary inputs. To build the complete NET edition locally:

1. Run `python3 build.py` from the repository root. This restores the source inputs from the numbered archives, retrieves the NET text from Bible.org if necessary, generates the reader and creates Biblio-By-Verse.zip. It also populates desktop/site.
2. For the desktop application, run `cd desktop && npm install && npm start`. To package for your platform run `npm run package`. Place your extracted audio folders in `audio/` next to the packaged application or use Connect audio folder once.

The browser can read extracted MP3s or the original audio ZIPs locally. Chromium-family browsers with the File System Access API can remember a directory (permission may need reconfirmation). Other browsers can select the directory for each session. No recordings are sent to a server.

The recording filename ranges determine playback: Genesis 50:1–11, 12–21, 22–26 play consecutively for chapter listening. Each clip highlights its full range, and selection of a passage stops playback after that passage. Word timing is not available. Audio may repeat where recorded ranges overlap; gaps need a recording or an installed Esperanto voice. Recordings are not bundled.

## Text and dictionary credits

Londona Biblio and ASV from https://ebible.org/ (public domain). Dictionary-derived learner notes remain subject to the source attribution and redistribution terms. See ATTRIBUTION.md. The AI-assisted vocabulary is provisional and independently reviewable.

The NET Bible is retrieved locally through https://labs.bible.org/api_web_service. This repository does not redistribute the NET text or the audio Bible recordings. The generated NET reader is for free, noncommercial use under the publisher's conditions, with the publisher acknowledgement and linked attribution. Commercial use needs separate permission. Confirm public app attribution with the publisher before distributing the NET edition commercially or publicly. The NET text is not included in the dictionary material license.
