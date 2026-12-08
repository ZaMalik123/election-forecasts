"""Dominica 2026 page: schematic tile map (one tile per constituency, roughly in place), seat histogram, seat table."""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from .. import config
from . import svg

E = html.escape
URL = "dominica/2026/"
PARTY = {"DLP": "Dominica Labour Party", "UWP": "United Workers Party", "UPP": "United Progressive Party",
         "IND": "Independent", "OTHER": "Other"}
# Main village of each constituency (lat, lon) and the side its label goes on. Sources: English Wikipedia
# village coordinates where available; Cottage, Goodwill (Roseau North), Berekua (Grand Bay) and
# Morne Jaune/Riviere Cyrique placed by hand. Dots mark where each seat is, not its boundary.
PLACES = {
    "Cottage": (15.600, -61.452, "L"), "Portsmouth": (15.578, -61.457, "L"), "Colihaut": (15.487, -61.460, "L"),
    "Salisbury": (15.437, -61.448, "L"), "St. Joseph": (15.401, -61.428, "L"), "Mahaut": (15.360, -61.398, "L"),
    "Roseau North": (15.313, -61.384, "L"), "Roseau Central": (15.300, -61.386, "L"), "Roseau South": (15.285, -61.376, "L"),
    "Soufriere": (15.232, -61.360, "L"),
    "Vieille Case": (15.614, -61.407, "R"), "Paix Bouche": (15.592, -61.411, "R"), "Wesley": (15.567, -61.317, "R"),
    "Marigot": (15.533, -61.300, "R"), "Salybia": (15.490, -61.253, "R"), "Castle Bruce": (15.442, -61.257, "R"),
    "Morne Jaune/Riviere Cyrique": (15.335, -61.285, "R"), "Roseau Valley": (15.317, -61.350, "R"),
    "La Plaine": (15.305, -61.250, "R"), "Petite Savanne": (15.254, -61.269, "R"), "Grand Bay": (15.237, -61.313, "R"),
}
SHORT = {"Morne Jaune/Riviere Cyrique": "Morne Jaune"}
_O = None


def _outline():
    global _O
    if _O is None:
        import json
        from pathlib import Path
        _O = json.loads(Path(__file__).with_name("dominica_outline.json").read_text(encoding="utf-8"))
    return _O


def _xy(lat, lon):
    P = _outline()["proj"]
    return P["ml"] + (lon - P["lon0"]) * P["k"] * P["s"], P["pad"] + (P["lat1"] - lat) * P["s"]


def _poly():
    import re
    return [tuple(map(float, m)) for m in re.findall(r"(-?[\d.]+),(-?[\d.]+)", _outline()["d"])]


def _inside(x, y, poly):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def _spread(ys, gap, lo, hi):
    """Push label y-positions apart (keeping order) so neighbours are at least `gap` apart."""
    out = list(ys)
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1] + gap)
    if out and out[-1] > hi:
        out[-1] = hi
        for i in range(len(out) - 2, -1, -1):
            out[i] = min(out[i], out[i + 1] - gap)
    return [max(lo, v) for v in out]


BINS = [(0.95, "--dlp", 100, "dark", "95%+"), (0.80, "--dlp", 70, "dark", "80–95"), (0.60, "--dlp", 40, "light", "60–80"),
        (0.40, "--map-mid", 100, "light", "40–60"), (0.20, "--uwp", 45, "light", "20–40"), (0.0, "--uwp", 85, "dark", "<20%")]


def pct(p: float) -> str:
    return ">99%" if p >= 0.995 else "<1%" if p <= 0.005 else f"{p * 100:.0f}%"


def available() -> bool:
    return (config.OUTPUTS / "dominica_2026_seats.csv").exists()


def load():
    o = config.OUTPUTS
    seats = pd.read_csv(o / "dominica_2026_seats.csv").fillna("")
    dist = pd.read_csv(o / "dominica_2026_seat_distribution.csv")
    summ = pd.read_csv(o / "dominica_2026_summary.csv").iloc[0]
    return seats, dist, summ


def _bin(p):
    for lo, var, strength, tone, lab in BINS:
        if p >= lo:
            return f"color-mix(in oklab, var({var}) {strength}%, var(--map-none))", tone
    raise ValueError(p)


def tile_map(seats: pd.DataFrame) -> str:
    """Island outline with one dot per constituency at its main village; labels sit in the margins with leader lines."""
    O = _outline()
    W, H = O["width"], O["height"]
    poly = _poly()
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    rows = seats.set_index("constituency")
    pts = {}
    for name, (lat, lon, side) in PLACES.items():
        x, y = _xy(lat, lon)
        for _ in range(40):  # coastal villages can fall just offshore at this resolution: nudge inland
            if _inside(x, y, poly):
                break
            x, y = x + (cx - x) * 0.05, y + (cy - y) * 0.05
        pts[name] = (x, y, side)
    island_l = min(p[0] for p in poly)
    island_r = max(p[0] for p in poly)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Map of Dominica with one dot per constituency, '
           f'shaded by the Dominica Labour Party\'s chance of winning each">',
           f'<path class="isl" d="{O["d"]}"/>']
    lines, dots, labels = [], [], []
    for side in ("L", "R"):
        names = sorted([n for n, v in pts.items() if v[2] == side], key=lambda n: pts[n][1])
        ys = _spread([pts[n][1] for n in names], 25, 14, H - 10)
        for n, ly in zip(names, ys):
            x, y, _ = pts[n]
            r = rows.loc[n]
            fill, _tone = _bin(r.p_dlp_win)
            lx = island_l - 14 if side == "L" else island_r + 14
            anchor = "end" if side == "L" else "start"
            ex = lx + (4 if side == "L" else -4)
            lines.append(f'<polyline class="lead" points="{x:.1f},{y:.1f} {ex:.1f},{ly:.1f} {lx:.1f},{ly:.1f}"/>')
            sub = ("unopposed" if r.status_2026 == "unopposed" else f"vs {r.opp_party}" if r.opponent else "no UWP or UPP")
            opp = (f"{E(r.opponent)} ({r.opp_party})" if r.opponent else
                   "unopposed" if r.status_2026 == "unopposed" else "no UWP or UPP candidate")
            tip = (f"<b>{E(n)}</b><small>DLP: {E(r.dlp)}<br>{'vs ' + opp if r.opponent else opp}</small>"
                   f"<span style='--c: var(--dlp)'><em>DLP wins</em>{pct(r.p_dlp_win)}</span>"
                   + (f"<span style='--c: var(--dlp)'><em>DLP vote</em>{r.dlp_2p_median * 100:.0f}% ({r.dlp_2p_lo * 100:.0f}–{r.dlp_2p_hi * 100:.0f})</span>"
                      f"<span><em>2019</em>{r.dlp_2p_2019 * 100:.0f}%</span>" if r.opponent else ""))
            aria = f"{n}: DLP {pct(r.p_dlp_win)} chance, {sub}"
            attrs = f'tabindex="0" data-tip="{E(tip)}" aria-label="{E(aria)}"'
            ring = ' class="unopp"' if r.status_2026 == "unopposed" else ""
            dots.append(f'<g class="seat" {attrs}><circle{ring} cx="{x:.1f}" cy="{y:.1f}" r="8.5" style="fill: {fill}"/></g>')
            labels.append(f'<g class="seat" {attrs}><text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{anchor}">'
                          f'{E(SHORT.get(n, n))} <tspan class="pr">{pct(r.p_dlp_win)}</tspan></text></g>')
    out += ['<g class="leads">'] + lines + ["</g>"] + dots + labels + ["</svg>"]
    steps = "".join(f'<span class="step" style="background: {_bin(lo + 0.001)[0]}"></span>{lab}' for lo, _, _, _, lab in BINS)
    return (f'<figure class="chart map esmap dmmap" data-map>{"".join(out)}<div class="tip" aria-hidden="true"></div>'
            f'<p class="small certainty">DLP chance of winning: {steps}</p>'
            "<figcaption>One dot per constituency, at its main village; the numbers are the DLP's chance of winning. "
            "Dots show where each seat is, not its boundaries, which are not published as open data. Select a seat for the "
            f"candidates and vote ranges. {E(O['credit'])}.</figcaption></figure>")


def histogram(dist: pd.DataFrame) -> str:
    W, H, x0, x1, y0, y1 = 640, 230, 36, 624, 14, 190
    full = dist.set_index("dlp_seats")["prob"].reindex(range(0, 22), fill_value=0)
    lo = int(max(0, min(full[full > 0.0005].index.min(), 6)))
    ks = list(range(lo, 22))
    top = max(full.max() * 1.1, 0.05)
    bw = (x1 - x0) / len(ks)
    X = lambda i: x0 + i * bw
    Y = lambda v: y1 - (y1 - y0) * v / top
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Distribution of DLP seats in 21-seat House">']
    ticks = [t for t in (0, .05, .1, .15, .2, .25, .3) if t <= top]
    out.append('<g class="grid">' + "".join(f'<line x1="{x0}" x2="{x1}" y1="{Y(t):.1f}" y2="{Y(t):.1f}"/>' for t in ticks) + "</g>")
    out.append('<g class="axis">' + "".join(f'<text x="{x0 - 6}" y="{Y(t) + 4:.1f}" text-anchor="end">{t * 100:.0f}%</text>' for t in ticks) + "</g>")
    for i, k in enumerate(ks):
        v = full[k]
        cls = "bar" if k >= 11 else "bar short"
        out.append(f'<rect class="{cls}" x="{X(i) + 2:.1f}" y="{Y(v):.1f}" width="{bw - 4:.1f}" height="{y1 - Y(v):.1f}" rx="2">'
                   f'<title>{k} DLP seats: {v * 100:.1f}%</title></rect>')
        out.append(f'<text class="lab" x="{X(i) + bw / 2:.1f}" y="{y1 + 16}" text-anchor="middle">{k}</text>')
    mx = X(ks.index(11))
    out.append(f'<line class="maj" x1="{mx:.1f}" x2="{mx:.1f}" y1="{y0 - 4}" y2="{y1 + 4}"/>'
               f'<text class="majl" x="{mx + 6:.1f}" y="{y0 + 8}">11 for a majority</text>')
    out.append(f'<text class="lab" x="{(x0 + x1) / 2}" y="{H - 2}" text-anchor="middle">DLP seats out of 21</text></svg>')
    return (f'<figure class="chart dmhist">{"".join(out)}<figcaption>Share of 50,000 simulations in which the DLP wins each number '
            'of seats. Green bars would leave it short of a majority.</figcaption></figure>')


def seat_table(seats: pd.DataFrame) -> str:
    rows = []
    for r in seats.sort_values(["p_dlp_win", "constituency"]).itertuples():
        if r.opponent:
            vote = f"{r.dlp_2p_median * 100:.0f}% <span class='range'>{r.dlp_2p_lo * 100:.0f}–{r.dlp_2p_hi * 100:.0f}</span>"
            opp = f"<span class='dot' style='--c: var(--{r.opp_party.lower() if r.opp_party in ('UWP', 'UPP') else 'dmind'})'></span>{E(r.opponent)} ({r.opp_party})"
        else:
            vote, opp = "—", "Unopposed" if r.opp_party == "" else "No UWP or UPP candidate"
        if r.constituency == "Grand Bay":
            opp = "No UWP or UPP candidate"
        rows.append(f"<tr><td>{E(r.constituency)}</td><td>{E(r.dlp)}</td><td>{opp}</td>"
                    f"<td class='num hide-sm'>{r.dlp_2p_2019 * 100:.0f}%</td><td class='num'>{vote}</td><td class='num'><b>{pct(r.p_dlp_win)}</b></td></tr>")
    return ("<div class='tablewrap'><table><thead><tr><th>Constituency</th><th>DLP candidate</th><th>Main challenger</th>"
            "<th class='num hide-sm'>DLP 2019</th><th class='num'>DLP vote <span class='range'>80% range</span></th><th class='num'>DLP wins</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>"
            "<p class='small'>Vote shares are the DLP's share of the two leading candidates. 2019 is the last election the UWP contested. "
            "Seats are sorted from most to least competitive.</p>")


def home_feature(site) -> str:
    seats, dist, s = load()
    return f"""
<section class="feature">
  <div>
    <h2 style="margin-top:0">Dominica votes on December 16</h2>
    <p class="lede">Roosevelt Skerrit's Dominica Labour Party has {"an" if pct(s.p_dlp_majority)[0] in "8>" else "a"} {pct(s.p_dlp_majority)} chance of keeping its majority in the 21-seat House of Assembly. The question is how many seats the United Workers Party wins back in its first election since boycotting 2022.</p>
    <p class="when">Forecast of {svg.nice_date(s["asof"], True)}. There are no national polls; the forecast rests on past results and September's Roseau North by-election.</p>
    <p><a class="btn" href="{site.href(URL, 0)}">See the Dominica forecast</a></p>
  </div>
  {_tiles(s)}
</section>
<section style="padding-bottom: 32px; border-bottom: 1px solid var(--rule)"><div class="dmduo">{tile_map(seats)}{histogram(dist)}</div></section>"""


def _tiles(s) -> str:
    return f"""<div class="topline">
    <div class="chance" style="--c: var(--dlp)"><div class="n">{pct(s.p_dlp_majority)}</div><div class="l">chance the DLP wins 11 seats or more</div></div>
    <div class="chance" style="--c: var(--dlp)"><div class="n">{s.dlp_seats_median:.0f}</div><div class="l">DLP seats, most likely (80% range {s.dlp_seats_lo80:.0f}–{s.dlp_seats_hi80:.0f})</div></div>
    <div class="chance" style="--c: var(--uwp)"><div class="n">{pct(s.p_uwp_ge3)}</div><div class="l">chance the opposition wins 3 seats or more, its 2019 total</div></div>
  </div>"""


def build(site) -> dict:
    seats, dist, s = load()
    body = f"""
<h1>Dominica general election, December 16, 2026</h1>
<p class="lede">Forecast for the 21 elected seats in Dominica's House of Assembly. Each seat is won by whoever gets the most votes, and a government needs 11. Prime Minister Roosevelt Skerrit called the election on November 18, more than a year early.</p>
<div class='notice'><strong>Forecast of {svg.nice_date(s["asof"], True)}.</strong> No national poll has been published, so this forecast rests on past constituency results and the September 2026 Roseau North by-election. It will change only if the candidate list or new data does.</div>
{_tiles(s)}
<h2>Seat by seat, and how many seats</h2>
<p class="prose">The DLP's most likely total is {s.dlp_seats_median:.0f} of 21 seats. Ten seats gave it at least 59% of the two-party vote even in 2019, so a majority is close to secure; the uncertainty is in the half-dozen seats it won narrowly in 2019 and the two the opposition has held.</p>
<div class="dmduo">{tile_map(seats)}{histogram(dist)}</div>
{png_link(s["asof"])}
<h2>All 21 constituencies</h2>
{seat_table(seats)}
<h2>What the forecast rests on</h2>
<div class="prose">
<p><strong>2019, the last full contest.</strong> The UWP and the Dominica Freedom Party boycotted the 2022 snap election, which the DLP won 19–2 against independents, so we start from 2019, when the DLP won 59% of the two-party vote and 18 seats.</p>
<p><strong>The Roseau North by-election.</strong> On September 7, 2026 the DLP's Ashma McDougall won Roseau North with 60.5% of the two-party vote, against 43.4% for the DLP there in 2019, facing the same UWP candidate. By-elections usually flatter governments, so we treat it as a noisy reading. It moves our estimate of the national swing about 5 points toward the DLP, to {s.dlp_2p_contested_median * 100:.0f}% of the two-party vote in contested seats (80% range {s.dlp_2p_lo80 * 100:.0f}–{s.dlp_2p_hi80 * 100:.0f}%). Without it, the DLP's chance of a majority would be about 89%.</p>
<p><strong>The opposition's arrangement.</strong> The UWP is running in 16 seats. The United Progressive Party runs in Salybia and Petite Savanne by agreement with it, and both parties stood aside in Mahaut for independent Gregor Nassief. We assume these challengers keep about 90% of the UWP vote, give or take 15 points. The DLP's Roland Royer was elected unopposed in Cottage.</p>
<p><strong>Marigot.</strong> Reports list the seat's independent MP, Anthony Charles, as the DLP's candidate. We have not been able to confirm this against the official nomination list. We give him a personal vote of uncertain size; with an ordinary DLP candidate the DLP's chance in Marigot would fall from {pct(seats.set_index('constituency').at['Marigot', 'p_dlp_win'])} to about 2%, and nothing else would change.</p>
</div>
<p><a href="{site.href('methodology/', 2)}#dominica">How the Dominica model works</a></p>
"""
    site.page(URL, "Dominica 2026 election forecast | Machine Learning Winds",
              "Forecast of Dominica's December 16, 2026 general election: the chance of a DLP majority and each of the 21 seats.",
              body, "dm")
    return {"p_maj": s.p_dlp_majority}


# ------------------------------------------------------------------------ downloadable image

PNG_NAME = "dominica-2026-forecast.png"


def png_link(asof: str) -> str:
    """Download link, shown only once the image has been rendered (python run.py render-png)."""
    from .build import DIST
    if not (DIST / "dominica" / "2026" / PNG_NAME).exists():
        return ""
    return (f'<p class="download"><a href="{PNG_NAME}" download="dominica-2026-forecast-{asof}.png">Download this map as an image (PNG)</a>'
            ' <span class="small">Free to share with credit to Machine Learning Winds.</span></p>')


def poster_html(static_dir=None) -> str:
    """A self-contained page laid out as a shareable image: title, headline odds, the seat map and the seat histogram."""
    import re
    from .build import SITE
    seats, dist, s = load()
    static = Path(static_dir) if static_dir else SITE / "static"
    fig = tile_map(seats)
    fig = re.sub(r'<div class="tip"[^>]*></div>', "", fig)
    fig = re.sub(r"<figcaption>.*?</figcaption>", "", fig, flags=re.S)
    hist = re.sub(r"<figcaption>.*?</figcaption>", "", histogram(dist), flags=re.S)
    css = (static / "style.css").read_text(encoding="utf-8")
    fonts = "".join(
        f"@font-face{{font-family:'Schibsted Grotesk';font-weight:{w};"
        f"src:url('{(static / 'fonts' / f'schibsted-grotesk-latin-{w}-normal.woff2').resolve().as_uri()}') format('woff2');}}"
        for w in (400, 600, 700, 800))
    when = svg.nice_date(s["asof"], True)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><style>{fonts}{css}
body{{margin:0;background:var(--page)}} .card{{width:1000px;padding:40px 48px 30px;box-sizing:border-box}}
.card h1{{font-size:44px;margin:0 0 6px}} .sub{{font-size:19px;color:var(--muted);margin:0}}
.stats{{display:flex;gap:40px;margin:18px 0 0}} .stats div{{border-top:4px solid var(--c);padding-top:8px}}
.stats b{{display:block;font-size:40px;font-weight:800;letter-spacing:-.02em;line-height:1;font-variant-numeric:tabular-nums}}
.stats span{{font-size:14px;color:var(--muted)}} figure.chart{{margin:6px 0 0}}
.pgrid{{display:grid;grid-template-columns:560px 1fr;gap:28px;align-items:start;margin-top:10px}}
.pgrid figure.chart.dmmap svg{{max-width:560px}}
.pgrid h3{{font-size:15px;margin:150px 0 0;color:var(--ink)}} .pgrid .dmhist{{margin-top:6px}}
.foot{{display:flex;justify-content:space-between;gap:24px;font-size:13px;color:var(--muted);border-top:1px solid var(--rule);padding-top:10px;margin-top:14px}}
.foot b{{white-space:nowrap;color:var(--ink)}}
</style></head><body><div class="card">
<h1>2026 Dominica General Election Forecast</h1>
<p class="sub">Chance the Dominica Labour Party wins each of the 21 seats in the House of Assembly. Election day: December 16, 2026.</p>
<div class="stats"><div style="--c: var(--dlp)"><b>{pct(s['p_dlp_majority'])}</b><span>chance the DLP wins 11 seats or more</span></div>
<div style="--c: var(--dlp)"><b>{s['dlp_seats_median']:.0f}</b><span>DLP seats, most likely (80% range {s['dlp_seats_lo80']:.0f}–{s['dlp_seats_hi80']:.0f})</span></div>
<div style="--c: var(--uwp)"><b>{pct(s['p_uwp_ge3'])}</b><span>chance the opposition wins 3 seats or more</span></div></div>
<div class="pgrid">{fig}<div><h3>How many seats the DLP wins</h3>{hist}</div></div>
<div class="foot"><span>Forecast as of {when}. Dots mark each constituency's main village, not its boundaries. Island outline: geoBoundaries / Wikimedia Commons (CC BY 2.5).</span><b>forecasts.machinelearningwinds.com</b></div>
</div></body></html>"""


def render_png(executable_path: str | None = None, static_dir=None, out: "Path | None" = None) -> "Path":
    """Render poster_html() to site/dist/dominica/2026/ (needs Playwright + Chromium)."""
    from playwright.sync_api import sync_playwright
    from .build import DIST
    page_file = config.OUTPUTS / "dominica_2026_poster.html"
    page_file.write_text(poster_html(static_dir), encoding="utf-8")
    out = Path(out) if out else DIST / "dominica" / "2026" / PNG_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=executable_path) if executable_path else p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 900}, device_scale_factor=2, color_scheme="light")
        page.goto(page_file.resolve().as_uri())
        page.wait_for_timeout(500)
        page.locator(".card").screenshot(path=str(out))
        browser.close()
    return out
