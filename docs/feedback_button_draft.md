# Draft — "Is this result right?" buttons in the HTML report (not built yet)

Nothing is sent automatically. The buttons only open a pre-filled GitHub issue that the user reviews and submits.

Under the verdict box:

    Is this result right?   [ Yes, it matches ]   [ False alarm ]   [ It missed something ]

Each button is a plain link:

    https://github.com/pocketmemory-ai/pm-omnimetric/issues/new?template=result_looks_wrong.yml
        &kind=<option text>&version=<omnimetric --version>&fingerprint=<OMF-…>

- Only the version and the fingerprint are filled in. No file, no path, no file name, no numbers from the user's model.
- The web page on Hugging Face shows the same three links.
- (정할 것 — 대표님 확인 전) Count of "Confirmed / False alarm / Missed" per release goes into the CHANGELOG as a public accuracy log.
