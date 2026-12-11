"""
backtest_v3.py  -  dollar-neutral EM-carry (dollar-em v3).

Implementerer forhåndsregistreringen i FORHAANDSREGISTRERING.md præcis.
Bygger afkast med hent_gratis_data.byg_afkast (uændret fra v2).

Kørsel (fra repoets rod):
    python3 v3/backtest_v3.py                      # bruger data/gratis/raa_maanedlig.csv
    python3 v3/backtest_v3.py --raa sti/til/raa.csv
    python3 v3/backtest_v3.py --syntetisk null     # test af motoren: ingen præmie
    python3 v3/backtest_v3.py --syntetisk carry    # test af motoren: indplantet carry-præmie

Output i v3/resultater/ (eller v3/resultater_syntetisk_<x>/).
"""

import argparse
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD))
import hent_gratis_data as hg  # noqa: E402

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*Sorting by default.*")

# ---------------------------------------------------------------------------
# Fastlagte parametre (FORHAANDSREGISTRERING.md)
# ---------------------------------------------------------------------------
BETA_VINDUE = 36
BETA_MIN = 24
MIN_LANDE = 8
OMK_LAND = 0.0020        # 0,20 % pr. enhed omsætning i landepositioner
OMK_AFD = 0.0002         # 0,02 % i EUR/USD-afdækning
NW_LAGS = 3
BOOT_N = 10_000
BOOT_BLOK = 6
SEED = 20261210
TILT = 0.5               # fondsvariant: aktiv tilt = 0,5 x rangvægte
LANDE = list(hg.LANDE)


# ---------------------------------------------------------------------------
# Statistik
# ---------------------------------------------------------------------------
def nw_t(x, lags=NW_LAGS):
    """t-værdi for gennemsnittet med Newey-West (Bartlett) og småprøvekorrektion som i v2."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    e = x - x.mean()
    s = e @ e
    for l in range(1, lags + 1):
        s += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l])
    var = s / n * n / (n - 1)          # varians af x; V(mean) = var / n
    return x.mean() / np.sqrt(var / n)


def ols_beta(y, X):
    """OLS med konstant; returnerer koefficienter og NW-t-værdier."""
    y = np.asarray(y, float)
    X = np.column_stack([np.ones(len(y)), np.asarray(X, float).reshape(len(y), -1)])
    n, k = X.shape
    XtXi = np.linalg.inv(X.T @ X)
    b = XtXi @ X.T @ y
    e = y - X @ b
    Xe = X * e[:, None]
    S = Xe.T @ Xe
    for l in range(1, NW_LAGS + 1):
        G = Xe[l:].T @ Xe[:-l]
        S += (1 - l / (NW_LAGS + 1)) * (G + G.T)
    V = XtXi @ S @ XtXi * n / (n - k)
    return b, b / np.sqrt(np.diag(V))


def noegletal(r, navn="", dusd=None, dvix=None):
    """r: simple månedlige afkast (decimal)."""
    from scipy import stats
    r = r.dropna()
    n = len(r)
    mu, sd = r.mean(), r.std()
    t = nw_t(r.values)
    formue = (1 + r).cumprod()
    dd = formue / formue.cummax() - 1
    out = dict(navn=navn, start=str(r.index.min().date()), slut=str(r.index.max().date()), n=n,
               afkast_pa=100 * 12 * mu, vol_pa=100 * np.sqrt(12) * sd, sharpe=np.sqrt(12) * mu / sd,
               t_nw=t, p_ensidet=float(1 - stats.norm.cdf(t)),
               max_dd=100 * dd.min(), skaevhed=float(stats.skew(r)), vaerste_md=100 * r.min(),
               hitrate=float((r > 0).mean()))
    if dusd is not None:
        d = pd.concat([r.rename("r"), dusd.rename("x")], axis=1).dropna()
        b, tt = ols_beta(d["r"].values, d["x"].values)
        out["beta_dUSD_AFE"] = float(100 * b[1])       # r i decimal, dUSD i % -> % afkast pr. 1 % dollar
        out["t_beta_dUSD_AFE"] = float(tt[1])
    if dvix is not None:
        d = pd.concat([r.rename("r"), dvix.rename("x")], axis=1).dropna()
        b, tt = ols_beta(d["r"].values, d["x"].values)
        out["beta_dVIX_pct_pr_point"] = float(100 * b[1])
        out["t_beta_dVIX"] = float(tt[1])
    return out


def stationaer_bootstrap_idx(n, blok, B, rng):
    """Politis-Romano stationær bootstrap: B x n indeksmatrix."""
    p = 1.0 / blok
    idx = np.empty((B, n), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, B)
    ny = rng.random((B, n)) < p
    spring = rng.integers(0, n, (B, n))
    for j in range(1, n):
        idx[:, j] = np.where(ny[:, j], spring[:, j], (idx[:, j - 1] + 1) % n)
    return idx


def romano_wolf(R, B=BOOT_N, blok=BOOT_BLOK, seed=SEED):
    """Ensidet Romano-Wolf-stepdown (maks-t) for H0: mu_j <= 0. R: T x K (fælles datoer)."""
    R = np.asarray(R, float)
    T, K = R.shape
    mu = R.mean(axis=0)
    sd = R.std(axis=0, ddof=1)
    t_obs = mu / (sd / np.sqrt(T))
    rng = np.random.default_rng(seed)
    idx = stationaer_bootstrap_idx(T, blok, B, rng)
    tb = np.empty((B, K))
    for k in range(K):
        x = R[:, k][idx] - mu[k]                  # pålægger nulhypotesen
        tb[:, k] = x.mean(axis=1) / (x.std(axis=1, ddof=1) / np.sqrt(T))
    orden = np.argsort(-t_obs)
    p_adj = np.empty(K)
    tilbage = list(orden)
    forrige = 0.0
    for j in orden:
        maks = tb[:, tilbage].max(axis=1)
        p = float((maks >= t_obs[j]).mean())
        p = max(p, forrige)
        p_adj[j] = p
        forrige = p
        tilbage.remove(j)
    p_enkelt = np.array([float((tb[:, k] >= t_obs[k]).mean()) for k in range(K)])
    return t_obs, p_enkelt, p_adj


def holm(p):
    p = np.asarray(p, float)
    K = len(p)
    orden = np.argsort(p)
    adj = np.empty(K)
    forrige = 0.0
    for i, j in enumerate(orden):
        v = min(1.0, (K - i) * p[j])
        v = max(v, forrige)
        adj[j] = v
        forrige = v
    return adj


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def simpel(x_log_pct):
    return np.exp(x_log_pct / 100.0) - 1.0


def byg_data(raa):
    """Returnerer dict med afkastmatricer (simple, decimal), signaler, afdækning m.m."""
    panel = hg.byg_afkast(raa, "afe")
    piv = lambda k: panel.pivot(index="dato", columns="valuta", values=k).reindex(columns=LANDE)  # noqa: E731
    A, H = piv("A_USD_uafd"), piv("H_USD_afd")
    fx = piv("fx_USD")
    idx = A.index
    i_us = raa["POL_US"].shift(1).reindex(idx)            # rente kendt ved månedens start
    i_ea = raa["POL_EA"].shift(1).reindex(idx)

    lx = {"A": A.sub(i_us / 12, axis=0), "FX": A - H, "D": H.sub(i_us / 12, axis=0)}
    x = {k: simpel(v) for k, v in lx.items()}

    upe = raa["USD_PER_EUR"].reindex(idx)
    h_log = -100 * np.log(upe / upe.shift(1)) + (i_us - i_ea) / 12
    h = simpel(h_log)
    afe = raa["USD_AFE"].reindex(idx)
    dusd = 100 * np.log(afe / afe.shift(1))
    h_afe = simpel(dusd + (i_us - i_ea) / 12)              # robusthed: AFE (kurvrente ~ euroområdet)
    dvix = raa["VIX"].diff().reindex(idx) if "VIX" in raa else None

    # Signaler ved udgangen af måned t (som v2)
    pol = pd.DataFrame({c: raa[f"POL_{c}"] for c in LANDE}).shift(1).reindex(idx)
    carry = pol.sub(raa["POL_US"].shift(1).reindex(idx), axis=0)
    y10 = pd.DataFrame({c: raa.get(f"yield10_{c}") for c in LANDE}).reindex(idx)
    spaend = y10 - pol
    # v2's komposit
    if all(f"REER_{c}" in raa for c in LANDE):
        lreer = pd.DataFrame({c: np.log(raa[f"REER_{c}"]) for c in LANDE})
        val = (-(lreer - lreer.expanding(36).mean()).shift(1) * 100).reindex(idx)
    else:
        val = pd.DataFrame(np.nan, index=idx, columns=LANDE)
    mom = fx.rolling(12).sum().shift(1).reindex(idx)
    z = {}
    for k, s in {"carry": carry, "mom": mom, "value": val}.items():
        s = s.where(A.notna())
        z[k] = s.sub(s.mean(axis=1), axis=0).div(s.std(axis=1), axis=0)
    komposit = pd.concat([z["carry"], z["mom"], z["value"]]).groupby(level=0).mean().reindex(idx)

    W = hg.vaegte(list(idx))
    W = W.reindex(idx).fillna(0.0) if isinstance(W, pd.DataFrame) else pd.DataFrame(
        {c: W.get(c, 0.0) for c in LANDE}, index=idx)
    W = W.reindex(columns=LANDE).fillna(0.0)

    return dict(x=x, lx=lx, h=h, h_afe=h_afe, dusd=dusd, dvix=dvix, A=A, upe=upe,
                sig={"carry": carry, "spaend": spaend, "komposit": komposit}, W=W, idx=idx)


def rullende_beta(xc, h, vindue=BETA_VINDUE, min_n=BETA_MIN):
    """Beta for hver kolonne i xc på h over de seneste `vindue` måneder til og med t."""
    out = pd.DataFrame(index=xc.index, columns=xc.columns, dtype=float)
    for c in xc.columns:
        d = pd.concat([xc[c].rename("y"), h.rename("h")], axis=1)
        m = d.notna().all(axis=1)
        y = d["y"].where(m)
        hh = d["h"].where(m)
        n = m.astype(float).rolling(vindue, min_periods=1).sum()
        sy = y.rolling(vindue, min_periods=1).sum()
        sh = hh.rolling(vindue, min_periods=1).sum()
        syh = (y * hh).rolling(vindue, min_periods=1).sum()
        shh = (hh * hh).rolling(vindue, min_periods=1).sum()
        cov = syh - sy * sh / n
        var = shh - sh * sh / n
        b = cov / var
        out[c] = b.where(n >= min_n)
    return out


# ---------------------------------------------------------------------------
# Strategi
# ---------------------------------------------------------------------------
def rangvaegte(s):
    """Asness-Moskowitz-Pedersen: w = k (rang - gns. rang), sum|w| = 2."""
    r = s.rank(method="average")
    w = r - r.mean()
    a = w.abs().sum()
    return w * (2.0 / a) if a > 0 else w * 0.0


def top_bund_vaegte(s, k=4):
    o = s.sort_values()
    w = pd.Series(0.0, index=s.index)
    w[o.index[-k:]] = 1.0 / k
    w[o.index[:k]] = -1.0 / k
    return w


def strategi(D, aktiv="A", signal="carry", afdaek=True, vaegtning="rang", omk_land=OMK_LAND,
             omk_afd=OMK_AFD, vindue=BETA_VINDUE, h_navn="h", univers=None, ekskl=(), start=None):
    """Returnerer DataFrame med afkastkomponenter pr. måned (dateret ved afkastmåneden)."""
    x = D["x"][aktiv]
    h = D[h_navn]
    s_all = D["sig"][signal]
    beta = rullende_beta(x, h, vindue=vindue)
    idx = D["idx"]
    rows = {}
    w_prev = pd.Series(0.0, index=LANDE)
    q_prev = 0.0
    for i in range(len(idx) - 1):
        t, t1 = idx[i], idx[i + 1]
        s = s_all.loc[t]
        ok = s.notna() & beta.loc[t].notna() & x.loc[t1].notna()
        if univers == "investerbar":
            ok &= D["W"].loc[t] > 0
        for c in ekskl:
            ok[c] = False
        s = s[ok]
        if len(s) < MIN_LANDE:
            continue
        w = rangvaegte(s) if vaegtning == "rang" else top_bund_vaegte(s)
        w = w.reindex(LANDE).fillna(0.0)
        bP = float((w * beta.loc[t].fillna(0.0)).sum())
        q = -bP if afdaek else 0.0
        r_land = float((w * x.loc[t1].fillna(0.0)).sum())
        r_afd = q * float(h.loc[t1]) if afdaek else 0.0
        oms_land = float((w - w_prev).abs().sum())
        oms_afd = abs(q - q_prev)
        omk = omk_land * oms_land + omk_afd * oms_afd
        rows[t1] = dict(r_land=r_land, r_afd=r_afd, omk=omk, brutto=r_land + r_afd, netto=r_land + r_afd - omk,
                        oms_land=oms_land, oms_afd=oms_afd, beta_P=bP, q=q, n_lande=int(len(s)))
        w_prev, q_prev = w, q
    out = pd.DataFrame(rows).T
    if start is not None:
        out = out.loc[start:]
    return out


def fondsvariant(D, signal="carry", tilt=TILT, omk_land=OMK_LAND, omk_afd=OMK_AFD):
    """EMLC-benchmark (investerbart) + 0,5 x rangvægte, vægte >= 0, aktiv dollarbeta afdækket."""
    xA = D["x"]["A"]
    h = D["h"]
    beta = rullende_beta(xA, h)
    A = simpel(D["A"])                                  # totalafkast i USD (simpelt)
    idx = D["idx"]
    upe = D["upe"]
    rows = {}
    f_prev = pd.Series(0.0, index=LANDE)
    q_prev = 0.0
    for i in range(len(idx) - 1):
        t, t1 = idx[i], idx[i + 1]
        Wt = D["W"].loc[t]
        s = D["sig"][signal].loc[t]
        ok = s.notna() & beta.loc[t].notna() & A.loc[t1].notna() & (Wt > 0)
        s = s[ok]
        if len(s) < MIN_LANDE:
            continue
        b = Wt[s.index] / Wt[s.index].sum()
        a = tilt * rangvaegte(s)
        f = (b + a).clip(lower=0.0)
        f = f / f.sum()
        b, f = b.reindex(LANDE).fillna(0.0), f.reindex(LANDE).fillna(0.0)
        akt_beta = float(((f - b) * beta.loc[t].fillna(0.0)).sum())
        q = -akt_beta
        r1 = A.loc[t1].fillna(0.0)
        r_b = float((b * r1).sum())
        r_f = float((f * r1).sum()) + q * float(h.loc[t1])
        oms = float((f - f_prev).abs().sum())
        omk = omk_land * oms + omk_afd * abs(q - q_prev)
        r_f_net = r_f - omk
        deur = upe.loc[t1] / upe.loc[t] - 1                # USD pr. EUR, simpel ændring
        rows[t1] = dict(fond_usd=r_f_net, bench_usd=r_b, aktiv=r_f_net - r_b, oms=oms, q=q,
                        fond_eur=(1 + r_f_net) / (1 + deur) - 1, bench_eur=(1 + r_b) / (1 + deur) - 1)
        f_prev, q_prev = f, q
    return pd.DataFrame(rows).T


# ---------------------------------------------------------------------------
# Syntetiske data (test af motoren)
# ---------------------------------------------------------------------------
def syntetisk(praemie, seed=1):
    """12 lande, 2003-2026. praemie='null': UIP holder (ingen carry-præmie);
    'carry': valutaoverskudsafkast = 0,5 x renteforskel (indplantet præmie)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2002-12-31", "2026-11-30", freq="ME")
    n = len(idx)
    f = rng.normal(0, 2.0, n)                                   # dollarfaktor (log %, AFE)
    raa = pd.DataFrame(index=idx)
    raa["USD_AFE"] = 100 * np.exp(np.cumsum(f) / 100)
    raa["USD_BROAD"] = raa["USD_AFE"]
    eur = -1.0 * f + rng.normal(0, 0.8, n)                     # EUR/USD ændring (log %)
    raa["USD_PER_EUR"] = 1.2 * np.exp(np.cumsum(eur) / 100)
    raa["POL_US"] = np.clip(2 + np.cumsum(rng.normal(0, 0.15, n)), 0, 6)
    raa["POL_EA"] = np.clip(1 + np.cumsum(rng.normal(0, 0.12, n)), -0.5, 4)
    raa["VIX"] = 20 + np.cumsum(rng.normal(0, 1, n)) * 0.2
    niv = np.linspace(2, 11, 12)
    kappa = 0.5 if praemie == "carry" else 0.0
    for j, c in enumerate(LANDE):
        pol = np.clip(niv[j] + np.cumsum(rng.normal(0, 0.2, n)) * 0.5, 0.25, 20)
        raa[f"POL_{c}"] = pol
        bet = -0.4 - 0.12 * j                                    # højrentelande har højere dollarbeta
        diff = (np.r_[pol[0], pol[:-1]] - np.r_[raa["POL_US"].iloc[0], raa["POL_US"].values[:-1]]) / 12
        # forventet valutaafkast = -(1-kappa) x renteforskel (UIP: -1 x forskel)
        fx_afk = -(1 - kappa) * diff + bet * f + rng.normal(0, 2.0, n)   # log % ændring i lokal valuta mod USD
        S = 3.0 * np.exp(-np.cumsum(fx_afk) / 100)              # lokal valuta pr. USD
        raa[f"SPOT_{c}"] = S
        y = np.clip(pol + 1.0 + np.cumsum(rng.normal(0, 0.12, n)) * 0.3, 0.5, 25)
        raa[f"yield10_{c}"] = y
        raa[f"REER_{c}"] = 100 * np.exp(np.cumsum(rng.normal(0, 1.5, n)) / 100)
    raa.index.name = "dato"
    return raa


# ---------------------------------------------------------------------------
# Figurer
# ---------------------------------------------------------------------------
def tegn(serier, fv, ud):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    fig, axs = plt.subplots(1, 2, figsize=(9.0, 3.4))
    ax = axs[0]
    for k, farve, navn in [("P", "#1f4e9c", "P: dollar-neutral carry (netto)"),
                           ("P_uden_afd", "#c0504d", "Samme uden dollarafdækning"),
                           ("F2", "#4f8f6a", "F2: kun valuta (termin)")]:
        s = serier[k].dropna()
        ax.plot(100 * ((1 + s).cumprod() - 1), color=farve, lw=1.3 if k == "P" else 1.0, label=navn)
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("Kumuleret afkast, %")
    ax.set_title("Long–short på tværs af 12 lande", fontsize=9)
    ax.legend(frameon=False, fontsize=7)
    ax = axs[1]
    s = fv["aktiv"].dropna()
    ax.plot(100 * ((1 + s).cumprod() - 1), color="#1f4e9c", lw=1.3)
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_title("Fondsvariant: merafkast mod EMLC-vægtet", fontsize=9)
    ax.set_ylabel("Kumuleret merafkast, %")
    fig.tight_layout()
    fig.savefig(ud / "fig_v3.png", dpi=160)
    fig.savefig(ud / "fig_v3.pdf")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Kørsel
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raa", default=str(ROD / "data/gratis/raa_maanedlig.csv"))
    ap.add_argument("--syntetisk", choices=["null", "carry"])
    ap.add_argument("--ud", default=None)
    args = ap.parse_args()

    if args.syntetisk:
        raa = syntetisk(args.syntetisk)
        ud = Path(args.ud or ROD / f"v3/resultater_syntetisk_{args.syntetisk}")
    else:
        raa = pd.read_csv(args.raa, index_col=0, parse_dates=True)
        for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
            s = hg.manuel(p.stem)
            if s is not None and len(s):
                raa[p.stem] = hg.ultimo(s).reindex(raa.index)
        ud = Path(args.ud or ROD / "v3/resultater")
    ud.mkdir(parents=True, exist_ok=True)

    import os
    os.chdir(ROD)                               # hg.vaegte læser data/manuelt/ relativt
    D = byg_data(raa)
    R = {}

    # --- Familien F ---------------------------------------------------------
    fam_spec = {"P": dict(aktiv="A", signal="carry"),
                "F2": dict(aktiv="FX", signal="carry"),
                "F3": dict(aktiv="D", signal="spaend"),
                "F4": dict(aktiv="A", signal="komposit")}
    fam = {k: strategi(D, **v) for k, v in fam_spec.items()}
    start = fam["P"].index.min()
    fam = {k: v.loc[start:] for k, v in fam.items()}
    R["evaluering_start"] = str(start.date())
    R["familie"] = {k: noegletal(v["netto"], k, D["dusd"], D["dvix"]) for k, v in fam.items()}
    for k, v in fam.items():
        R["familie"][k].update(omsaetning_land_pr_md=float(v["oms_land"].mean()),
                               omk_pa=100 * 12 * float(v["omk"].mean()),
                               afdaekning_bidrag_pa=100 * 12 * float(v["r_afd"].mean()),
                               gns_lande=float(v["n_lande"].mean()))
    faelles = pd.concat({k: v["netto"] for k, v in fam.items()}, axis=1).dropna()
    t_obs, p_boot, p_rw = romano_wolf(faelles.values)
    p_nw = [R["familie"][k]["p_ensidet"] for k in faelles.columns]
    p_holm = holm(p_nw)
    R["test"] = {k: dict(t_nw=R["familie"][k]["t_nw"], p_nw=p_nw[j], p_holm=float(p_holm[j]),
                         t_boot=float(t_obs[j]), p_boot=float(p_boot[j]), p_romano_wolf=float(p_rw[j]),
                         n_faelles=len(faelles), t_over_3=bool(R["familie"][k]["t_nw"] > 3))
                 for j, k in enumerate(faelles.columns)}
    R["test"]["P"]["signifikant_efter_regel"] = bool(R["test"]["P"]["p_holm"] < 0.05 and
                                                      R["test"]["P"]["p_romano_wolf"] < 0.05)
    R["korrelation_familie"] = faelles.corr().round(3).to_dict()

    # --- Robusthed for P ----------------------------------------------------
    P = fam["P"]
    rob = {}
    kons = P["netto"] - P["r_afd"].mean()       # nul dollarpræmie: træk afdækningsbenets gns. ud
    rob["P_konservativ_nul_dollarpraemie"] = noegletal(kons, "P, konservativ")
    rob["P_brutto"] = noegletal(P["brutto"], "P, før omkostninger")
    rob["uden_afdaekning"] = noegletal(strategi(D, afdaek=False).loc[start:]["netto"], "Uden afdækning",
                                       D["dusd"], D["dvix"])
    rob["top4_bund4"] = noegletal(strategi(D, vaegtning="top4").loc[start:]["netto"], "Top 4 - bund 4",
                                  D["dusd"], D["dvix"])
    rob["top4_bund4_uden_afd"] = noegletal(strategi(D, vaegtning="top4", afdaek=False).loc[start:]["netto"],
                                           "Top 4 - bund 4, uafdækket (v2)", D["dusd"], D["dvix"])
    for o in [0.0, 0.0010, 0.0040]:
        rob[f"omk_{o*100:.2f}pct"] = noegletal(strategi(D, omk_land=o).loc[start:]["netto"], f"Omk. {o*100:.2f} %")
    brutto_mu = P["brutto"].mean()
    oms_mu = P["oms_land"].mean()
    rob["breakeven_omk_pct"] = float(100 * brutto_mu / oms_mu) if oms_mu > 0 else None
    for v in [24, 60]:
        rob[f"betavindue_{v}"] = noegletal(strategi(D, vindue=v).loc[start:]["netto"], f"Betavindue {v}",
                                           D["dusd"], D["dvix"])
    rob["afe_afdaekning"] = noegletal(strategi(D, h_navn="h_afe").loc[start:]["netto"], "AFE-afdækning",
                                      D["dusd"], D["dvix"])
    rob["uden_CNY_INR"] = noegletal(strategi(D, ekskl=("CNY", "INR")).loc[start:]["netto"], "Uden CNY og INR",
                                    D["dusd"], D["dvix"])
    inv = strategi(D, univers="investerbar")
    rob["investerbart_univers"] = noegletal(inv.loc[start:]["netto"], "Investerbart univers", D["dusd"], D["dvix"])
    nP = P["netto"]
    rob["uden_2008_2009"] = noegletal(nP[(nP.index.year < 2008) | (nP.index.year > 2009)], "Uden 2008-2009")
    for navn, a, b in [("foer_2015", None, "2014-12-31"), ("fra_2015", "2015-01-01", None),
                       ("foer_2022", None, "2021-12-31"), ("fra_2022", "2022-01-01", None)]:
        rob[navn] = noegletal(nP.loc[a:b], navn)
    R["robusthed_P"] = rob

    # --- Fondsvariant --------------------------------------------------------
    fv = fondsvariant(D).loc[start:]
    akt = fv["aktiv"]
    R["fond"] = dict(aktiv=noegletal(akt, "Aktivt afkast mod EMLC-vægtet"),
                     fond_usd=noegletal(fv["fond_usd"], "Fond, USD"), bench_usd=noegletal(fv["bench_usd"], "Benchmark, USD"),
                     fond_eur=noegletal(fv["fond_eur"], "Fond, EUR"), bench_eur=noegletal(fv["bench_eur"], "Benchmark, EUR"),
                     omsaetning_pr_md=float(fv["oms"].mean()))
    R["fond"]["aktiv"]["tracking_error_pa"] = R["fond"]["aktiv"]["vol_pa"]
    R["fond"]["aktiv"]["ir"] = R["fond"]["aktiv"]["sharpe"]

    # --- Gem ----------------------------------------------------------------
    def js(o):
        if isinstance(o, dict):
            return {str(k): js(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [js(v) for v in o]
        if isinstance(o, (np.floating, np.integer)):
            return float(o)
        if isinstance(o, np.bool_):
            return bool(o)
        return o
    (ud / "resultater_v3.json").write_text(json.dumps(js(R), indent=1, ensure_ascii=False), encoding="utf-8")
    serier = pd.concat({**{k: v["netto"] for k, v in fam.items()},
                        "P_uden_afd": strategi(D, afdaek=False).loc[start:]["netto"],
                        "P_afd_ben": P["r_afd"], "fond_aktiv": akt}, axis=1)
    serier.to_csv(ud / "serier_v3.csv")
    P.to_csv(ud / "P_detaljer.csv")
    fv.to_csv(ud / "fond_detaljer.csv")
    tegn(serier, fv, ud)

    # kort udskrift
    print(f"\nEvaluering fra {R['evaluering_start']}")
    print(f"{'':6s}{'afk%':>7s}{'vol%':>7s}{'SR':>6s}{'t_NW':>7s}{'p_holm':>8s}{'p_RW':>7s}{'maxDD':>8s}{'betaUSD':>9s}")
    for k in fam:
        a, b = R["familie"][k], R["test"][k]
        print(f"{k:6s}{a['afkast_pa']:7.2f}{a['vol_pa']:7.2f}{a['sharpe']:6.2f}{a['t_nw']:7.2f}"
              f"{b['p_holm']:8.3f}{b['p_romano_wolf']:7.3f}{a['max_dd']:8.1f}{a.get('beta_dUSD_AFE', np.nan):9.3f}")
    print("P signifikant efter regel:", R["test"]["P"]["signifikant_efter_regel"])
    for k, v in rob.items():
        if isinstance(v, dict):
            print(f"  {k:32s} afk {v['afkast_pa']:6.2f}  SR {v['sharpe']:5.2f}  t {v['t_nw']:5.2f}")
        else:
            print(f"  {k:32s} {v}")
    a = R["fond"]["aktiv"]
    print(f"Fond: aktivt {a['afkast_pa']:.2f} % p.a., TE {a['vol_pa']:.2f}, IR {a['sharpe']:.2f}, t {a['t_nw']:.2f}")
    print("Output:", ud)


if __name__ == "__main__":
    main()
