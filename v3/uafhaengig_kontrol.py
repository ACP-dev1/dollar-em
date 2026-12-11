"""
uafhaengig_kontrol.py  -  uafhængig genberegning af F2, F3 og 50/50-kombinationen.

Skrevet fra bunden ud fra forhåndsregistreringen; importerer hverken backtest_v3 eller
hent_gratis_data, så en fejl i dem ikke kan gå igen her. Bruger løkker i stedet for
vektoriserede rullende summer, så også betaestimaterne beregnes ad en anden vej.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROD = Path(__file__).resolve().parents[1]
L = ["CNY", "INR", "IDR", "MYR", "THB", "MXN", "BRL", "COP", "ZAR", "PLN", "CZK", "HUF"]

raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True).sort_index()
for c in L:
    p = ROD / f"data/manuelt/yield10_{c}.csv"
    if p.exists():
        m = pd.read_csv(p)
        s = pd.Series(pd.to_numeric(m.iloc[:, 1], errors="coerce").values,
                      index=pd.to_datetime(m.iloc[:, 0], errors="coerce")).dropna().sort_index()
        raa[f"yield10_{c}"] = s.resample("ME").last().reindex(raa.index)

T = raa.index
iu = raa["POL_US"].values
ie = raa["POL_EA"].values
eur = raa["USD_PER_EUR"].values


def bond_log_ret(y0, y1, n=10.0):
    c, y, m = y0 / 100, y1 / 100, n - 1 / 12
    pris = c / y * (1 - (1 + y) ** (-m)) + (1 + y) ** (-m)
    return 100 * np.log(pris - 1 + c / 12 + 1)


nT = len(T)
xFX = np.full((nT, 12), np.nan)
xD = np.full((nT, 12), np.nan)
carry = np.full((nT, 12), np.nan)
spaend = np.full((nT, 12), np.nan)
for j, c in enumerate(L):
    S = raa[f"SPOT_{c}"].values
    y = raa[f"yield10_{c}"].values
    ic = raa[f"POL_{c}"].values
    for t in range(1, nT):
        rLC = bond_log_ret(y[t - 1], y[t])
        fx = 100 * np.log(S[t - 1] / S[t])
        # afkast dateret t: renter kendt ved udgangen af t-1
        lfx = fx + (ic[t - 1] - iu[t - 1]) / 12
        ld = rLC - ic[t - 1] / 12
        xFX[t, j] = np.exp(lfx / 100) - 1
        xD[t, j] = np.exp(ld / 100) - 1
        # signaler ved udgangen af t (politikrenter med en måneds lag)
        carry[t, j] = ic[t - 1] - iu[t - 1]
        spaend[t, j] = y[t] - ic[t - 1]

h = np.full(nT, np.nan)
for t in range(1, nT):
    lh = -100 * np.log(eur[t] / eur[t - 1]) + (iu[t - 1] - ie[t - 1]) / 12
    h[t] = np.exp(lh / 100) - 1


def beta_loop(x, t, vindue=36, min_n=24):
    lo = max(0, t - vindue + 1)
    xs, hs = x[lo:t + 1], h[lo:t + 1]
    ok = ~np.isnan(xs) & ~np.isnan(hs)
    if ok.sum() < min_n:
        return np.nan
    a, b = xs[ok], hs[ok]
    return np.sum((a - a.mean()) * (b - b.mean())) / np.sum((b - b.mean()) ** 2)


def run(x, sig, omk=0.0020, omk_h=0.0002):
    out = {}
    w_prev = np.zeros(12)
    q_prev = 0.0
    for t in range(nT - 1):
        betas = np.array([beta_loop(x[:, j], t) for j in range(12)])
        ok = ~np.isnan(sig[t]) & ~np.isnan(betas) & ~np.isnan(x[t + 1])
        if ok.sum() < 8:
            continue
        s = sig[t][ok]
        rk = pd.Series(s).rank(method="average").values
        w_ok = rk - rk.mean()
        w_ok = w_ok * 2 / np.abs(w_ok).sum()
        w = np.zeros(12)
        w[ok] = w_ok
        q = -np.sum(w[ok] * betas[ok])
        r = np.sum(w[ok] * x[t + 1][ok]) + q * h[t + 1]
        r -= omk * np.abs(w - w_prev).sum() + omk_h * abs(q - q_prev)
        out[T[t + 1]] = r
        w_prev, q_prev = w, q
    return pd.Series(out)


def nw_t(r, lags=3):
    x = r.values
    n = len(x)
    e = x - x.mean()
    s = e @ e + sum(2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) for l in range(1, lags + 1))
    return x.mean() / np.sqrt(s / n / (n - 1))


F2 = run(xFX, carry)
F3 = run(xD, spaend)
start = pd.Timestamp("2005-02-28")
F2, F3 = F2.loc[start:], F3.loc[start:]
K = (0.5 * F2 + 0.5 * F3).dropna()
for navn, r in [("F2", F2), ("F3", F3), ("Kombi", K)]:
    r = r.dropna()
    print(f"{navn:6s} N={len(r)}  {r.index.min().date()}..{r.index.max().date()}  afk {1200*r.mean():.3f} % p.a."
          f"  vol {100*np.sqrt(12)*r.std():.3f}  SR {np.sqrt(12)*r.mean()/r.std():.3f}  t_NW {nw_t(r):.3f}")

# sammenlign med hovedkørslen
hoved = pd.read_csv(ROD / "v3/resultater/serier_F2_F3_kombi.csv", index_col=0, parse_dates=True)
for navn, r in [("F2", F2), ("F3", F3), ("Kombi", K)]:
    d = pd.concat([r.rename("u"), hoved[navn].rename("h")], axis=1).dropna()
    print(f"{navn}: maks. absolut forskel pr. måned mod hovedkørslen = {np.abs(d['u'] - d['h']).max():.2e} (N={len(d)})")

# F2 afviger fra hovedkørslen, fordi backtest_v3 bygger valutaafkastet som A - H, som kræver
# obligationsdata (fx BRL først fra 2007). Med samme krav her matcher F2 eksakt:
F2_m = run(np.where(np.isnan(xD), np.nan, xFX), carry).loc[start:]
d = pd.concat([F2_m.rename("u"), hoved["F2"].rename("h")], axis=1).dropna()
print(f"F2 med krav om obligationsdata: maks. forskel = {np.abs(d['u'] - d['h']).max():.2e}, "
      f"afk {1200*F2_m.mean():.3f} % p.a., t_NW {nw_t(F2_m.dropna()):.3f}")
