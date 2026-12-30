# Knowledge base

1. `pip install -r requirements.txt`, back up the database, `alembic upgrade head` (0008).
2. Embeddings: set `KB_EMBEDDING_PROVIDER_ID` (a provider ID from the admin panel) and `EMBEDDING_MODEL`, or leave the ID empty to use the existing embedding settings. After changing the model, reprocess documents.
3. Open `/knowledge` (sign in to RAAD AI first).

Files up to 10 MB, 100 MB per user. Originals and vectors are stored in the application database; retrieval compares every chunk in Python, so it suits small collections. To move to a vector database, replace `retrieve()`.
Assign knowledge bases to an agent with `PUT /admin/agents/{id}/knowledge` `{"kb_ids": []}`. Users only ever retrieve from bases they can read.
