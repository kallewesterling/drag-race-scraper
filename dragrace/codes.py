"""Map the per-season placement codes of progress tables onto one shared vocabulary.

Every season page has a legend ("TOP2 indicates that the contestant won the challenge,
but lost the Lip Sync for Your Legacy."), and the same code can mean different things
in different seasons. So a code is classified from its legend description where there
is one, and from a default table where there is not. The raw code and description are
kept in the output so every mapping can be audited.

Outcomes (see SCHEMA.md):
    competitive, best to worst:  win, high, safe, low, bottom, eliminated
    end of season:               winner, runner_up
    leaving otherwise:           quit, withdrew, disqualified
    not competing that episode:  guest, returned, returned_lost, absent
    anything else:               other
"""

from __future__ import annotations

import re
from dataclasses import dataclass

COMPETITIVE = ["win", "high", "safe", "low", "bottom", "eliminated"]

# Used when the season has no legend entry for the code.
DEFAULTS: dict[str, str] = {
    "WIN": "win", "BWIN": "win", "CW": "win",
    "HIGH": "high", "RW": "high", "TOP": "high",
    "SAFE": "safe", "STAY": "safe", "ADV": "safe", "BYE": "safe", "BLK": "safe", "CUT": "safe",
    "IMM": "safe", "NOM": "safe",
    "LOW": "low", "BVR": "low", "BGT": "low", "BDT": "low", "CT": "low", "COIN": "low", "HRT": "low",
    "WDN": "low", "RSU": "low", "BLT": "low", "SAVE": "low",
    "BTM": "bottom", "BTM2": "bottom", "BTM3": "bottom", "DUEL": "bottom", "MVQ": "bottom",
    "CWB": "bottom", "LOT": "bottom",  # mx-lr-01: eliminated, then saved by the Lotería twist
    "ELIM": "eliminated", "ELIMINATED": "eliminated", "CWEL": "eliminated",
    "WINNER": "winner", "RUNNER-UP": "runner_up", "R-UP": "runner_up", "RUNNERS-UP": "runner_up",
    "QUIT": "quit", "WDR": "withdrew", "DISQ": "disqualified",
    "MOLE": "withdrew",  # du-vtw-01: Raven, a planted mole, left once revealed
    "GUEST": "guest", "JUROR": "guest",
    "IN": "returned", "CBQ": "returned",
    "LOSS": "returned_lost", "OUT": "returned_lost",
    "†": "absent", "TBA": "absent", "": "absent",
}

# Season awards that appear in a cell instead of a placement (mostly in the finale column).
AWARD_RE = re.compile(r"^(MISS\b|MISTER\b|MC$|MHQ$|MMU$|MLL$|FF$|GB$|GCB$|LC$|LMP$|LPT$|DPS$|SDADHH$|GLSA$|QFG$|DD$|TSW$|FAME$)")

# (pattern on the legend description, outcome); first match wins.
DESCRIPTION_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bquit\b"), "quit"),
    (re.compile(r"\b(removed|withdr[ae]w|forced to withdraw)\b"), "withdrew"),
    (re.compile(r"\bdisqualified\b"), "disqualified"),
    (re.compile(r"passed away"), "absent"),
    (re.compile(r"eliminated,? but (was )?saved"), "bottom"),
    (re.compile(r"won the maxi challenge.*worst.*eliminated|eliminated.*won the maxi"), "eliminated"),
    (re.compile(r"won the maxi challenge.*worst.*(bottom|elimination)"), "bottom"),
    (re.compile(r"best performing.*lost the lip.?sync"), "high"),
    (re.compile(r"(won|winning) (both )?the (maxi |main |first )?challenge|won the immunity|won both the maxi"), "win"),
    (re.compile(r"won the runway challenge|was in the top\b"), "high"),
    (re.compile(r"returned to vote"), "guest"),
    (re.compile(r"(^the eliminated contestant (?!won)|not voted to return|not chosen to re-enter|did not re-enter|"
                r"did not return|not selected to return|returned to win re-entry.*lost|lost the lalaparuza)"),
     "returned_lost"),
    (re.compile(r"re-?entered|re-?entry into|chosen to re-enter|chosen as the comeback|selected to return"),
     "returned"),
    (re.compile(r"saved (themself |themselves )?(from|thanks)|was saved by|saving"), "low"),
    (re.compile(r"lost the initial lip sync|up for elimination|was in the bottom|nominated to compete in the next"),
     "bottom"),
    (re.compile(r"\b(was|were) eliminated\b|\beliminated\.$"), "eliminated"),
    (re.compile(r"won (a|one of the|their|the) .*lip.?sync|advanced|bye|declared safe|immune|blocked|cut off|"
                r"earned enough points"), "safe"),
]


@dataclass(frozen=True)
class Placement:
    code: str
    description: str | None
    outcome: str
    won_challenge: bool
    in_bottom: bool
    award: str | None


def parse_legend(texts: list[str]) -> dict[str, str]:
    """'TOP2 indicates that ...' lines -> {code: description}."""
    out: dict[str, str] = {}
    for t in texts:
        m = re.match(r"^(.+?)\s+(?:\((.*?)\)\s+)?indicates?\s+(?:that\s+)?(.*)$", t)
        if not m:
            continue
        for code in m.group(1).split("/"):
            out.setdefault(code.strip(), m.group(3).strip())
    return out


def classify(code: str, description: str | None, season_format: str, cell_style: str = "") -> Placement:
    key = code.strip().upper()
    desc = (description or "").lower()

    award = code if AWARD_RE.match(key) else None
    outcome = None
    if award:
        outcome = "guest"
    elif key in {"WIN", "SAFE", "BTM", "ELIM", "ELIMINATED", "GUEST", "WINNER", "RUNNER-UP", "R-UP", ""}:
        outcome = DEFAULTS[key]  # stable everywhere; legends only restate them
    elif desc:
        for pat, out in DESCRIPTION_RULES:
            if pat.search(desc):
                outcome = out
                break
    if outcome is None:
        if key in {"TOP2", "TOP3", "BTOP"}:
            # In All Stars and versus formats the top queens won the challenge and lip sync for
            # the win; in main seasons TOP2 is the runner-up of a lip sync for the win.
            outcome = "high" if season_format == "main" else "win"
        else:
            outcome = DEFAULTS.get(key, "other")

    won = outcome == "win" or bool(re.search(r"won (both )?the (maxi |main )?challenge", desc)) or key in {"CWB", "CWEL"}
    if outcome == "high" and "best performing" in desc:
        won = False
    if key == "" and "darkgr" not in cell_style and not cell_style:
        outcome = "absent"
    return Placement(code, description, outcome, won, outcome in {"bottom", "eliminated"}, award)
