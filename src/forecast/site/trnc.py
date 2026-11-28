"""Northern Cyprus (TRNC) 2026 page: same map format as Spain (one dot per seat, colored by party)."""
from __future__ import annotations

import html
import json
from datetime import date
from pathlib import Path

import pandas as pd

from .. import config
from ..trnc import data as D
from . import svg
from .spain import seat_allocation

E = html.escape
COLOR = {"CTP": "--ctp", "UBP": "--ubp", "YDP": "--ydp", "DP": "--dp", "TDP": "--tdp", "HP": "--hp"}
NAME = {"CTP": "Republican Turkish Party (CTP)", "UBP": "National Unity Party (UBP)", "YDP": "Rebirth Party (YDP)",
        "DP": "Democratic Party (DP)", "TDP": "Communal Democracy Party (TDP)", "HP": "People's Party (HP)"}
SPECTRUM = ["TDP", "CTP", "HP", "DP", "UBP", "YDP"]  # left to right, for dots and the seat bar
# dot grid per district: (columns, dx, dy) where dx, dy nudge the grid off the centroid; label goes below
LAYOUT = {"Lefkoşa": (4, 0, 0), "Gazimağusa": (4, 0, 0), "Girne": (6, 0, -4), "İskele": (5, 0, 0),
          "Güzelyurt": (3, 0, 0), "Lefke": (2, 0, 0)}
PITCH, R = 12.0, 4.8
BAR_H = 96
_G = None


def pct(p: float) -> str:
    return ">99%" if p >= 0.995 else "<1%" if p <= 0.005 else f"{p * 100:.0f}%"


def _geo():
    global _G
    if _G is None:
        _G = json.loads(Path(__file__).with_name("trnc_districts.json").read_text(encoding="utf-8"))
    return _G


def load():
    o = config.OUTPUTS
    return (pd.read_csv(o / "trnc_2026_parties.csv"), pd.read_csv(o / "trnc_2026_summary.csv"),
            pd.read_csv(o / "trnc_2026_districts.csv"))


def dominance_fill(party: str, frac: float) -> str:
    strength = 100 if frac >= 0.65 else 75 if frac >= 0.5 else 50 if frac >= 0.35 else 28
    return f"color-mix(in oklab, var({COLOR[party]}) {strength}%, var(--map-none))"


def _dots(parties, x0, y0, cols):
    n = len(parties)
    cols = max(1, min(cols, n))
    rows = -(-n // cols)
    out = []
    for i, k in enumerate(parties):
        row, col = divmod(i, cols)
        in_row = cols if row < rows - 1 else n - cols * (rows - 1)
        x = x0 - (cols - 1) * PITCH / 2 + col * PITCH + (cols - in_row) * PITCH / 2
        y = y0 - (rows - 1) * PITCH / 2 + row * PITCH
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R}" style="fill: var({COLOR[k]})"/>')
    return "".join(out), y0 + (rows - 1) * PITCH / 2


def seat_map(dist: pd.DataFrame):
    G = _geo()
    W, H = G["width"], G["height"]
    prov = dist.rename(columns={"district": "province"})
    alloc = seat_allocation(prov)
    out = [f'<svg viewBox="0 12 {W} {H - 12 + BAR_H}" role="img" aria-label="Map of Northern Cyprus\'s six '
           f'electoral districts with one dot per seat, colored by party, and seat totals">',
           f'<clipPath id="cyframe"><rect x="0" y="0" width="{W}" height="{H - 8}"/></clipPath>',
           f'<path class="ctx" clip-path="url(#cyframe)" d="{G["context"]}"/>']
    shapes, dots = [], []
    for dn, geo in G["districts"].items():
        a = alloc.loc[dn]
        g = prov[prov.province == dn].set_index("party")
        M = D.DISTRICT_SEATS[dn]
        lead = g.seats_mean.idxmax()  # shade by average seats, not the rounded dots, so ties don't decide it
        top = g[g.seats_mean >= 0.3].sort_values("seats_mean", ascending=False)
        lines = "".join(f'<span style="--c: var({COLOR[p]})"><em>{p}</em>{r.seats_mean:.1f}</span>' for p, r in top.iterrows())
        tip = f"<b>{E(dn)} · {M} seats</b><small>Average seats in our simulations:</small>{lines}"
        aria = f"{dn}, {M} seats: " + ", ".join(f"{k} {v}" for k, v in a[a > 0].sort_values(ascending=False).items())
        attrs = f'tabindex="0" data-tip="{E(tip)}" aria-label="{E(aria)}"'
        shapes.append(f'<path class="st" {attrs} d="{geo["d"]}" style="fill: {dominance_fill(lead, g.at[lead, "seats_mean"] / M)}"/>')
        cols, dx, dy = LAYOUT[dn]
        seq = [k for k in SPECTRUM for _ in range(int(a.get(k, 0)))]
        d_svg, ybot = _dots(seq, geo["cx"] + dx, geo["cy"] + dy, cols)
        dots.append(d_svg + f'<text class="dlab" x="{geo["cx"] + dx:.1f}" y="{ybot + R + 12:.1f}">{E(dn)} · {M}</text>')
    out += shapes
    out.append('<g class="dots">' + "".join(dots) + "</g>")
    tot = alloc.sum()
    x0, x1, y = 20, W - 20, H + 30
    scale = (x1 - x0) / 50
    x = x0
    out.append(f'<g class="nbar"><text class="ttl" x="{x0}" y="{H + 14}">Seats in the map, all 50</text>')
    for k in SPECTRUM:
        n = int(tot.get(k, 0))
        if n:
            w = n * scale
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{max(w - 2, 1):.1f}" height="26" style="fill: var({COLOR[k]})"><title>{k}: {n}</title></rect>')
            if w >= 26:
                out.append(f'<text class="n" x="{x + w / 2 - 1:.1f}" y="{y + 18}">{n}</text>')
            x += w
    mx = x0 + 26 * scale - 1
    out.append(f'<line class="maj" x1="{mx:.1f}" x2="{mx:.1f}" y1="{y - 8}" y2="{y + 34}"/>'
               f'<text class="majl" x="{mx:.1f}" y="{y + 48}">26 for a majority</text></g></svg>')
    return "".join(out), tot


def map_figure(dist: pd.DataFrame) -> str:
    svg_, tot = seat_map(dist)
    key = "".join(f'<li style="--c: var({COLOR[k]})"><i></i>{k} <b>{int(tot[k])}</b></li>' for k in SPECTRUM if tot.get(k, 0) > 0)
    steps = "".join(f'<span class="step" style="background: {dominance_fill("CTP", f)}"></span>{lab}'
                    for f, lab in [(0.3, "under 35%"), (0.4, "35–50%"), (0.55, "50–65%"), (0.7, "65% or more")])
    return (f'<figure class="chart map esmap cymap" data-map>{svg_}<div class="tip" aria-hidden="true"></div>'
            f'<ul class="seatkey">{key}</ul>'
            f'<p class="small certainty">District shading, the leading party\'s share of the seats: {steps}</p>'
            '<figcaption>One dot per seat. Districts are shaded in the color of the '
            'party with the most seats. Select a district for its average seats by party. '
            'District boundaries © OpenStreetMap contributors (ODbL); rest of Cyprus: Natural Earth (public domain).'
            '</figcaption></figure>')


def polls_table() -> str:
    p = D.polls(include_only=False).sort_values("end", ascending=False)
    cell = lambda v: "" if pd.isna(v) else f"{v:.1f}"
    MUTED, NOTUSED = ' class="muted"', ' <span class="range">(not used)</span>'
    rows = "".join(
        f"<tr{'' if r.include else MUTED}><td>{E(r.pollster)}{'' if r.include else NOTUSED}</td>"
        f"<td>{svg.nice_date(r.end.date().isoformat())}</td><td class='num hide-sm'>{'' if pd.isna(r.n) else f'{r.n:,.0f}'}</td>"
        + "".join(f"<td class='num'>{cell(getattr(r, k))}</td>" for k in ["CTP", "UBP", "YDP", "DP", "TDP", "HP"]) + "</tr>"
        for r in p.itertuples())
    return ("<div class='tablewrap'><table><thead><tr><th>Pollster</th><th>Field end</th><th class='num hide-sm'>Sample</th>"
            + "".join(f"<th class='num'>{k}</th>" for k in ["CTP", "UBP", "YDP", "DP", "TDP", "HP"])
            + "</tr></thead><tbody>" + rows + "</tbody></table></div>"
            "<p class='small'>Shares of respondents who named a party. Blank cells were not published. "
            "The unattributed table and the CTP-commissioned METRON poll are listed for completeness but not used.</p>")


def build(site, asof: str | None = None) -> dict:
    parties, summ, dist = load()
    asof = asof or (parties["asof"].iat[0] if "asof" in parties else date.today().isoformat())
    s = summ.set_index("outcome")["probability"]
    p_maj, p_left = s["CTP majority alone (>=26)"], s["CTP + TDP + HP >= 26"]
    p_right, p_first = s["UBP + YDP + DP >= 26"], s["CTP largest party"]

    rows = "".join(
        f"<tr><td><span class='dot' style='--c: var({COLOR[r.party]})'></span>{E(NAME[r.party])}</td>"
        f"<td class='num'>{r.vote_mean:.1f}% <span class='range'>{r.vote_p10:.1f}–{r.vote_p90:.1f}</span></td>"
        f"<td class='num'><b>{r.seats_median:.0f}</b> <span class='range'>{r.seats_p10:.0f}–{r.seats_p90:.0f}</span></td>"
        f"<td class='num'>{pct(r.p_threshold)}</td></tr>"
        for r in parties.sort_values("seats_mean", ascending=False).itertuples())
    party_tbl = ("<div class='tablewrap'><table><thead><tr><th>Party</th><th class='num'>Vote share <span class='range'>80% range</span></th>"
                 "<th class='num'>Seats <span class='range'>80% range</span></th><th class='num'>Clears 5%</th></tr></thead><tbody>"
                 + rows + "</tbody></table></div>")
    combos = "".join(f"<tr><td>{E(o.replace('>=', '≥'))}</td><td class='num'>{pct(v)}</td></tr>" for o, v in s.items())
    combo_tbl = ("<div class='tablewrap'><table><thead><tr><th>Outcome</th><th class='num'>Chance</th></tr></thead><tbody>"
                 + combos + "</tbody></table></div>")
    drow = []
    for dn, g in dist.groupby("district", sort=False):
        g = g[g.seats_mean >= 0.05].sort_values("seats_mean", ascending=False)
        pills = "".join(f"<span><span class='dot' style='--c: var({COLOR[r.party]})'></span>{r.party} {r.seats_mean:.1f}</span>" for r in g.itertuples())
        drow.append(f"<tr><td>{E(dn)}</td><td class='num'>{D.DISTRICT_SEATS[dn]}</td><td><div class='pills'>{pills}</div></td></tr>")
    dist_tbl = ("<div class='tablewrap'><table><thead><tr><th>District</th><th class='num'>Seats</th><th>Average seats by party</th></tr></thead><tbody>"
                + "".join(drow) + "</tbody></table></div>")
    fig = map_figure(dist)
    body = f"""
<h1>Northern Cyprus parliamentary election, December 6, 2026</h1>
<p class="lede">Forecast for the 50-seat Assembly of the Republic of the Turkish Republic of Northern Cyprus, which only Turkey recognizes. A party needs 5% of the national vote to win seats, and a government needs 26 votes.</p>
<div class="notice"><strong>Updated {svg.nice_date(asof, True)}.</strong> This is our final forecast unless new polls are published before December 6.</div>
<div class="topline">
  <div class="chance" style="--c: var(--ctp)"><div class="n">{pct(p_first)}</div><div class="l">chance the CTP wins the most seats</div></div>
  <div class="chance" style="--c: var(--ctp)"><div class="n">{pct(p_maj)}</div><div class="l">chance the CTP wins 26 seats on its own</div></div>
  <div class="chance" style="--c: var(--ubp)"><div class="n">{pct(p_right)}</div><div class="l">chance UBP, YDP and DP together win 26 or more</div></div>
</div>
<h2>The forecast, seat by seat</h2>
<p class="prose">Each simulation draws a national result from the polls, spreads it across the six districts, and allocates each district's seats with the D'Hondt method among parties above 5% nationally.</p>
{fig}
<h2>Parties</h2>
{party_tbl}
<p class="small">Ranges cover the middle 80% of 20,000 simulations. Shares exclude the smallest lists (TAM, Independence Path and independents), which are not near the threshold.</p>
<h2>Who can reach 26?</h2>
{combo_tbl}
<p class="small">These are seat counts, not predictions of who would govern with whom. The YDP left the UBP-led government in September 2026.</p>
<h2>Districts</h2>
{dist_tbl}
<h2>The polls disagree</h2>
<p class="prose">CMIRS and Detay put the CTP more than 20 points ahead; Demo Ajans and Gezici put the gap at 2 to 4 points. The model treats each pollster's lean as unknown and estimates how large such leans are from the polls themselves, so the forecast sits between the two groups. If the polls understate the CTP the way they understated Tufan Erhürman in the 2025 presidential election, its chance of a majority would be about twice as high.</p>
{polls_table()}
<p><a href="{site.href('methodology/', 2)}#trnc">How the Northern Cyprus model works</a></p>
"""
    site.page("cyprus-north/2026/", "Northern Cyprus 2026 election forecast | Machine Learning Winds",
              "Forecast of the December 6, 2026 Northern Cyprus parliamentary election: seats by party and district, and the chance of a 26-seat majority.",
              body, "cy")
    return {"map": fig, "p_maj": p_maj, "p_first": p_first, "p_right": p_right}
