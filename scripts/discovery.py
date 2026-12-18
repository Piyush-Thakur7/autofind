"""Budget-aware discovery. No prompt cache, skill execution or network access."""
from __future__ import annotations

import collections
import hashlib
import json
import math
import re
import unicodedata
from typing import Any

from runtime_specs import VERSION, atomic_write_json, sanitize_text

# candidate count, score fraction, suggestions, UTF-8 shortlist byte target
MODES = {"eco": (4, .55, 1, 360), "balanced": (8, .35, 2, 720),
         "deep": (20, 0., 2, 2400)}
MAX_INDEX = 64 * 1024 * 1024


def plain(value, limit=140):
    """Remove terminal, line, ANSI escape, and bidi controls from external metadata."""
    return sanitize_text(value, limit=limit)


def cache_path(path):
    return path.with_name(path.name + ".terms.json")


def build_cache(path, skills, tokenize):
    """Build only alongside an explicit index refresh, never on query."""
    words = collections.defaultdict(list)
    lengths = []
    for pos, skill in enumerate(skills):
        name, desc = [collections.Counter(tokenize(skill[k], unique=False))
                      for k in ("name", "description")]
        lengths.append(max(1, sum(desc.values())))
        for word in sorted(name.keys() | desc.keys()):
            words[word].extend((pos, name[word], desc[word]))
    # Lazy decode only the posting lists needed by the query.
    payload = json.dumps([lengths, {w: json.dumps(v, separators=(",", ":"))
                                   for w, v in words.items()}], separators=(",", ":"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    atomic_write_json(cache_path(path), {"version": VERSION, "index": digest, "data": payload,
                      "checksum": hashlib.sha256(payload.encode()).hexdigest()}, indent=None)


def read_cache(path, raw, count, terms):
    """Return sparse term tables. Invalid or old cache falls back to live tokenization."""
    p = cache_path(path)
    try:
        if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_INDEX:
            return None
        data = json.loads(p.read_bytes())
        if data["version"] != VERSION or data["index"] != hashlib.sha256(raw).hexdigest():
            return None
        if hashlib.sha256(data["data"].encode()).hexdigest() != data["checksum"]:
            return None
        lengths, table = json.loads(data["data"])
        if len(lengths) != count or not isinstance(table, dict):
            return None
        hits = {}
        for term in terms:
            row = json.loads(table.get(term, "[]"))
            if not isinstance(row, list) or len(row) % 3:
                return None
            for pos, n, d in zip(row[::3], row[1::3], row[2::3]):
                if not (0 <= pos < count and 0 <= n <= 16384 and 0 <= d <= 16384):
                    return None
                name, desc = hits.setdefault(pos, ({}, {}))
                if n:
                    name[term] = n
                if d:
                    desc[term] = d
        if any(type(n) is not int or not 1 <= n <= 16384 for n in lengths):
            return None
        return lengths, hits
    except (OSError, ValueError, AttributeError, TypeError, KeyError, IndexError, RecursionError):
        return None


def select(ranked, mode, top, coverage):
    """Keep complementary exact concepts even below a relative cutoff."""
    limit, ratio, _, _ = MODES[mode]
    if top is not None:
        return ranked[:top]
    if not ranked or mode == "deep":
        return ranked[:limit]
    best = ranked[0]["score"]
    threshold = best * ratio
    first, other, covered = [], [], set()
    for i, item in enumerate(ranked):
        matched, related = coverage[item["name"]]
        # A clear runner-up can be complementary even if the first hit is exceptional.
        gap = i == 1 and (len(ranked) == 2 or item["score"] >= 2 * ranked[2]["score"])
        if i == 0 or matched - covered:
            first.append(item)
            covered.update(matched)
        elif (item["score"] >= threshold or
              (mode == "balanced" and (matched or related) and gap and item["score"] >= .15 * best)):
            other.append(item)
    # Keep complementary concept coverers ahead of redundant runner-ups so distinct
    # intents remain visible in the top slots and survive compact tail trimming.
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in first[:limit] + other[:max(0, limit - len(first))]:
        if item["name"] not in seen:
            seen.add(item["name"])
            ordered.append(item)
    return ordered[:limit]


# Reminders only. The host decides permissions using the actual planned operations.
REVIEW = [
    ("publish", r"\b(deploy\w*|publish\w*|push\w*|production|release|go live)\b"),
    ("personal data", r"\b(analytics|track\w*|visitor\w*|user ?names?|e-?mails?|clicks?|telemetry|export\w*|csv|login)\b"),
    ("access", r"\b(permissions?|firestore|rules|admin|privileges?|iam|access control)\b"),
    ("destructive", r"\b(delete|wipe|drop|truncate|purge|overwrite|reset)\b"),
    ("install", r"\b(install\w*|upgrade|dependencies)\b"),
    ("cost", r"\b(billing|subscribe|payment|purchase|paid)\b"),
]


def review_flags(task):
    return [label for label, pattern in REVIEW if re.search(pattern,task,re.I)]


def summary(result, mode, details=False):
    """Compact agent output. Paths appear only with details. The byte target never clips an item."""
    skills, tools = result["skills"], result["catalogCandidates"]
    lines = [f"◈ autofind · {mode}"]
    if result.get("review"):
        lines.append("Review scope: " + ", ".join(result["review"]))
    if not result["indexPresent"]:
        lines.append("Index unavailable. Run autofind index.")
    elif not skills:
        lines.append("No matching skill.")
    for item in skills:
        name, source = plain(item["name"], 96), plain(item["source"], 36)
        line = f"{name} [{source}]"
        if details:
            line += f" {item['score']} · {plain(item['description'])}"
            if item.get("path"):
                line += f"\n  {plain(item['path'], 2048)}"
        lines.append(line)
    if tools:
        lines.append("Check availability: " + ", ".join(plain(t["id"], 48) for t in tools))
        if details:
            for t in tools:
                lines.append(f"{plain(t['id'])} · {plain(t['fitNote'])} · {plain(t['solvesGap'])}\n  {plain(t.get('installHint', ''), 256)}")
    if details and result.get("profile"):
        prof = result["profile"]
        lines.append(
            f"Machine: {plain(prof.get('os'), 24)}/{plain(prof.get('arch'), 24)} · "
            f"RAM {prof.get('ramGB')} GB · Free {prof.get('freeDiskGB')} GB · "
            f"Runtimes {len(prof.get('runtimes', []))}"
        )
    if result.get("omitted"):
        lines.append("More matches available. Use --deep or --top.")
    return "\n".join(lines) + "\n"


def fit_summary(result, mode):
    target = MODES[mode][3]
    while len(summary(result, mode).encode()) > target:
        if result["catalogCandidates"]:
            result["catalogCandidates"].pop()
        elif len(result["skills"]) > 1:
            result["skills"].pop()
        else:
            break
        result["omitted"] = True


def serialize(result: dict[str, Any], mode, *, details=False, as_json=False, stats=False):
    """Measure the requested output before stats, including its final LF."""
    def encode():
        if as_json:
            return json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"
        return summary(result, mode, details)
    payload = encode()
    if stats:
        size = len(payload.encode("utf-8"))
        estimate = math.ceil(len(payload) / 4)
        if as_json:
            result["stats"] = {"payloadBytesBeforeStats": size, "estimatedTokens": estimate,
                               "estimateMethod": "ceil(unicode characters / 4), heuristic"}
            return encode()
        return payload + f"{size} bytes before stats · ~{estimate} tokens (chars/4) · cache {result['cache']}\n"
    return payload
