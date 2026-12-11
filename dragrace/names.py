"""Match the names used in progress tables, lip syncs and summaries to a season's cast."""

from __future__ import annotations

import re
import unicodedata

from slugify import slugify


def norm_name(name: str) -> str:
    """Case-, accent- and punctuation-insensitive form of a name."""
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class CastResolver:
    """Resolve a free-text name to one cast member's key.

    Tries, in order: exact normalised name or known alias; a unique cast member whose
    name starts with the given name; a unique cast member whose name contains it.
    Ambiguous or unknown names resolve to None and are recorded in `misses`.
    """

    def __init__(self, cast: dict[str, list[str]]):
        # cast: key -> names (billed name, article title, ...)
        self.cast = cast
        self.exact: dict[str, str | None] = {}
        for key, names in cast.items():
            for n in names:
                nn = norm_name(n)
                if not nn:
                    continue
                if nn in self.exact and self.exact[nn] != key:
                    self.exact[nn] = None  # ambiguous
                else:
                    self.exact[nn] = key
        self.misses: dict[str, int] = {}

    def add_alias(self, alias: str, key: str) -> None:
        self.exact.setdefault(norm_name(alias), key)

    def resolve(self, name: str) -> str | None:
        nn = norm_name(name)
        if not nn:
            return None
        if nn in self.exact:
            return self.exact[nn]
        prefix = {k for k, names in self.cast.items() for n in names if norm_name(n).startswith(nn + " ")}
        if len(prefix) == 1:
            return prefix.pop()
        contains = {k for k, names in self.cast.items() for n in names if f" {nn} " in f" {norm_name(n)} "}
        if len(contains) == 1:
            return contains.pop()
        reverse = {k for k, names in self.cast.items() for n in names if f" {norm_name(n)} " in f" {nn} "}
        if len(reverse) == 1:
            return reverse.pop()
        self.misses[name] = self.misses.get(name, 0) + 1
        return None

    def find_in_text(self, text: str) -> list[str]:
        """Cast keys mentioned in a passage of text, in order of first mention."""
        hay = f" {norm_name(text)} "
        hits: list[tuple[int, int, str]] = []
        for nn, key in self.exact.items():
            if key is None or len(nn) < 3:
                continue
            pos = hay.find(f" {nn} ")
            if pos >= 0:
                hits.append((pos, -len(nn), key))
        hits.sort()
        out: list[str] = []
        taken: list[tuple[int, int]] = []
        for pos, neg_len, key in hits:
            span = (pos, pos - neg_len)
            if any(a <= span[0] < b for a, b in taken):
                continue  # a longer name already covers this position
            taken.append(span)
            if key not in out:
                out.append(key)
        return out


# acts whose names contain a separator: kept whole
ONE_ACT = ["Tegan and Sara", "New & Jiew"]


def split_names(text: str) -> list[str]:
    """Split 'A, B and C' / 'A vs. B' / 'A & B' into names (ONE_ACT stay whole)."""
    text = re.sub(r"\(.*?\)", "", text)
    kept = {}
    for i, act in enumerate(ONE_ACT):
        if act in text:
            text = text.replace(act, f"\x00{i}\x00")
            kept[f"\x00{i}\x00"] = act
    parts = re.split(r"\s*(?:,|\bvs\.?|\band\b|\by\b|\bet\b|\be\b|&|\n|/)\s*", text)
    return [kept.get(p.strip(), p.strip(" .;:\"'")) for p in parts if p and p.strip(" .;:\"'")]


def fallback_id(name: str) -> str:
    return slugify(name)
