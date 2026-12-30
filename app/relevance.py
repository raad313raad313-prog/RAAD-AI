"""Ranking and memory rules. Standard library only, so it is testable on its own."""
import re

from app.context import words

SECRET = re.compile(r"password|passcode|api.?key|token|secret|پاسورډ|رمز|\d{6,}", re.I)
END = r"([^.,!?؟۔،\n]{2,60})"
PATTERNS = (("Name", rf"\bmy name is {END}"), ("Name", r"زما نوم ([^.،!؟\n]{2,40}?) دی"),
            ("Lives in", rf"\bi live in {END}"), ("Lives in", r"زه په ([^.،!؟\n]{2,40}?) کې (?:اوسېږم|اوسیږم)"),
            ("Works", rf"\bi work (?:at|as|for) {END}"), ("Prefers", rf"\bi prefer {END}"))
SINGLE = {"Name", "Lives in", "Works"}  # a new value replaces the old one


def normalize(text):
    return " ".join(words(text))


def keyword_score(query, text):
    """Share of the query's words that appear in the text, 0..1."""
    wanted = {w for w in words(query) if len(w) > 2}
    return len(wanted & set(words(text))) / len(wanted) if wanted else 0.0


def rank_memories(memories, query, limit=12):
    """Indexes to include: relevant ones first, then the newest. `memories` is oldest first."""
    order = sorted(range(len(memories)), key=lambda i: (keyword_score(query, memories[i]), i), reverse=True)
    return sorted(order[:limit])


def hybrid(vector_score, query, text):
    return 0.75 * vector_score + 0.25 * keyword_score(query, text)


def extract_facts(message):
    """[(slot, sentence)] from explicit first-person statements; questions and secrets are skipped."""
    if SECRET.search(message):
        return []
    found = []
    for slot, pattern in PATTERNS:
        for match in re.finditer(pattern, message, re.I):
            if not message[match.end():].lstrip().startswith(("?", "؟")):
                found.append((slot, f"{slot}: {match.group(1).strip()}"))
    return found


def untrusted(text):
    """Stop stored text from closing the block it is quoted in."""
    return text.replace("<", "‹").replace(">", "›")


def split_text(text, size):
    """Chunks of at most `size` characters, cut at a sentence or word, with a small overlap."""
    parts, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind(mark, start + size // 2, end) for mark in (". ", "؟ ", "۔ "))
            cut = cut + 1 if cut > 0 else text.rfind(" ", start + size // 2, end)
            end = cut if cut > 0 else end
        parts.append(text[start:end].strip())
        if end == len(text):
            break
        start = end - size // 8
    return parts
