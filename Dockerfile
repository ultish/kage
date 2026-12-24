FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 KAGE_DATA=/data HOST=0.0.0.0 PORT=8792
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
# Fail the build, not the first request, if the voice or dictionaries didn't come along.
RUN KAGE_DATA=/tmp/check .venv/bin/python -c "import app, voice, pathlib; voice.speak('テスト。', 'misa', pathlib.Path('/tmp/check')); assert app.dictionary.lookup([{'s': '猫', 'base': '猫', 'read': 'ねこ'}], 0)[0]['entries'][0]['spelling']; assert app.difficulty.rank('猫'); assert app.one_kanji('解')['around']" \
 && rm -rf /tmp/check
VOLUME ["/data"]
CMD exec .venv/bin/uvicorn app:app --host "$HOST" --port "$PORT"
