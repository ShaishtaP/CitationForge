# The Python retrieval service as a container, for a free Render web service.
# A Dockerfile is a recipe: start from a small Linux with Python 3.12, add our packages and code,
# then say which command starts the app. Render builds it and runs it.

FROM python:3.12-slim

# Run as an ordinary user (id 1000) instead of root, which is safer, and work in its home folder.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/home/user/models
WORKDIR /home/user/app

# Packages first: Docker caches each step, so a code-only change skips this slow step.
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Download the embedding model (~130 MB) during the build, not on the first question,
# so a freshly woken service answers without waiting for a download.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"

COPY --chown=user app ./app

# Render tells the app which port to use in the PORT setting. Without it (for example a plain
# `docker run` on a laptop) use 7860. The shell form of CMD is needed so ${PORT} gets filled in.
EXPOSE 7860
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}
