# The backend for Render. Render gives a container no Docker engine, so the sandbox is off there:
# chat and the pages work, writing and running tools does not (the app never runs code outside Docker).
FROM python:3.12-slim
RUN useradd -m app
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app . .
RUN mkdir -p data && chown app data
USER app
# download the search model now, not on the first request
RUN python -c "from chromadb.utils.embedding_functions import DefaultEmbeddingFunction as E; E()(['warm up'])"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
