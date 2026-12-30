# Vector memory and RAG

Set `QDRANT_URL` (and `QDRANT_API_KEY`) to enable vector storage. With the default `RAAD_FREE_ONLY=true`, embeddings are generated locally by Ollama using `OLLAMA_EMBED_MODEL` (default `nomic-embed-text`); paid and managed embedding providers are ignored. Qdrant can be self-hosted locally.

New and changed items are indexed automatically (on the worker when Redis is set). For existing data, or after changing the model, press Reindex or call `POST /api/vector/reindex`. Search: `GET /api/vector/search?query=`.

For a no-hosting-cost setup, run Qdrant locally with Docker Compose. If Qdrant is not configured, vector RAG stays disabled; ordinary chat still works.
