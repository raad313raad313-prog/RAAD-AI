# Memory and retrieval (Phase 6)

- Chat includes up to 12 memories: those sharing words with the message first, then the newest.
- `MEMORY_AUTO_EXTRACT=1` saves explicit English or Pashto statements (name, home, work, preference). Off by default. Users edit and delete memories in the existing memory list; `GET /memory?q=` filters.
- Knowledge search combines vector similarity (75%) and word overlap (25%). `GET /api/kb/search?q=` searches your own bases.
- Reprocess existing documents to get the new chunking or after changing the embedding model.
- No new database migration.
