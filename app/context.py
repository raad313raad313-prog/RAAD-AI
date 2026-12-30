"""Conversation intelligence. Standard library only, so it is testable on its own."""
import asyncio
import re

FOLLOW_UP = {"it", "its", "that", "this", "those", "them", "they", "he", "she", "also", "more", "again", "why",
             "continue", "دا", "هغه", "هغوی", "نور", "بیا", "ولې", "این", "آن", "ادامه", "چرا"}
STOP = {"the", "and", "for", "with", "you", "your", "can", "how", "what", "this", "that", "please", "help", "assistant"}


def words(text):
    return re.findall(r"\w+", (text or "").lower())


def fit_history(history, budget):
    """Newest messages that fit in `budget` characters, oldest first. Returns (messages, omitted)."""
    kept, used = [], 0
    for item in reversed(history):
        used += len(item["content"])
        if used > budget:
            break
        kept.append(item)
    kept.reverse()
    while kept and kept[0]["role"] == "assistant":  # do not start with half a turn
        kept.pop(0)
    omitted = len(history) - len(kept)
    if not kept and history:
        # The latest turn alone is too long: keep its ends rather than forgetting the conversation.
        last = history[-2:] if history[-1]["role"] == "assistant" else history[-1:]
        half = max(budget // (2 * len(last)), 1)
        for item in last:
            text = item["content"]
            if len(text) > 2 * half:
                text = text[:half] + " … " + text[-half:]
            kept.append({"role": item["role"], "content": text})
        omitted = len(history) - len(kept)
    return kept, omitted


def retrieval_query(message, history):
    """Short follow-ups ("why is that?") also search with the previous question."""
    tokens = words(message)
    previous = next((h["content"] for h in reversed(history) if h["role"] == "user"), "")
    if previous and len(tokens) <= 8 and FOLLOW_UP & set(tokens):
        return previous[-1000:] + "\n" + message
    return message


def pick_agent(message, agents):
    """Best agent by shared words with its name, category and description; None if unclear."""
    wanted = {w for w in words(message) if len(w) > 2} - STOP
    scored = sorted(((len(wanted & set(words(f"{a['name']} {a['category']} {a['description']}"))), a["id"])
                     for a in agents), reverse=True)
    if not scored or scored[0][0] == 0 or (len(scored) > 1 and scored[1][0] == scored[0][0]):
        return None
    return scored[0][1]


async def with_idle_timeout(stream, seconds):
    """Pass a stream through, failing if the next piece takes longer than `seconds`."""
    iterator = stream.__aiter__()
    try:
        while True:
            try:
                async with asyncio.timeout(seconds):
                    item = await iterator.__anext__()
            except StopAsyncIteration:
                return
            yield item
    finally:
        close = getattr(iterator, "aclose", None)
        if close:
            await close()
