"""Northern Cyprus 2026: forecast vs result.

Inputs: the frozen forecast (outputs/trnc_2026_*.csv) and the unofficial count, entered by hand in
data/manual/trnc_2026_results.csv (district, party, seats) and trnc_2026_results_national.csv
(party, vote_share, seats). Headline numbers use the same definitions as the Spain analysis.
"""
from __future__ import annotations

import html
import math

import pandas as pd

from .. import config
from ..trnc import data as D
from . import trnc as T
from .spain import seat_allocation

E = html.escape
RESULTS = config.DATA_MANUAL / "trnc_2026_results.csv"
NATIONAL = config.DATA_MANUAL / "trnc_2026_results_national.csv"
COUNTED = "YSK unofficial count of all 998 ballot boxes, December 6–7"
PARTIES = ["CTP", "UBP", "YDP", "DP", "TDP", "HP"]


def _article(p: str) -> str:
    return "an" if p[0] == "8" or p in ("11%", "18%") else "a"


def available() -> bool:
    return RESULTS.exists() and NATIONAL.exists()


class Analysis:
    def __init__(self):
        parties, summ, dist = T.load()
        self.L = parties.set_index("party")
        self.summ = summ.set_index("outcome")["probability"]
        self.fc = seat_allocation(dist.rename(columns={"district": "province"}))      # the published map
        res = pd.read_csv(RESULTS)
        self.act = (res.pivot_table(index="district", columns="party", values="seats", aggfunc="sum")
                    .reindex(index=self.fc.index, columns=self.fc.columns).fillna(0).astype(int))
        assert int(self.act.values.sum()) == 50, self.act.values.sum()
        self.nat = pd.read_csv(NATIONAL).set_index("party")
        self.tot = self.act.sum()
        # same definitions as spain_results.Analysis
        self.off_point = int(0.5 * sum(abs(self.tot.get(k, 0) - round(self.L.at[k, "seats_mean"])) for k in PARTIES))
        self.off_pct = self.off_point / 50
        self.inside = sum(self.L.at[k, "seats_p10"] <= self.tot.get(k, 0) <= self.L.at[k, "seats_p90"] for k in PARTIES)
        self.map_right = int(sum(min(self.fc.at[d, k], self.act.at[d, k]) for d in self.fc.index for k in self.fc.columns))


# --------------------------------------------------------------------------------- assembly diagram

ROWS = [6, 8, 10, 12, 14]          # seats per arc, inner to outer: 50 in all
R0, R1, DOT, CY = 72, 160, 9.5, 250


def _positions():
    pos = []
    for i, n in enumerate(ROWS):
        r = R0 + i * (R1 - R0) / (len(ROWS) - 1)
        for j in range(n):
            pos.append((round(math.pi - j * math.pi / (n - 1), 6), r))
    return sorted(pos, key=lambda p: (-p[0], p[1]))      # left to right, inner seat first at ties


def _hemicycle(counts: dict, cx: float, label: str, aria: str) -> str:
    seq = [k for k in T.SPECTRUM for _ in range(int(counts.get(k, 0)))]
    pos = _positions()
    dots = "".join(f'<circle cx="{cx + r * math.cos(a):.1f}" cy="{CY - r * math.sin(a):.1f}" r="{DOT}" style="fill: var({T.COLOR[k]})"/>'
                   for k, (a, r) in zip(seq, pos))
    # gaps via dx, not spaces: trailing whitespace would count in the width and pull the centred line left
    shown = [k for k in T.SPECTRUM if counts.get(k, 0)]
    gap = " dx='10'"
    key = "".join(f'<tspan{gap if i else ""} style="fill: var({T.COLOR[k]})">{k} {int(counts[k])}</tspan>'
                  for i, k in enumerate(shown))
    return (f'<g aria-label="{E(aria)}">{dots}'
            f'<text class="hc-n" x="{cx}" y="{CY - 12}" style="fill: var(--ctp)">{int(counts["CTP"])}</text>'
            f'<text class="hc-sub" x="{cx}" y="{CY + 6}">CTP seats</text>'
            f'<text class="hc-lab" x="{cx}" y="{CY + 32}">{E(label)}</text>'
            f'<text class="hc-key" x="{cx}" y="{CY + 54}">{key}</text></g>')


def assembly_svg(A: Analysis) -> str:
    fc, act = A.fc.sum(), A.tot
    aria = lambda c: ", ".join(f"{k} {int(c[k])}" for k in T.SPECTRUM if c.get(k, 0))
    return ('<svg viewBox="0 70 760 260" role="img" aria-label="Seats in the 50-seat Assembly: our forecast beside the result">'
            + _hemicycle(fc, 190, "Our forecast, Nov 28", "Our forecast: " + aria(fc))
            + _hemicycle(act, 570, "Result, Dec 6", "Result: " + aria(act)) + "</svg>")


def assembly_figure(A: Analysis) -> str:
    return (f'<figure class="chart assembly">{assembly_svg(A)}'
            '<figcaption>One dot per seat, parties ordered from left to right. Forecast: the seats on our published map, '
            f'rounded so they add up to 50. Result: {COUNTED}.</figcaption></figure>')


# ------------------------------------------------------------------------------------------ sections

def _tiles(A: Analysis) -> str:
    ctp_fc = round(A.L.at["CTP", "seats_mean"])
    return (f'<div class="topline">'
            f'<div class="chance" style="--c: var(--ink)"><div class="n">{A.off_point} <span class="pcterr">({A.off_pct * 100:.1f}%)</span></div>'
            f'<div class="l">seats misallocated nationally, of 50 ({A.off_pct * 100:.1f}% seat error)</div></div>'
            f'<div class="chance" style="--c: var(--ctp)"><div class="n">{int(A.tot["CTP"]) - ctp_fc:+d}</div>'
            f'<div class="l">CTP seats against our forecast of {ctp_fc}</div></div></div>')


def page_section(A: Analysis | None = None) -> str:
    """Top of cyprus-north/2026/: the result against our forecast."""
    A = A or Analysis()
    t = A.tot
    return f"""
<h2>Our forecast and the result</h2>
<p class="lede">The CTP won {int(t['CTP'])} of 50 seats, one short of a majority; we forecast {round(A.L.at['CTP', 'seats_mean'])}. Every party's seat total landed inside our 80% range ({A.inside} of {len(PARTIES)}), and our district map placed {A.map_right} of 50 seats correctly.</p>
{_tiles(A)}
{assembly_figure(A)}
<p class="small">Votes: CTP {A.nat.at['CTP', 'vote_share']:.1f}% (we forecast {A.L.at['CTP', 'vote_mean']:.1f}%), UBP {A.nat.at['UBP', 'vote_share']:.1f}% ({A.L.at['UBP', 'vote_mean']:.1f}%). Our biggest miss was the YDP, at {A.nat.at['YDP', 'vote_share']:.1f}% against {A.L.at['YDP', 'vote_mean']:.1f}%. Results: {COUNTED}; they become final when the YSK certifies them.</p>
"""


def home_feature(site) -> str:
    A = Analysis()
    t = A.tot
    return f"""
<section class="feature">
  <div>
    <h2 style="margin-top:0">Northern Cyprus: the CTP wins {int(t['CTP'])} of 50 seats</h2>
    <p class="lede">Our final forecast had the CTP at {round(A.L.at['CTP', 'seats_mean'])} seats and gave it {_article(T.pct(A.summ['CTP majority alone (>=26)']))} {T.pct(A.summ['CTP majority alone (>=26)'])} chance of a majority. It misallocated {A.off_point} of 50 seats nationally ({A.off_pct * 100:.1f}%), and every party finished inside its 80% range.</p>
    <p class="when">Unofficial result, all ballot boxes counted.</p>
    <p><a class="btn" href="{site.href('cyprus-north/2026/', 0)}">See the results and our forecast</a></p>
  </div>
  {_tiles(A)}
</section>
<section style="padding-bottom: 32px; border-bottom: 1px solid var(--rule)">{assembly_figure(A)}</section>"""
