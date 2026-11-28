"""TRNC 2026 model: Gaussian poll filter -> district swing -> d'Hondt with a 5% national threshold.

Same structure as the Spain model. Every covariance term has the multinomial shape
S = diag(p) - pp' (on the K-1 coordinates left after dropping OTH, which is implied by the sum):
  random walk q*min(tau), common bias beta, house effect eta (shared within a pollster),
  sampling S*deff/n. Polls that publish only CTP and UBP enter on those rows only.
eta is chosen by maximising the marginal likelihood of the polls (empirical Bayes); beta cannot be
learned from polls and is set by hand from the TRNC polling record.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from forecast import config
from . import data as D

P = D.PARTIES
K = len(P)
R = K - 1  # reduced coordinates (OTH dropped)
DIST = list(D.DISTRICT_SEATS)

DEFAULTS = dict(
    q=3e-5,       # random-walk variance per day (x S)
    beta=4e-3,    # common poll bias (x S): CTP sd ~3 pts
    eta=None,     # house effect (x S); None = empirical Bayes over ETA_GRID
    kappa=0.08,   # prior variance around the 2022 result (x S): CTP sd ~13 pts, i.e. weak
    deff=2.0,     # design effect on the published n
    df=6,         # Student-t degrees of freedom for the national draw
    lam=0.5,      # party-vote lean = lam x 2025 presidential lean (per-sim lam ~ N(lam, 0.2))
    sd_dist=0.12, # log-normal district x party shock
    shift_ctp=0.0,  # scenario: add to CTP (and subtract from UBP) after the filter
    sims=20000,
    seed=20261206,
)
ETA_GRID = np.array([5e-4, 1e-3, 2e-3, 3e-3, 4e-3, 6e-3, 8e-3, 1.2e-2, 1.6e-2, 2.4e-2])


def _S(p):
    p = np.asarray(p)[:R]
    return np.diag(p) - np.outer(p, p)


def _obs(polls):
    rows = []
    for i, r in polls.iterrows():
        tau = (pd.Timestamp(D.ELECTION) - r.mid).days
        for k, party in enumerate(P[:R]):
            v = r.get(party)
            if pd.notna(v):
                rows.append((i, r.pollster, tau, float(r.n), k, float(v) / 100))
    return pd.DataFrame(rows, columns=["poll", "house", "tau", "n", "k", "y"])


def _cov(obs, p_ref, q, beta, eta, deff):
    S = _S(p_ref)
    ka, kb = obs.k.values[:, None], obs.k.values[None, :]
    Sab = S[ka, kb]
    tau = obs.tau.values
    same_house = obs.house.values[:, None] == obs.house.values[None, :]
    same_poll = obs.poll.values[:, None] == obs.poll.values[None, :]
    C = beta * Sab + eta * Sab * same_house + q * np.minimum(tau[:, None], tau[None, :]) * Sab
    C += Sab * same_poll * (deff / obs.n.values[:, None])
    return C + 1e-8 * np.eye(len(obs))


def _filter(obs, m0, P0, C):
    H = np.zeros((len(obs), R))
    H[np.arange(len(obs)), obs.k.values] = 1
    V = H @ P0 @ H.T + C
    resid = obs.y.values - H @ m0
    Vi = np.linalg.inv(V)
    G = P0 @ H.T @ Vi
    m, Pp = m0 + G @ resid, P0 - G @ H @ P0
    sign, logdet = np.linalg.slogdet(V)
    ll = -0.5 * (logdet + resid @ Vi @ resid + len(resid) * np.log(2 * np.pi))
    return m, Pp, ll


def national(polls=None, **kw):
    prm = {**DEFAULTS, **kw}
    polls = D.polls() if polls is None else polls
    obs = _obs(polls)
    prior = np.array([D.RESULT_2022[p] for p in P]) / 100
    m0, P0 = prior[:R], prm["kappa"] * _S(prior)

    def run(eta):
        p_ref = prior.copy()
        for _ in range(3):  # re-centre the multinomial shapes on the posterior
            C = _cov(obs, p_ref, prm["q"], prm["beta"], eta, prm["deff"])
            m, Pp, ll = _filter(obs, m0, P0, C)
            p_ref = np.clip(np.append(m, 1 - m.sum()), 0.005, None)
            p_ref /= p_ref.sum()
        return m, Pp, ll

    if prm["eta"] is None:
        lls = [run(e)[2] for e in ETA_GRID]
        eta = float(ETA_GRID[int(np.argmax(lls))])
        eb = pd.DataFrame({"eta": ETA_GRID, "loglik": lls})
    else:
        eta, eb = prm["eta"], None
    m, Pp, _ = run(eta)
    return dict(mean=m, cov=Pp, eta=eta, eb=eb, prm=prm)


def dhondt(v, eligible, seats):
    """v: (sims, K) district shares; eligible: (sims, K) bool; returns (sims, K) seat counts."""
    n = v.shape[0]
    div = np.arange(1, seats + 1)
    quot = np.where(eligible[:, :, None], v[:, :, None] / div, -1.0).reshape(n, -1)
    top = np.argpartition(-quot, seats - 1, axis=1)[:, :seats]
    party = top // seats
    out = np.zeros((n, K), dtype=int)
    for k in range(K):
        out[:, k] = (party == k).sum(1)
    return out


def districts(mu, rng, lam=0.5, sd_dist=0.12):
    """mu: (sims, K) national shares -> (sims, D, K) district shares raked back to mu."""
    n = mu.shape[0]
    w = np.array([D.DISTRICT_BOXES[d] for d in DIST], float)
    w /= w.sum()
    lean = np.array([D.ERHURMAN_2025[d] for d in DIST]) / 100
    lean -= w @ lean
    lam_s = rng.normal(lam, 0.2, n)[:, None]
    v = mu[:, None, :] * np.exp(rng.normal(0, sd_dist, (n, len(DIST), K)))
    v[:, :, 0] += lam_s * lean
    v[:, :, 1] -= lam_s * lean
    v = np.clip(v, 1e-4, None)
    for _ in range(8):
        v /= v.sum(2, keepdims=True)
        v *= (mu / np.einsum("d,ndk->nk", w, v))[:, None, :]
    return v / v.sum(2, keepdims=True)


def simulate(nat=None, **kw):
    nat = national(**kw) if nat is None else nat
    prm = nat["prm"]
    rng = np.random.default_rng(prm["seed"])
    n = prm["sims"]
    z = rng.multivariate_normal(np.zeros(R), nat["cov"], n)
    z *= np.sqrt(prm["df"] / rng.chisquare(prm["df"], n))[:, None]
    m = nat["mean"].copy()
    m[0] += prm["shift_ctp"]
    m[1] -= prm["shift_ctp"]
    red = m + z
    mu = np.clip(np.column_stack([red, 1 - red.sum(1)]), 1e-3, None)
    mu /= mu.sum(1, keepdims=True)
    elig = mu >= D.THRESHOLD
    elig[:, P.index("OTH")] = False  # OTH is several small lists, none near 5%
    v = districts(mu, rng, prm["lam"], prm["sd_dist"])
    dseats = np.stack([dhondt(v[:, j, :], elig, D.DISTRICT_SEATS[d]) for j, d in enumerate(DIST)], axis=1)
    return mu, dseats.sum(1), dseats


def summarise(mu, seats):
    rows = []
    for k, p in enumerate(P[:-1]):
        rows.append(dict(
            party=p,
            vote_mean=100 * mu[:, k].mean(),
            vote_p10=100 * np.quantile(mu[:, k], 0.1),
            vote_p90=100 * np.quantile(mu[:, k], 0.9),
            p_threshold=(mu[:, k] >= D.THRESHOLD).mean(),
            seats_mean=seats[:, k].mean(),
            seats_median=np.median(seats[:, k]),
            seats_p10=np.quantile(seats[:, k], 0.1),
            seats_p90=np.quantile(seats[:, k], 0.9),
        ))
    parties = pd.DataFrame(rows)
    s = {p: seats[:, k] for k, p in enumerate(P)}
    right = s["UBP"] + s["YDP"] + s["DP"]
    summ = pd.DataFrame([
        ("CTP majority alone (>=26)", (s["CTP"] >= 26).mean()),
        ("CTP largest party", (s["CTP"] > s["UBP"]).mean()),
        ("CTP + TDP >= 26", (s["CTP"] + s["TDP"] >= 26).mean()),
        ("CTP + TDP + HP >= 26", (s["CTP"] + s["TDP"] + s["HP"] >= 26).mean()),
        ("UBP + YDP + DP >= 26", (right >= 26).mean()),
        ("Neither CTP+TDP+HP nor UBP+YDP+DP reaches 26", ((s["CTP"] + s["TDP"] + s["HP"] < 26) & (right < 26)).mean()),
    ], columns=["outcome", "probability"])
    return parties, summ


def check_2022(sims=4000):
    """Seat engine check: 2022 national shares, 2022 apportionment, district noise."""
    saved = dict(D.DISTRICT_SEATS)
    D.DISTRICT_SEATS.clear(); D.DISTRICT_SEATS.update(D.DISTRICT_SEATS_2022)
    rng = np.random.default_rng(1)
    mu = np.tile(np.array([D.RESULT_2022[p] for p in P]) / 100, (sims, 1))
    elig = mu >= D.THRESHOLD
    v = districts(mu, rng)
    seats = sum(dhondt(v[:, j, :], elig, D.DISTRICT_SEATS[d]) for j, d in enumerate(DIST))
    D.DISTRICT_SEATS.clear(); D.DISTRICT_SEATS.update(saved)
    return pd.Series(seats.mean(0), index=P).round(1)


def forecast(write=True, **kw):
    nat = national(**kw)
    mu, seats, dseats = simulate(nat)
    parties, summ = summarise(mu, seats)
    parties["asof"] = date.today().isoformat()  # the site shows this, so rebuilding doesn't change the date
    districts_df = pd.DataFrame([dict(district=d, seats=D.DISTRICT_SEATS[d], party=p,
                                      seats_mean=dseats[:, j, k].mean(),
                                      p_any=(dseats[:, j, k] > 0).mean())
                                 for j, d in enumerate(DIST) for k, p in enumerate(P[:-1])])
    dist = pd.DataFrame({p: np.bincount(seats[:, k], minlength=51)[:51] / len(seats) for k, p in enumerate(P[:-1])})
    dist.index.name = "seats"
    if write:
        parties.to_csv(config.OUTPUTS / "trnc_2026_parties.csv", index=False)
        summ.to_csv(config.OUTPUTS / "trnc_2026_summary.csv", index=False)
        dist.to_csv(config.OUTPUTS / "trnc_2026_seat_distribution.csv")
        districts_df.to_csv(config.OUTPUTS / "trnc_2026_districts.csv", index=False)
    return nat, parties, summ, dist
