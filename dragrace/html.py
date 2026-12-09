"""Helpers for Parsoid HTML: sections, cleaned text and rowspan/colspan-expanded tables."""

from __future__ import annotations

import copy
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import unquote

from bs4 import BeautifulSoup, Tag

_WS = re.compile(r"\s+")


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def clean_text(el: Tag | str | None) -> str:
    """Visible text without footnote markers, with whitespace and unicode normalised."""
    if el is None:
        return ""
    if isinstance(el, Tag):
        el = copy.copy(el)
        for sup in el.find_all("sup"):
            sup.decompose()
        for style in el.find_all(["style", "link"]):
            style.decompose()
        el = el.get_text(" ")
    text = unicodedata.normalize("NFC", el).replace("\xa0", " ")
    text = re.sub(r"\[\s*(\d+|[a-z]|note \d+|lower-alpha \d+)\s*\]", "", text)
    text = _WS.sub(" ", text).strip()
    # get_text(" ") leaves spaces before punctuation and inside quotes/brackets
    text = re.sub(r"\s+([,.;:!?)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r'"\s+(.*?)\s+"', r'"\1"', text)
    return text


def wiki_title(a: Tag) -> str | None:
    """Article title an <a> points to, or None for red links, anchors and external links."""
    href = a.get("href", "")
    if not href.startswith("./") or "redlink=1" in href or "action=edit" in href:
        return None
    if "mw-selflink-fragment" in (a.get("class") or []):
        return None
    title = unquote(href[2:].split("#")[0]).replace("_", " ")
    return title or None


def wiki_links(el: Tag | None) -> list[str]:
    if el is None:
        return []
    out = []
    for a in el.find_all("a"):
        if a.find_parent("sup"):
            continue
        if (t := wiki_title(a)) and t not in out:
            out.append(t)
    return out


def sections(soup: BeautifulSoup) -> list[tuple[str, Tag]]:
    """(heading text, <section>) for every h2/h3 section, in document order."""
    out = []
    for sec in soup.find_all("section"):
        h = sec.find(["h2", "h3"], recursive=False)
        if h is not None:
            out.append((clean_text(h), sec))
    return out


def find_section(soup: BeautifulSoup, *predicates) -> Tag | None:
    """First section whose lower-cased, de-hyphenated heading satisfies any predicate."""
    for title, sec in sections(soup):
        norm = title.lower().replace("-", " ")
        for p in predicates:
            if (p(norm) if callable(p) else norm == p):
                return sec
    return None


def own_tables(sec: Tag, cls: str = "wikitable") -> list[Tag]:
    """wikitables that belong to this section and not to a nested subsection."""
    return [t for t in sec.find_all("table", class_=cls) if t.find_parent("section") is sec]


@dataclass
class Cell:
    el: Tag
    is_header: bool
    origin: tuple[int, int]  # (row, col) of the real cell this slot was spanned from

    @property
    def text(self) -> str:
        return clean_text(self.el)

    @property
    def links(self) -> list[str]:
        return wiki_links(self.el)

    @property
    def style(self) -> str:
        return (self.el.get("style") or "").lower()


def table_grid(table: Tag) -> list[list[Cell | None]]:
    """Expand a table into a rectangular grid, repeating spanned cells in every slot."""
    grid: dict[tuple[int, int], Cell] = {}
    rows = [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]
    for r, tr in enumerate(rows):
        c = 0
        for td in tr.find_all(["td", "th"], recursive=False):
            while (r, c) in grid:
                c += 1
            rs = _span(td.get("rowspan"))
            cs = _span(td.get("colspan"))
            cell = Cell(td, td.name == "th", (r, c))
            for dr in range(rs):
                for dc in range(cs):
                    grid.setdefault((r + dr, c + dc), cell)
            c += cs
    if not grid:
        return []
    n_rows = max(r for r, _ in grid) + 1
    n_cols = max(c for _, c in grid) + 1
    return [[grid.get((r, c)) for c in range(n_cols)] for r in range(n_rows)]


def _span(v) -> int:
    try:
        return max(1, min(int(str(v).strip()), 100))
    except (TypeError, ValueError):
        return 1


def header_rows(grid: list[list[Cell | None]]) -> int:
    """Number of leading rows made only of <th> cells."""
    n = 0
    for row in grid:
        if row and all(c is None or c.is_header for c in row):
            n += 1
        else:
            break
    return n
