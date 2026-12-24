#!/usr/bin/env bash
# Fetches the Woof voice model (CC BY-NC 4.0, pinned) and copies Lumi's dictionaries.
set -euo pipefail
cd "$(dirname "$0")/.."
REV=9fed74df27ef82280f16407d93e03fed40ecdcfd
BASE="https://huggingface.co/LoyalAI/Underdog-Woof-Japanese/resolve/$REV"
LUMI="${LUMI_RESOURCES:-$HOME/Developer/zukan/ios/Lumi/Resources}"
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
for d in jmdict pitch_accent word_frequency; do cp "$LUMI/$d.sqlite" "data/$d.sqlite"; done
sqlite3 data/jmdict.sqlite "CREATE INDEX IF NOT EXISTS idx_entries_reading ON entries(reading); CREATE INDEX IF NOT EXISTS idx_headwords_entry_seq ON headwords(entry_seq);"
uv sync
# How each word can be spelled, from the full JMdict (Lumi's copy leaves that out).
if [ ! -s data/spellings.sqlite ]; then
  curl -fL --retry 2 -sS -o data/JMdict_e.gz.part https://www.edrdg.org/pub/Nihongo/JMdict_e.gz
  curl -fL --retry 2 -sS -o data/kradfile-u.gz.part https://www.edrdg.org/pub/Nihongo/kradfile-u.gz  # the parts each kanji is made of
  uv run python scripts/spellings.py data/JMdict_e.gz.part data/kradfile-u.gz.part "$LUMI/kanji_dict.sqlite" data/word_frequency.sqlite data/spellings.sqlite
  rm data/JMdict_e.gz.part data/kradfile-u.gz.part
fi
