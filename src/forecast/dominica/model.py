"""Dominica 2026: logit uniform swing from 2019 + seat shocks, conditioned on the 2026 Roseau North by-election.

Unknowns per simulation (all on the logit of DLP's two-party share):
  S      national swing since 2019, Student-t(df) prior, scale sd_nat
  e_i    seat shock, Student-t(df), scale sd_seat (calibrated: 2009->14 0.34, 2014->19 0.27, 2009->19 0.24)
  b      by-election bias (government advantage + low-turnout differential) ~ N(b_mu, b_sd)
  k_j    vote transfer to non-UWP opposition challengers (UPP, independent) ~ N(k_mu, k_sd), share scale
  c      Marigot candidate effect (incumbent Anthony Charles reported as DLP nominee) ~ N(c_mu, c_sd)
The by-election enters as a likelihood: logit(obs) ~ N(logit p_RN,2019 + S + e_RN + b, sd_obs).
Draws are importance-weighted by that likelihood and resampled. No national poll exists for 2026.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from forecast import config

CSV = config.DATA_MANUAL / "dominica_2026_constituencies.csv"
MAJORITY = 11
BYELECTION_RN = (1506, 983)  # DLP, UWP, 7 Sep 2026 (independent 50 excluded)

DEFAULTS = dict(
    sd_nat=0.30, df=5, sd_seat=0.28, b_mu=0.15, b_sd=0.25, sd_obs=0.10,
    k_mu=0.90, k_sd=0.15, c_mu=0.40, c_sd=0.35, shift=0.0,
    sims=400_000, seed=20261216,
)

logit = lambda p: np.log(p / (1 - p))
expit = lambda x: 1 / (1 + np.exp(-x))


def load() -> pd.DataFrame:
    d = pd.read_csv(CSV)
    d["p2019"] = d.dlp_2019 / (d.dlp_2019 + d.uwp_2019)
    d["w"] = d.dlp_2019 + d.uwp_2019
    return d


def simulate(**kw):
    o = {**DEFAULTS, **kw}
    rng = np.random.default_rng(o["seed"])
    d = load()
    n, N = len(d), o["sims"]
    S = o["sd_nat"] * rng.standard_t(o["df"], N)
    e = o["sd_seat"] * rng.standard_t(o["df"], (N, n))
    b = rng.normal(o["b_mu"], o["b_sd"], N)
    k = np.clip(rng.normal(o["k_mu"], o["k_sd"], (N, n)), 0.4, 1.4)
    c = rng.normal(o["c_mu"], o["c_sd"], N)

    x = logit(d.p2019.values)[None, :] + S[:, None] + e + o["shift"]
    mar = d.index[d.constituency == "Marigot"][0]
    x[:, mar] += c
    p = expit(x)
    # non-UWP challengers: opposition share scaled by k
    alt = d.opp_party_2026.isin(["UPP", "IND"]).values
    p[:, alt] = 1 - (1 - p[:, alt]) * k[:, alt]
    p = np.clip(p, 0, 1)
    unopp = (d.status_2026 == "unopposed").values
    p[:, unopp] = 1.0

    # by-election likelihood
    rn = d.index[d.constituency == "Roseau North"][0]
    obs = logit(BYELECTION_RN[0] / sum(BYELECTION_RN))
    mu = logit(d.p2019[rn]) + S + e[:, rn] + b
    logw = -0.5 * ((obs - mu) / o["sd_obs"]) ** 2
    w = np.exp(logw - logw.max()); w /= w.sum()
    ess = 1 / np.sum(w ** 2)
    idx = rng.choice(N, size=min(N, 50_000), p=w)
    return d, p[idx], S[idx], ess


def forecast(**kw):
    d, p, S, ess = simulate(**kw)
    win = p > 0.5
    seats = win.sum(1)
    contested = (d.status_2026 != "unopposed").values
    nat = (p[:, contested] * d.w.values[contested]).sum(1) / d.w.values[contested].sum()
    q = lambda a, z: np.quantile(a, z)
    seat_tbl = pd.DataFrame({
        "constituency": d.constituency, "dlp": d.dlp_2026, "opponent": d.opp_2026.fillna(""),
        "opp_party": d.opp_party_2026.fillna(""), "status_2026": d.status_2026, "dlp_2p_2019": d.p2019.round(3),
        "dlp_2p_median": np.median(p, 0).round(3), "dlp_2p_lo": np.quantile(p, .1, axis=0).round(3),
        "dlp_2p_hi": np.quantile(p, .9, axis=0).round(3), "p_dlp_win": win.mean(0).round(3),
    }).sort_values("p_dlp_win")
    dist = pd.Series(seats).value_counts(normalize=True).sort_index()
    summary = pd.DataFrame([{
        "p_dlp_majority": (seats >= MAJORITY).mean(), "dlp_seats_median": np.median(seats),
        "dlp_seats_lo80": q(seats, .1), "dlp_seats_hi80": q(seats, .9),
        "p_dlp_all21": (seats == 21).mean(), "p_dlp_ge19": (seats >= 19).mean(),
        "p_uwp_ge3": ((21 - seats) >= 3).mean(),
        "nat_swing_logit_mean": S.mean(), "nat_swing_logit_sd": S.std(),
        "dlp_2p_contested_median": np.median(nat), "dlp_2p_lo80": q(nat, .1), "dlp_2p_hi80": q(nat, .9),
        "ess": ess, "asof": date.today().isoformat(),
    }])
    return seat_tbl, dist, summary


def run(write=True, **kw):
    seat_tbl, dist, summary = forecast(**kw)
    if write:
        out = config.OUTPUTS
        seat_tbl.to_csv(out / "dominica_2026_seats.csv", index=False)
        dist.rename("prob").rename_axis("dlp_seats").to_csv(out / "dominica_2026_seat_distribution.csv")
        summary.to_csv(out / "dominica_2026_summary.csv", index=False)
    return seat_tbl, dist, summary
