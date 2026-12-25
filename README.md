<p align="center"><img src="static/art/logo.svg" alt="Kage logo: an orange fox in profile" width="160"></p>

# Kage

Shadowing practice: paste Japanese text or open a PDF, EPUB, MOBI or text file, then listen and repeat sentence by sentence.

![The reader: the sentence being read has its pitch drawn above the words, lit up as the voice speaks, and the rest has furigana](docs/images/reader.png)

![The library: the text read last, then a shelf of books with how hard each one is at your level, the kanji you've met and starred sentences](docs/images/library.png)

<p align="center">
  <img src="docs/images/phone-library.png" alt="The library on a phone" width="32%">
  <img src="docs/images/phone-book.png" alt="A book on a phone, with the chapter you're up to" width="32%">
  <img src="docs/images/phone-meaning.png" alt="Tapping a word on a phone shows 恐る恐る, its meaning, and that it's bookish: more common in books than in speech" width="32%">
</p>

Press a kanji to see which words join it to others. The yellow ones are kanji you've met while reading.

![The kanji map: 母 in the middle, joined to 親, 父, 祖 and others by the words they make together](docs/images/kanji.png)

## Works with Lumi

[Lumi](https://apps.apple.com/app/id6811866945) is my iPhone app for learning Japanese from the world around you: point it at a sign, menu or manga,
and new words become flashcards. It's free on the App Store.

On an iPhone, tap a word in Kage, or open a kanji's map, and press the **Add to Lumi** button. Lumi opens with a new card filled in: the word,
its reading and the sentence you read it in. Nothing is saved until you press Add. This needs Lumi 1.3.2 or later.

## Covers

Books without a cover get a drawn one, and any book can have a different one: press its cover to choose.

![Choosing a cover: foxes, forests, lanterns, trains and more, in the app's colours](docs/images/covers.png)

The books pictured are out of copyright, from [Aozora Bunko](https://www.aozora.gr.jp/).

## Run it

    ./scripts/setup.sh                       # once: voice model, dictionaries, Python packages
    uv run uvicorn app:app --port 8792       # http://localhost:8792
    uv run pytest

- `text.py` PDF extraction, sentence splitting, word tokens
- `books.py` EPUB and MOBI chapters, without furigana
- `reading.py` how words are read, shared by the voice, furigana and lookup
- `dictionary.py` looks up a word and the phrase it's part of
- `kanji.py` the kanji map: a kanji, the ones it shares words with, and where you've read it
- `usage.py` whether a word is one people say or one mostly met in books
- `difficulty.py` rates a book from how common its words are and how long its sentences run
- `voice.py` speech and its on-disk cache
- `static/covers.js` draws book covers from a short code
- `app.py` API; `static/` interface (no build step)
- `data/` your books, texts and notes (`kage.sqlite`), cached audio, and the dictionaries `scripts/setup.sh` downloads (not in git)

Keys: press `?` in the reader for the list. Space pauses and resumes, R repeats, E stops at the end of the sentence.

Each word you look up says whether it's **Everyday**, **Less common**, **Bookish** (much more common in books than in speech) or **Rare**. The kanji map shows the same labels. The books counted are out of copyright, so some bookish words are really old-fashioned or formal ones.

**Pitch** (P) puts the high and low given to the voice right above the sentence you're on, lit up kana by kana as it speaks. **Silent** (V) runs through it again in silence, as slowly as you like, so you can speak along. The accent on a looked-up word comes from the dictionary, so the two can differ.

**Options** holds the mode, speed, voice and furigana. Those, and your place in each text, follow you from one device to another when they open the same Kage.

Word highlighting is estimated from mora counts, because the voice model doesn't report word timings.
Scanned PDFs aren't supported; there is no OCR.
Copy-protected (DRM) books can't be opened.

Readings come from [pyopenjtalk-plus](https://github.com/tsukumijima/pyopenjtalk-plus) (MIT) with its context model
[tsqyomi](https://huggingface.co/Aivis-Project/tsqyomi-models) (MIT). Tap a word to correct one.

The voice is [Underdog Woof Japanese](https://huggingface.co/LoyalAI/Underdog-Woof-Japanese), CC BY-NC 4.0:
non-commercial use only, with credit to Underdog.

Meanings come from [JMdict](https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project), property of the
Electronic Dictionary Research and Development Group, CC BY-SA 4.0. It isn't in this repo. Spellings and their notes come from it too,
and kanji meanings and parts from the group's [KANJIDIC](https://www.edrdg.org/wiki/index.php/KANJIDIC_Project) and
[KRADFILE](https://www.edrdg.org/krad/kradinf.html). Kage adds some notes of its own (`spelling.py`).

Pitch accents on looked-up words come from Uros O.'s [kanjium](https://github.com/mifunetoshiro/kanjium), CC BY-SA 4.0. How common a word is was counted
from [Aozora Bunko](https://www.aozora.gr.jp/), Japanese Wikipedia and Wikinews (CC BY-SA), [TUBELEX](https://github.com/naist-nlp/tubelex) (BSD 3-Clause) and subtitles.

`word_use.tsv.gz` holds how often a word is said (TUBELEX, license in `word_use.LICENSE`, and subtitles) and written (2,793 works from [Aozora Bunko](https://github.com/aozorahack/aozorabunko_text)), counted by `scripts/word_use.py`.

`scripts/setup.sh` gets the rest ready-made from [Kage's releases page](https://github.com/ultish/kage/releases/tag/dictionaries-2), with their sources and licenses inside.
To build them yourself from the original projects, or to get newer ones, run `./scripts/setup.sh --from-source`. Word frequency then comes from TUBELEX alone,
so difficulty ratings differ a little.

The heading and reading font is [Kaisei Decol](https://fonts.google.com/specimen/Kaisei+Decol) (OFL 1.1, `static/fonts/LICENSE`).

## License

Kage's code is [GPL-3.0](LICENSE), as is the [mobi](https://pypi.org/project/mobi/) library it opens MOBI books with.
The voice, the font and the dictionaries keep their own licenses, above. The voice and the dictionaries aren't in this repo; `scripts/setup.sh` downloads them.
