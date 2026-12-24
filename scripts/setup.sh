#!/usr/bin/env bash
# Fetches the Woof voice model (CC BY-NC 4.0, pinned) and the dictionaries.
set -euo pipefail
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
# Meanings, kanji, pitch accents and word frequency. SOURCES.md inside says where each comes from.
if ! [ -s data/jmdict.sqlite -a -s data/kanji_dict.sqlite -a -s data/pitch_accent.sqlite -a -s data/word_frequency.sqlite ]; then
  curl -fL --retry 2 -sS -o data/dictionaries.tar.gz.part https://github.com/ultish/kage/releases/download/dictionaries-1/kage-dictionaries.tar.gz
  echo "d2cbdcacaba5e306211ffa3beace3ed7b4771d0cb521c17c27d33ea58553af9c  data/dictionaries.tar.gz.part" | shasum -a 256 -c - >/dev/null
  tar xzf data/dictionaries.tar.gz.part -C data --strip-components 1
  rm data/dictionaries.tar.gz.part
fi
sqlite3 data/jmdict.sqlite "CREATE INDEX IF NOT EXISTS idx_entries_reading ON entries(reading); CREATE INDEX IF NOT EXISTS idx_headwords_entry_seq ON headwords(entry_seq);"
uv sync
# How each word can be spelled, from the full JMdict (jmdict.sqlite leaves that out).
if [ ! -s data/spellings.sqlite ]; then
  curl -fL --retry 2 -sS -o data/JMdict_e.gz.part https://www.edrdg.org/pub/Nihongo/JMdict_e.gz
  curl -fL --retry 2 -sS -o data/kradfile-u.gz.part https://www.edrdg.org/pub/Nihongo/kradfile-u.gz  # the parts each kanji is made of
  uv run python scripts/spellings.py data/JMdict_e.gz.part data/kradfile-u.gz.part data/kanji_dict.sqlite data/word_frequency.sqlite data/spellings.sqlite
  rm data/JMdict_e.gz.part data/kradfile-u.gz.part
fi
