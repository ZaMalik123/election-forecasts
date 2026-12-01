"""Spain 2026: forecast vs result.

Builds the results analysis shown at the top of spain/2026/, with an interactive map in the style of the forecast map,
and a shareable poster image. Inputs: the frozen forecast (outputs/spain_2026_provinces.csv,
spain_2026_latest_parties.csv) and the provisional count (outputs/spain_2026_results_provinces.csv:
province, party, seats, votes, share, valid, source_label; model province names and party keys, UPN in PP).
"""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from .. import config
from . import spain as S
from . import svg

E = html.escape

RESULTS = "spain_2026_results_provinces.csv"
PNG_NAME = "spain-2026-forecast-vs-result.png"
COUNTED = "99.99% counted, provisional count of November 29–30"
SOURCE = "Ministry of the Interior provisional count, via Datadista"


def available() -> bool:
    return (config.OUTPUTS / RESULTS).exists()


def load():
    out = config.OUTPUTS
    prov = pd.read_csv(out / "spain_2026_provinces.csv")
    latest = pd.read_csv(out / "spain_2026_latest_parties.csv")
    blocs = pd.read_csv(out / "spain_2026_latest_blocs.csv")
    res = pd.read_csv(out / RESULTS)
    return prov, latest, blocs, res


class Analysis:
    """Everything the page and the poster need, computed once."""

    def __init__(self):
        prov, latest, blocs, res = load()
        self.prov, self.latest, self.blocs, self.res = prov, latest, blocs, res
        self.fc = S.seat_allocation(prov)                                  # forecast map, whole seats
        a = res.pivot_table(index="province", columns="party", values="seats", aggfunc="sum").fillna(0)
        self.act = a.reindex(index=self.fc.index, columns=self.fc.columns, fill_value=0).astype(int)
        assert int(self.act.values.sum()) == 350, self.act.values.sum()
        sh = res.groupby(["province", "party"])["share"].sum()
        self.stood = set(zip(res["province"], res["party"]))
        self.prov = prov.assign(actual_share=[sh.get((p, k), 0.0) for p, k in zip(prov["province"], prov["party"])],
                                actual_seats=[int(self.act.at[p, k]) if k in self.act.columns else 0
                                              for p, k in zip(prov["province"], prov["party"])])
        self.L = latest.set_index("party")
        self.tot = self.act.sum()
        nat_votes = res.groupby("party")["votes"].sum()
        self.nat_share = nat_votes / res.drop_duplicates("province")["valid"].sum()
        self.moved = (self.act - self.fc).clip(lower=0).sum(1).astype(int)        # per province
        # headline numbers, same definitions as the backtest
        self.off_point = int(0.5 * sum(abs(self.tot.get(k, 0) - round(self.L.at[k, "seats_mean"])) for k in self.L.index))
        self.off_pct = self.off_point / 350
        self.inside = sum(self.L.at[k, "seats_p10"] <= self.tot.get(k, 0) <= self.L.at[k, "seats_p90"] for k in self.L.index)
        p = self.prov
        ps = p[[(a, b) in self.stood for a, b in zip(p.province, p.party)]]
        self.share_inside = float(((ps.actual_share >= ps.share_p10) & (ps.actual_share <= ps.share_p90)).mean())

    def changed_dicts(self, provn):
        a, f = self.act.loc[provn], self.fc.loc[provn]
        d = a - f
        return {k: int(v) for k, v in d[d != 0].items()}


# ------------------------------------------------------------------------------------------ map

# Province fill: correct provinces are a solid gray that stands out from the page; misses run light to deep amber.
OFF_STEPS = [(0, "var(--res-ok)", "matched"), (1, "var(--res-1)", "1 seat off"), (2, "var(--res-2)", "2"),
             (3, "var(--res-3)", "3 or more")]


def off_fill(n: int) -> str:
    fill = OFF_STEPS[0][1]
    for k, f, _ in OFF_STEPS:
        if n >= k:
            fill = f
    return fill


def _dots(items, x0, y0, cols, pitch, r, center=True):
    """Like spain._dots; items are (party, changed) and seats won beyond the forecast map get a dark ring."""
    n = len(items)
    cols = max(1, min(cols, n))
    rows = -(-n // cols)
    out = []
    for i, (k, changed) in enumerate(items):
        row, col = divmod(i, cols)
        in_row = cols if row < rows - 1 else n - cols * (rows - 1)
        off = (cols - in_row) * pitch / 2 if center else 0
        if center:
            x = x0 - (cols - 1) * pitch / 2 + col * pitch + off
            y = y0 - (rows - 1) * pitch / 2 + row * pitch
        else:
            x, y = x0 + col * pitch + off, y0 + row * pitch
        cls = ' class="chg"' if changed else ""
        out.append(f'<circle{cls} cx="{x:.1f}" cy="{y:.1f}" r="{r}" style="fill: var({S.COLOR[k]})"/>')
    return "".join(out)


def seat_items(act_row: pd.Series, fc_row: pd.Series):
    items = []
    for k in S.SPECTRUM:
        a, f = int(act_row.get(k, 0)), int(fc_row.get(k, 0))
        items += [(k, False)] * min(a, f) + [(k, True)] * max(a - f, 0)
    return items


def _article(p: str) -> str:
    return "an" if p.lstrip("<>").startswith(("8", "11", "18")) else "a"


def _pp(v: float) -> str:
    return f"{v * 100:.1f}"


def tooltip(A: Analysis, provn: str) -> str:
    g = A.prov[A.prov["province"] == provn].copy()
    M = int(g["seats"].iat[0])
    a, f = A.act.loc[provn], A.fc.loc[provn]
    g = g[(g["seats_mean"] >= 0.05) | (g["actual_seats"] > 0) | (g["actual_share"] >= 0.03)]
    g = g.sort_values(["actual_seats", "actual_share"], ascending=False)
    moved = int(A.moved[provn])
    if moved:
        d = A.changed_dicts(provn)
        gains = ", ".join(f"{S.name(k)} +{v}" for k, v in d.items() if v > 0)
        losses = ", ".join(f"{S.name(k)} −{-v}" for k, v in d.items() if v < 0)
        verdict = f'<small class="miss">{moved} seat{"s" if moved > 1 else ""} off our map: {E(gains)}; {E(losses)}</small>'
    else:
        verdict = '<small class="hit">Matched our forecast map exactly</small>'
    rows = []
    for r in g.itertuples():
        stood = (provn, r.party) in A.stood
        out = stood and not (r.share_p10 <= r.actual_share <= r.share_p90)
        dv = int(a.get(r.party, 0)) - int(f.get(r.party, 0))
        res_cell = _pp(r.actual_share) if stood else '<span>did not stand</span>'
        rows.append(f'<tr style="--c: var({S.COLOR[r.party]})"><th><i></i>{E(S.name(r.party))}</th>'
                    f'<td class="fc">{_pp(r.share_mean)}<span> {_pp(r.share_p10)}–{_pp(r.share_p90)}</span></td>'
                    f'<td class="{"out" if out else ""}">{res_cell}</td>'
                    f'<td class="fc">{r.seats_mean:.1f}</td>'
                    f'<td class="{"up" if dv > 0 else "dn" if dv < 0 else ""}"><b>{int(r.actual_seats)}</b></td></tr>')
    return (f'<b>{E(provn)} · {M} seat{"s" if M != 1 else ""}</b>{verdict}'
            '<table class="rt"><thead><tr><th></th><th>Forecast vote %<span> 80% range</span></th><th>Result</th>'
            '<th>Forecast seats</th><th>Won</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>"
            '<small>Vote shares in bold red fell outside our 80% range.</small>')


def result_map(A: Analysis, interactive: bool = True) -> str:
    G = S._geo()
    W, H = G["width"], G["height"]
    vb = f"0 {-S.TOP} {W + S.RIGHT} {H + S.TOP}"
    out = [f'<svg viewBox="{vb}" role="img" aria-label="Map of Spain\'s 52 constituencies with one dot per seat won, colored by party; '
           f'constituencies shaded by how many seats differed from the forecast">']
    shapes, dotlayer, boxes = [], [], []
    for provn, geo in G["provinces"].items():
        if provn not in A.act.index:
            continue
        a, f = A.act.loc[provn], A.fc.loc[provn]
        M = int(a.sum())
        moved = int(A.moved[provn])
        res_s = ", ".join(f"{S.name(k)} {int(v)}" for k, v in a[a > 0].sort_values(ascending=False).items())
        aria = f"{provn}, {M} seats. Result: {res_s}. " + (f"{moved} seats differed from the forecast." if moved else "Matched the forecast.")
        attrs = f'tabindex="0" aria-label="{E(aria)}"' + (f' data-tip="{E(tooltip(A, provn))}"' if interactive else "")
        items = seat_items(a, f)
        if provn in ("Ceuta", "Melilla"):
            x, y = geo["cx"], geo["cy"]
            k, chg = items[0]
            dotlayer.append(f'<g {attrs} class="city"><circle cx="{x}" cy="{y}" r="5" class="ring{" chg" if chg else ""}" style="fill: var({S.COLOR[k]})"/>'
                            f'<text x="{x + 9}" y="{y + 4}">{provn}</text></g>')
            continue
        shapes.append(f'<path class="st" {attrs} d="{geo["d"]}" style="fill: {off_fill(moved)}"/>')
        if provn in S.CALLOUTS:
            bx, by_, cols = S.CALLOUTS[provn]
            rows = -(-M // cols)
            bw, bh = max(cols * S.BPITCH + 10, len(provn) * 6.6 + 14 + (58 if moved else 0)), rows * S.BPITCH + 26
            ex = min(max(geo["cx"], bx), bx + bw)
            ey = min(max(geo["cy"], by_), by_ + bh)
            badge = f'<text class="mv" x="{bx + bw - 6:.0f}" y="{by_ + 14}">{moved} off</text>' if moved else ""
            boxes.append(f'<g class="callout" {attrs}><line x1="{geo["cx"]}" y1="{geo["cy"]}" x2="{ex:.1f}" y2="{ey:.1f}"/>'
                         f'<rect x="{bx}" y="{by_}" width="{bw:.0f}" height="{bh:.0f}" rx="4" style="fill: {off_fill(moved)}"/>'
                         f'<text x="{bx + 6}" y="{by_ + 14}">{E(provn)}</text>{badge}'
                         + _dots(items, bx + 5 + S.BPITCH / 2, by_ + 20 + S.BPITCH / 2, cols, S.BPITCH, S.BR, center=False) + "</g>")
        else:
            cols = {1: 1, 2: 2, 3: 3, 4: 2, 5: 3, 6: 3, 7: 4, 8: 4}.get(M, 4 if M <= 16 else 5)
            dotlayer.append(_dots(items, geo["cx"], geo["cy"], cols, S.PITCH, S.R))
    out += shapes
    out.append(f'<path class="inset" d="{G["inset"]}"/>')
    out.append('<g class="dots">' + "".join(dotlayer) + "</g>")
    out += boxes
    out.append("</svg>")
    return "".join(out)


def legend(A: Analysis) -> str:
    key = "".join(f'<li style="--c: var({S.COLOR[k]})"><i></i>{E(S.name(k))} <b>{int(A.tot[k])}</b></li>'
                  for k in S.SPECTRUM if A.tot.get(k, 0) > 0)
    steps = "".join(f'<span class="sw" style="background:{f}"></span>{lab}' for _, f, lab in OFF_STEPS)
    return (f'<ul class="seatkey">{key}</ul>'
            f'<p class="reslegend"><span><span class="ring"></span>seat won beyond our forecast map</span>'
            f'<span>Shading, seats that differed from our map:{steps}</span></p>')


def map_figure(A: Analysis) -> str:
    return (f'<figure class="chart map esmap resmap" data-map>{result_map(A)}<div class="tip wide" aria-hidden="true"></div>'
            f'{legend(A)}'
            '<figcaption>One dot per seat won, colored by party. A ringed dot is a seat the party won beyond what our forecast map '
            'gave it there. Constituencies are gray where the result matched our map seat for seat, and amber where seats '
            'changed hands, deeper for more seats. The forecast map rounds each party\'s average seats in 10,000 simulations '
            'per constituency, as on the forecast page. Select a constituency for forecast and actual vote shares and seats. '
            'Boundaries: Natural Earth (public domain).</figcaption></figure>')


# ------------------------------------------------------------------------------- party chart

ORDER = ["PP", "PSOE", "Vox", "ERC", "FA", "Bildu", "Junts", "AA", "FV", "PNV", "BNG", "CC", "SALF", "Podemos"]


def party_chart(A: Analysis) -> str:
    """One row per party: 80% range, forecast mean (tick) and the result (dot), square-root seat axis."""
    import math
    L = A.L
    rows = [k for k in ORDER if k in L.index]
    lab_w, num_w, W, rh, top = 150, 150, 904, 26, 30
    x0, x1 = lab_w + 10, W - num_w
    smax = 150
    sx = lambda v: x0 + (x1 - x0) * math.sqrt(max(v, 0) / smax)
    H = top + rh * len(rows) + 30
    o = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Forecast and actual seats for each party">']
    for t in (0, 2, 5, 10, 20, 50, 100, 150):
        x = sx(t)
        o.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{top - 6}" y2="{H - 26}"/>'
                 f'<text class="ax" x="{x:.1f}" y="{H - 10}">{t}</text>')
    o.append(f'<text class="hd" x="{x1 + 14}" y="{top - 12}">Forecast</text><text class="hd" x="{x1 + 84}" y="{top - 12}">Result</text>')
    for i, k in enumerate(rows):
        r = L.loc[k]
        y = top + i * rh + rh / 2
        a = int(A.tot.get(k, 0))
        m, lo, hi = r.seats_mean, r.seats_p10, r.seats_p90
        inside = lo <= a <= hi
        d = a - int(round(m))
        o.append(f'<g><title>{E(S.name(k))}: forecast {m:.0f} seats (80% range {lo:.0f}–{hi:.0f}), won {a}</title>'
                 f'<text class="pl" x="{lab_w}" y="{y + 4:.1f}">{E(S.name(k))}</text>'
                 f'<rect class="rng" x="{sx(lo):.1f}" y="{y - 6:.1f}" width="{max(sx(hi) - sx(lo), 3):.1f}" height="12" rx="6" style="fill: var({S.COLOR[k]})"/>'
                 f'<line class="mean" x1="{sx(m):.1f}" x2="{sx(m):.1f}" y1="{y - 9:.1f}" y2="{y + 9:.1f}"/>'
                 f'<circle class="act{"" if inside else " out"}" cx="{sx(a):.1f}" cy="{y:.1f}" r="6" style="fill: var({S.COLOR[k]})"/>'
                 f'<text class="v" x="{x1 + 14}" y="{y + 4:.1f}">{m:.0f}</text>'
                 f'<text class="v b" x="{x1 + 84}" y="{y + 4:.1f}">{a}</text>'
                 f'<text class="d {"neg" if d <= -3 else "pos" if d >= 3 else ""}" x="{x1 + 120}" y="{y + 4:.1f}">{"±0" if d == 0 else f"{d:+d}"}</text></g>')
    o.append("</svg>")
    return "".join(o)


# ------------------------------------------------------------------------------------- page

def analysis_section(site, A: "Analysis | None" = None) -> str:
    """The results analysis, placed at the top of spain/2026/ (depth 2)."""
    A = A or Analysis()
    L, tot = A.L, A.tot
    vox_fc, vox_act = L.at["Vox", "seats_mean"], int(tot["Vox"])
    bl = A.blocs.set_index("bloc")
    right_fc = bl.at["PP + Vox", "seats_mean"]
    right_act = int(tot["PP"] + tot["Vox"])
    n = len(L)
    vg = A.prov[A.prov.party == 'Vox']
    vox_below, vox_n = int((vg.actual_share < vg.share_mean).sum()), len(vg)

    prow = []
    for k in [k for k in ORDER if k in L.index]:
        r = L.loc[k]
        a = int(tot.get(k, 0))
        s = A.nat_share.get(k, float("nan"))
        prow.append(f"<tr><td><span class='dot' style='--c: var({S.COLOR[k]})'></span>{E(r['name'])}</td>"
                    f"<td class='num'>{S.share(r.share_mean)} <span class='range'>{r.share_p10 * 100:.1f}–{r.share_p90 * 100:.1f}</span></td>"
                    f"<td class='num'><b>{S.share(s)}</b></td>"
                    f"<td class='num'>{r.seats_mean:.0f} <span class='range'>{r.seats_p10:.0f}–{r.seats_p90:.0f}</span></td>"
                    f"<td class='num'><b>{a}</b></td></tr>")
    party_tbl = ("<div class='tablewrap'><table><thead><tr><th>Party</th><th class='num'>Forecast vote <span class='range'>80% range</span></th>"
                 "<th class='num'>Result</th><th class='num'>Forecast seats <span class='range'>80% range</span></th><th class='num'>Won</th></tr></thead><tbody>"
                 + "".join(prow) + "</tbody></table></div>")

    miss = A.moved[A.moved > 0].sort_values(ascending=False)
    mrow = []
    for provn, m in miss.items():
        d = A.changed_dicts(provn)
        gains = ", ".join(f"{S.name(k)} +{v}" for k, v in d.items() if v > 0)
        losses = ", ".join(f"{S.name(k)} −{-v}" for k, v in d.items() if v < 0)
        mrow.append(f"<tr><td>{E(provn)}</td><td class='num'>{int(A.act.loc[provn].sum())}</td><td class='num'><b>{m}</b></td>"
                    f"<td>{E(gains)}</td><td>{E(losses)}</td></tr>")
    miss_tbl = ("<div class='tablewrap'><table><thead><tr><th>Constituency</th><th class='num'>Seats</th><th class='num'>Off</th>"
                "<th>Won more than forecast</th><th>Won fewer</th></tr></thead><tbody>" + "".join(mrow) + "</tbody></table></div>")

    png = (f'<p class="download"><a href="{PNG_NAME}" download="{PNG_NAME}">Download this comparison as an image (PNG)</a>'
           ' <span class="small">Free to share with credit to Machine Learning Winds.</span></p>'
           if (site_dist() / "spain" / "2026" / PNG_NAME).exists() else "")

    body = f"""
<section id="results">
<div class='notice'><strong>Provisional result.</strong> {COUNTED} ({SOURCE}). Votes cast abroad are added in the official count on December 4–7, which can move a close seat; this page will be updated then.</div>
<div class="topline">
  <div class="chance" style="--c: var(--ink)"><div class="n">{A.off_point} <span class="pcterr">({A.off_pct * 100:.1f}%)</span></div><div class="l">seats misallocated nationally: {A.off_point} of 350, a {A.off_pct * 100:.1f}% seat error. Our backtest averaged about 18 (5.1%) the day before an election.</div></div>
  <div class="chance" style="--c: #1f6b3a"><div class="n">{A.inside} of {n}</div><div class="l">parties won a seat total inside our 80% range</div></div>
  <div class="chance" style="--c: var(--vox)"><div class="n">{vox_act - vox_fc:+.0f}</div><div class="l">Vox seats against our forecast: we expected {vox_fc:.0f}, it won {vox_act}</div></div>
</div>
<h2>How our forecast did, seat by seat</h2>
<p class="prose">The PP and Vox won {right_act} seats together (we forecast {right_fc:.0f}) and a majority, as we gave a {S.pct(bl.at['PP + Vox', 'p_majority'])} chance. The PP was the largest party, as we gave a {S.pct(L.at['PP', 'p_largest'])} chance. {int((A.moved == 0).sum())} of 52 constituencies matched our map seat for seat.</p>
{map_figure(A)}
{png}
<h2>Every party</h2>
<div class="pc">{party_chart(A)}</div>
<p class="small">Bar: our 80% range. Black tick: forecast average. Dot: seats won; a dark outline would mark a result outside the range. Square-root scale so small parties stay readable.</p>
{party_tbl}
<p class="small">The PP includes UPN, which ran on joint lists in Navarre, as in the model. Vote shares are of valid votes, including blank ballots.</p>
<h2>Where seats changed hands</h2>
<p class="prose">By constituency, {int(A.moved.sum())} seats went to a different party than our map showed, more than the {A.off_point} nationally because some local misses cancel out: a seat Vox lost in one province and the PP gained in another counts twice here but nets out in the national totals.</p>
{miss_tbl}
<h2>What we take from it</h2>
<div class="prose">
<p><strong>The national vote was close, except on the right.</strong> The PSOE came in almost exactly on our average. The miss was about two points of vote moving from Vox to the PP, in the same direction almost everywhere: Vox finished below our average in {vox_below} of {vox_n} constituencies. That pattern points to a late swing or an error common to the polls rather than to geography. Our Vox average was already below the published poll averages.</p>
<p><strong>Constituency ranges were too narrow.</strong> Only {A.share_inside * 100:.0f}% of party vote shares by constituency fell inside our 80% ranges there, while the national seat ranges were, if anything, a little wide. The province shocks, estimated from the 2015–2023 swings, understate how unevenly the vote moved this time.</p>
<p><strong>The largest local misses have specific causes.</strong> In Soria and Teruel, the local platforms that won big shares in 2023 did not really stand this time, and proportional swing did not pass their votes on: the PP and PSOE ran well above our ranges in both. Ceuta and Melilla, with one seat each, swung far from their 2023 pattern. Adelante Andalucía's uniform baseline across Andalusia overstated it in Almería and Jaén and understated it in Cádiz and Seville.</p>
<p><strong>Regional parties beat their averages.</strong> ERC, EH Bildu, the BNG, Junts, the PNV and Coalición Canaria all finished above our average national vote share, a sign that the national poll filter gives small regional parties too little.</p>
</div>
<p><a href="#forecast">Our final forecast, as published on November 23</a> · <a href="{site.href('methodology/', 2)}#spain">How the Spain model works</a></p>
</section>
"""
    return body


def home_feature(site) -> str:
    """Landing-page block: the Spain result against our forecast, with the results map."""
    A = Analysis()
    L, tot = A.L, A.tot
    bl = A.blocs.set_index("bloc")
    right = int(tot["PP"] + tot["Vox"])
    vox_fc, vox_act = L.at["Vox", "seats_mean"], int(tot["Vox"])
    return f"""
<section class="feature">
  <div>
    <h2 style="margin-top:0">Spain: PP and Vox win {right} seats</h2>
    <p class="lede">Our final forecast gave the PP and Vox {_article(S.pct(bl.at['PP + Vox', 'p_majority']))} {S.pct(bl.at['PP + Vox', 'p_majority'])} chance of reaching 176 seats. It misallocated {A.off_point} of 350 seats nationally ({A.off_pct * 100:.1f}%) and every party finished inside its 80% range; the biggest miss was Vox, which won {vox_act} seats against the {vox_fc:.0f} we expected.</p>
    <p class="when">Provisional result, {COUNTED.split(',')[0]}.</p>
    <p><a class="btn" href="{site.href('spain/2026/', 0)}">See the results and our forecast</a></p>
  </div>
  <div class="topline">
    <div class="chance" style="--c: var(--ink)"><div class="n">{A.off_point} <span class="pcterr">({A.off_pct * 100:.1f}%)</span></div><div class="l">seats misallocated nationally, of 350 ({A.off_pct * 100:.1f}% seat error)</div></div>
    <div class="chance" style="--c: var(--vox)"><div class="n">{vox_act - vox_fc:+.0f}</div><div class="l">Vox seats against our forecast</div></div>
  </div>
</section>
<section style="padding-bottom: 32px; border-bottom: 1px solid var(--rule)">{map_figure(A)}</section>"""


def site_dist() -> Path:
    from .build import DIST
    return DIST


# ----------------------------------------------------------------------------------- poster

POSTER_CSS = """
body{margin:0;background:var(--page)} .card{width:1000px;padding:40px 48px 30px;box-sizing:border-box}
.card h1{font-size:42px;margin:0 0 6px} .sub{font-size:19px;color:var(--muted);margin:0}
.stats{display:flex;gap:36px;margin:20px 0 0} .stats div{border-top:4px solid var(--c);padding-top:8px;flex:1}
.stats b{display:block;font-size:40px;font-weight:800;letter-spacing:-.02em;line-height:1;font-variant-numeric:tabular-nums}
.stats b .pcterr{font-style:normal;font-size:28px;font-weight:700;color:var(--muted);letter-spacing:0;font-variant-numeric:normal}
.stats span{font-size:14px;color:var(--muted);display:block;margin-top:6px;line-height:1.35}
.esmap svg{max-width:none;width:100%} figure.chart{margin:6px 0 0}
h2.sec{font-size:20px;margin:22px 0 2px;letter-spacing:-.01em} .note{font-size:14px;color:var(--muted);margin:0 0 4px}
.foot{display:flex;justify-content:space-between;gap:24px;font-size:13px;color:var(--muted);border-top:1px solid var(--rule);padding-top:10px;margin-top:16px}
.foot b{white-space:nowrap;color:var(--ink)}
"""


def poster_html(site_static: Path) -> str:
    A = Analysis()
    L = A.L
    vox_fc, vox_act = L.at["Vox", "seats_mean"], int(A.tot["Vox"])
    css = (site_static / "style.css").read_text(encoding="utf-8")
    fonts = "".join(
        f"@font-face{{font-family:'Schibsted Grotesk';font-weight:{w};"
        f"src:url('{(site_static / 'fonts' / f'schibsted-grotesk-latin-{w}-normal.woff2').resolve().as_uri()}') format('woff2');}}"
        for w in (400, 600, 700, 800))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><style>{fonts}{css}{POSTER_CSS}</style></head><body><div class="card">
<h1>2026 Spanish Election: Forecast vs. Result</h1>
<p class="sub">Seats won on November 29 against our final forecast of November 23. One dot per seat.</p>
<div class="stats">
<div style="--c: var(--ink)"><b>{A.off_point} <em class="pcterr">({A.off_pct * 100:.1f}%)</em></b><span>seats misallocated nationally, of 350. Our backtest averaged ~18 (5.1%) the day before.</span></div>
<div style="--c: #1f6b3a"><b>{A.inside} of {len(L)}</b><span>parties finished inside our 80% seat range</span></div>
<div style="--c: var(--vox)"><b>{vox_act - vox_fc:+.0f}</b><span>Vox seats against forecast: we expected {vox_fc:.0f}, it won {vox_act}. Our largest miss.</span></div>
</div>
<figure class="chart map esmap resmap">{result_map(A, interactive=False)}{legend(A)}</figure>
<h2 class="sec">Every party, forecast against result</h2>
<p class="note">Bar: our 80% range. Black tick: forecast average. Dot: seats won. Square-root scale.</p>
<div class="pc">{party_chart(A)}</div>
<div class="foot"><span>Provisional count, 99.99% counted (Ministry of the Interior via Datadista); votes from abroad are counted Dec 4–7. UPN counted with PP, as in the model.
By constituency, {int(A.moved.sum())} seats went to a different party than our map showed; {int((A.moved == 0).sum())} of 52 constituencies matched exactly. Boundaries: Natural Earth.</span><b>forecasts.machinelearningwinds.com</b></div>
</div></body></html>"""


def render_png(out: Path | None = None, site_static: Path | None = None, executable_path: str | None = None) -> Path:
    """Render the poster to site/dist/spain/2026/results/ (needs Playwright + Chromium)."""
    from playwright.sync_api import sync_playwright
    from .build import DIST, SITE
    out = out or DIST / "spain" / "2026" / PNG_NAME
    site_static = site_static or SITE / "static"
    out.parent.mkdir(parents=True, exist_ok=True)
    page_file = config.OUTPUTS / "spain_2026_results_poster.html"
    page_file.write_text(poster_html(site_static), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=executable_path) if executable_path else p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 900}, device_scale_factor=2, color_scheme="light")
        page.goto(page_file.resolve().as_uri())
        page.wait_for_timeout(500)
        page.locator(".card").screenshot(path=str(out))
        browser.close()
    return out
