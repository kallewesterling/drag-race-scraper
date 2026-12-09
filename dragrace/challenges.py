"""Heuristic challenge-type labels from the main-challenge description.

Keyword rules, first match wins. Good enough to group challenges for analysis; check
`episodes.main_challenge` against `episodes.challenge_type` before relying on a label.
"""

from __future__ import annotations

import re

RULES: list[tuple[str, str]] = [
    ("snatch_game", r"snatch game|snatch|celebrity impersonation|impersonat"),
    ("makeover", r"makeover|make over|transform .* into|drag (daughters|sisters|family)|into (their|her) drag"),
    ("ball", r"\bball\b"),
    ("rusical", r"rusical|musical"),
    ("roast", r"\broast"),
    ("talent_show", r"talent show|variety show|talent extravaganza|variety extravaganza|lip.?sync.*smackdown"),
    ("music", r"girl groups?|\bverses?\b|record .* song|\brap\b|\bsing(ing|s)?\b|\brecord(ing)?\b|music video|pop group"),
    ("comedy", r"stand.?up|comedy|comedic|improv|talk show|panel show|game show|sketch|joke|roast|parody"),
    ("acting", r"act(ing)? in|acting|film|movie|sitcom|soap|telenovela|scene|horror|play\b|theatre|theater|"
               r"commercial|infomercial|trailer|episode of|drama"),
    ("design", r"design|sew|construct|create .*(outfit|look|gown|garment)|made (out|entirely) of|"
               r"from (materials|scratch|items)|couture|fashion"),
    ("dance", r"danc|choreograph|cheerlead|routine"),
    ("branding", r"brand|advert|campaign|pitch|business|product|perfume|marketing"),
    ("lip_sync", r"lip.?sync"),
    ("photo_shoot", r"photo ?shoot|photograph|pose"),
]
_COMPILED = [(name, re.compile(p, re.I)) for name, p in RULES]


def challenge_type(description: str | None) -> str | None:
    if not description:
        return None
    for name, pat in _COMPILED:
        if pat.search(description):
            return name
    return "other"
