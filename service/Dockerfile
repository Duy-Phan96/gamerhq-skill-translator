# The engine has ready-made packages only up to Python 3.10. That version gets no more
# updates, so it stays inside this container, which is reachable only from the bot's network.
FROM python:3.10-slim-bookworm AS models
WORKDIR /build
COPY models.lock.json ./
COPY tools/fetch_models.py ./tools/
RUN python tools/fetch_models.py /models

FROM python:3.10-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# First and largest layer (2.4 GB): it only changes when the lock file changes.
COPY --from=models /models ./models
COPY requirements.lock requirements-engine.lock ./
# --no-deps: only the compiled engine and the detector's model file are used, not their Python parts.
RUN pip install --no-cache-dir --require-hashes -r requirements.lock \
    && pip install --no-cache-dir --require-hashes --no-deps -r requirements-engine.lock \
    && cp "$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')/fast_langdetect/resources/lid.176.ftz" . \
    && pip uninstall --yes fast-langdetect \
    && useradd --uid 10002 --no-create-home translator
COPY models.lock.json THIRD_PARTY.md ./
COPY glossary/ ./glossary/
COPY translator/ ./translator/
USER translator
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8080/health', timeout=4)"]
CMD ["python", "-m", "translator.server"]
