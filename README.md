<p align="center"><img src="static/art/logo.svg" alt="Kage logo: an orange fox in profile" width="160"></p>

# Kage

Shadowing practice: paste Japanese text or open a PDF, EPUB, MOBI or text file, then listen and repeat sentence by sentence.

    ./scripts/setup.sh                       # once: voice model, dictionaries, Python packages
    uv run uvicorn app:app --port 8792       # http://localhost:8792
    uv run pytest

- `text.py` PDF extraction, sentence splitting, word tokens
- `books.py` EPUB and MOBI chapters, without furigana
- `reading.py` how words are read, shared by the voice, furigana and lookup
- `dictionary.py` looks up a word and the phrase it's part of
- `difficulty.py` rates a book from how common its words are and how long its sentences run
- `voice.py` speech and its on-disk cache
- `app.py` API; `static/` interface (no build step)
- `data/` your books, texts and notes (`kage.sqlite`), cached audio, and dictionaries copied from Lumi (not in git)

Keys: press `?` in the reader for the list. Space pauses and resumes, R repeats, E stops at the end of the sentence.

The pitch line shows the high and low given to the voice. The accent on a looked-up word comes from the dictionary, so the two can differ.

Word highlighting is estimated from mora counts, because the voice model doesn't report word timings.
Scanned PDFs aren't supported; there is no OCR.
Copy-protected (DRM) books can't be opened.

Readings come from [pyopenjtalk-plus](https://github.com/tsukumijima/pyopenjtalk-plus) (MIT) with its context model
[tsqyomi](https://huggingface.co/Aivis-Project/tsqyomi-models) (MIT). Tap a word to correct one.

The voice is [Underdog Woof Japanese](https://huggingface.co/LoyalAI/Underdog-Woof-Japanese), CC BY-NC 4.0:
non-commercial use only, with credit to Underdog.

Meanings come from [JMdict](https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project), property of the
Electronic Dictionary Research and Development Group, CC BY-SA 4.0. It isn't in this repo.

The heading and reading font is [Kaisei Decol](https://fonts.google.com/specimen/Kaisei+Decol) (OFL 1.1, `static/fonts/LICENSE`).

## License

Kage's code is [GPL-3.0](LICENSE), as is the [mobi](https://pypi.org/project/mobi/) library it opens MOBI books with.
The voice and the font keep their own licenses, above. The voice isn't in this repo; `scripts/setup.sh` downloads it.
