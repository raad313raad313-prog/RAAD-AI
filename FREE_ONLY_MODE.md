# RAAD AI — Free-only mode

## Safety rule

RAAD_FREE_ONLY=true is the default. In this mode:

- Chat, agents, jobs, browser reasoning and multimodal model calls route only to the local Ollama server.
- A missing Ollama server, unavailable model, timeout, or provider error never triggers a paid-provider fallback.
- OpenRouter and other database-configured providers are ignored for inference.
- Knowledge-base and vector embeddings use local Ollama embeddings; configured managed embedding providers are ignored.
- Cloud image generation is blocked.
- Cloud voice transcription and speech generation are disabled.
- No API key or credit card is needed for local model inference.

The only way to enable the legacy external provider path is an explicit operator change to RAAD_FREE_ONLY=false. Do not do that if the goal is zero paid API spend.

## Windows local setup

1. Install Ollama from https://ollama.com/download/windows.
2. Open PowerShell and run:

   ollama pull qwen2.5:7b

   ollama pull nomic-embed-text

3. Confirm Ollama is running with ollama list.
4. For a native Python run, set these values in .env:

   RAAD_FREE_ONLY=true
   OLLAMA_BASE_URL=http://127.0.0.1:11434/v1
   OLLAMA_MODEL=qwen2.5:7b
   OLLAMA_EMBED_MODEL=nomic-embed-text

5. Start RAAD AI normally. No OpenRouter key is required.

## Docker Desktop on Windows

The Compose file uses host.docker.internal so the container can reach Ollama installed on the Windows host. In .env, set:

   OLLAMA_BASE_URL=http://host.docker.internal:11434/v1

Then run docker compose up --build.

If Ollama is not running on the same computer as the backend, the local model will not be reachable. Do not expose Ollama's port 11434 directly to the public internet. A cloud-hosted RAAD AI server cannot use the user's laptop localhost without a separately secured local companion/tunnel; this repository does not claim that bridge exists.

## Optional local vector search

Qdrant can run in the Compose stack without a paid hosted service. Keep it local. Vector search is optional; ordinary chat and local inference do not require Qdrant. Embeddings use nomic-embed-text through Ollama.

## Capabilities and limits

| Capability | Free-only behavior |
|---|---|
| Text chat and specialist agents | Local Ollama |
| Browser agent reasoning | Local Ollama; browser tasks still need a running backend/worker |
| Document extraction (PDF, DOCX, XLSX, TXT) | Local open-source libraries |
| Knowledge-base embeddings | Local Ollama + optional local Qdrant |
| Image understanding | Only if the selected Ollama model supports vision |
| Image generation | Disabled; no paid image API is called |
| Voice transcription / TTS | Disabled in this mode |
| News RSS | Public RSS feeds; internet access/data may still be used |
| Web search | Hosted search tools are unavailable in local-only mode; RSS and manual browsing remain |

## Cost boundary

This policy prevents RAAD AI's configured AI, image, voice and embedding code paths from calling paid APIs while enabled. It cannot make internet access, electricity, hardware, a domain, external hosting, SMS/email providers, or third-party services free. It also cannot stop costs from infrastructure configured outside this application. Keep the backend on your own computer and use local services if you want to avoid hosting charges.
