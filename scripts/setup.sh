#!/usr/bin/env bash
# Fetches the Woof voice model (CC BY-NC 4.0, pinned) and the dictionaries.
#   ./scripts/setup.sh                 ready-made dictionaries, from Kage's releases page
#   ./scripts/setup.sh --from-source   builds them from the projects they come from; run it again to get newer ones
set -euo pipefail
case "${1:-}" in ""|--from-source) ;; *) echo "usage: scripts/setup.sh [--from-source]" >&2; exit 1 ;; esac
cd "$(dirname "$0")/.."
REV=9fed74df27ef82280f16407d93e03fed40ecdcfd
BASE="https://huggingface.co/LoyalAI/Underdog-Woof-Japanese/resolve/$REV"
mkdir -p vendor/woof/underdog_woof_ja data
for f in LICENSE NOTICE README.md woof_ja_int8.npz underdog_woof_ja/{__init__,runtime,ja_front}.py; do
  [ -s "vendor/woof/$f" ] && continue
  curl -fL --retry 2 -sS -o "vendor/woof/$f.part" "$BASE/$f"
  mv "vendor/woof/$f.part" "vendor/woof/$f"
done
# Picks readings from context (辛い: からい or つらい). MIT, pinned.
YOMI=https://huggingface.co/Aivis-Project/tsqyomi-models/resolve/35e92090b994a2bbea51110b08bb85efffc800ba/v6
mkdir -p vendor/tsqyomi
for f in model.onnx tokenizer.json metadata.json; do
  [ -s "vendor/tsqyomi/$f" ] && continue
  curl -fL --retry 2 -sS -o "vendor/tsqyomi/$f.part" "$YOMI/$f"
  mv "vendor/tsqyomi/$f.part" "vendor/tsqyomi/$f"
done
# Meanings, kanji, pitch accents and word frequency.
fetch() { curl -fL --retry 2 -sS -o "data/$1.part" "$2"; }
if [ "${1:-}" = --from-source ]; then
  fetch JMdict_e.gz https://www.edrdg.org/pub/Nihongo/JMdict_e.gz
  fetch kanjidic2.xml.gz https://www.edrdg.org/pub/Nihongo/kanjidic2.xml.gz
  fetch accents.txt https://raw.githubusercontent.com/mifunetoshiro/kanjium/master/data/source_files/raw/accents.txt
  fetch tubelex.tsv.xz https://raw.githubusercontent.com/naist-nlp/tubelex/main/frequencies/tubelex-ja-base-pos.tsv.xz
  uv run python scripts/dictionaries.py data/{JMdict_e.gz,kanjidic2.xml.gz,accents.txt,tubelex.tsv.xz}.part data
  rm -f data/{JMdict_e.gz,kanjidic2.xml.gz,accents.txt,tubelex.tsv.xz}.part data/spellings.sqlite  # spellings are rebuilt below to match
elif ! [ -s data/jmdict.sqlite -a -s data/kanji_dict.sqlite -a -s data/pitch_accent.sqlite -a -s data/word_frequency.sqlite ]; then
  fetch dictionaries.tar.gz https://github.com/ultish/kage/releases/download/dictionaries-1/kage-dictionaries.tar.gz
  echo "d2cbdcacaba5e306211ffa3beace3ed7b4771d0cb521c17c27d33ea58553af9c  data/dictionaries.tar.gz.part" | shasum -a 256 -c - >/dev/null
  tar xzf data/dictionaries.tar.gz.part -C data --strip-components 1
  rm data/dictionaries.tar.gz.part
fi
sqlite3 data/jmdict.sqlite "CREATE INDEX IF NOT EXISTS idx_entries_reading ON entries(reading); CREATE INDEX IF NOT EXISTS idx_headwords_entry_seq ON headwords(entry_seq);"
uv sync
# How each word can be spelled, from the full JMdict (jmdict.sqlite leaves that out).
if [ ! -s data/spellings.sqlite ]; then
  fetch JMdict_e.gz https://www.edrdg.org/pub/Nihongo/JMdict_e.gz
  fetch kradfile-u.gz https://www.edrdg.org/pub/Nihongo/kradfile-u.gz  # the parts each kanji is made of
  uv run python scripts/spellings.py data/JMdict_e.gz.part data/kradfile-u.gz.part data/kanji_dict.sqlite data/word_frequency.sqlite data/spellings.sqlite
  rm data/JMdict_e.gz.part data/kradfile-u.gz.part
fi
