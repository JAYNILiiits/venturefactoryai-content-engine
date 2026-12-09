import re

STOP = set(["a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these", "those", "at", "by", "from", "as", "we", "you", "your", "our", "they", "their", "how", "what", "why", "when", "which", "who", "not", "no", "can", "may", "more", "most", "than", "then", "into", "about", "over", "also", "just", "have", "has", "had", "will", "would", "could", "should", "there", "here", "get", "got", "one", "two", "new"])


def tokens(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) > 2 and w not in STOP]


def tset(s):
    return set(tokens(s))


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b and (a | b) else 0.0


def words(s):
    return len(re.findall(r"\S+", s or ""))


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:n] or "idea"
