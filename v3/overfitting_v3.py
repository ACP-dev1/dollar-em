"""
overfitting_v3.py  -  test af, om den bedste variant (carry-til-risiko + VIX-regime) er overfittet.

A. Parameterfølsomhed: volatilitetsvindue (12, 24, 36, 60 mdr.) x VIX-vindue (6, 12, 24 mdr.).
B. Halvdele: Sharpe for alle varianter i 2005-2015 mod 2016-2026 (rangkorrelation).
C. PBO (probability of backtest overfitting) med kombinatorisk symmetrisk krydsvalidering
   (Bailey, Borwein, López de Prado og Zhu, 2017): 16 blokke, alle 12.870 opdelinger i to halvdele.
D. Placebo: (1) VIX-skaleringen forskudt tilfældigt i tid (bevarer fordelingen, bryder timingen);
   (2) volatiliteterne i carry-til-risiko byttet tilfældigt rundt mellem lande hver måned.
E. Deflated Sharpe Ratio med et konservativt antal forsøg (60 og 100).
"""
import itertools
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as ss

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD / "v3"))
sys.path.insert(0, str(ROD))
import backtest_v3 as bt  # noqa: E402
import hent_gratis_data as hg  # noqa: E402

warnings.filterwarnings("ignore")
os.chdir(ROD)
rng = np.random.default_rng(20261211)
raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True)
for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
    s = hg.manuel(p.stem)
    if s is not None and len(s):
        raa[p.stem] = hg.ultimo(s).reindex(raa.index)
D = bt.byg_data(raa)
L = bt.LANDE
idx = D["idx"]
START = pd.Timestamp("2005-02-28")

# ---- hurtig numpy-version af benet (samme regler som backtest_v3.strategi) ----
H = D["h"].reindex(idx).values
XF, XD = D["x"]["FX"].values, D["x"]["D"].values
BF = bt.rullende_beta(D["x"]["FX"], D["h"]).values
BD = bt.rullende_beta(D["x"]["D"], D["h"]).values
CARRY, SPAEND = D["sig"]["carry"].values, D["sig"]["spaend"].values


def rang(v):
    r = ss.rankdata(v)
    w = r - r.mean()
    return w * 2 / np.abs(w).sum()


def ben(X, S, B):
    T, N = X.shape
    ud = np.full(T, np.nan)
    w_prev, q_prev = np.zeros(N), 0.0
    for t in range(T - 1):
        ok = ~np.isnan(S[t]) & ~np.isnan(B[t]) & ~np.isnan(X[t + 1])
        if ok.sum() < 8:
            continue
        w = np.zeros(N)
        w[ok] = rang(S[t][ok])
        q = -np.sum(w[ok] * B[t][ok])
        r = np.sum(w[ok] * X[t + 1][ok]) + q * H[t + 1]
        r -= 0.002 * np.abs(w - w_prev).sum() + 0.0002 * abs(q - q_prev)
        ud[t + 1] = r
        w_prev, q_prev = w, q
    return pd.Series(ud, index=idx).loc[START:]


def sd(X, v):
    return pd.DataFrame(X).rolling(v, min_periods=min(24, v)).std().values


vix = raa["VIX"]


def vixskala(v):
    return (vix.rolling(v).mean() / vix).clip(upper=1).shift(1)


def kombi(a, b):
    return (0.5 * a + 0.5 * b).dropna()


def sharpe(r):
    r = r.dropna()
    return np.sqrt(12) * r.mean() / r.std()


def maksfald(r):
    f = (1 + r.dropna()).cumprod()
    return 100 * (f / f.cummax() - 1).min()


# kontrol: genskab V0 og O1
V0 = kombi(ben(XF, CARRY, BF), ben(XD, SPAEND, BD))
ref = pd.read_csv(ROD / "v3/resultater/serier_optimering_v3.csv", index_col=0, parse_dates=True)
assert np.allclose(V0.values, ref["V0 Basis"].dropna().loc[V0.index].values, atol=1e-12), "V0 matcher ikke"

# ---------------- A. parametergitter ----------------
print("A. Parameterfølsomhed for carry-til-risiko + VIX (Sharpe / største fald):")
gitter = {}
rows = []
for vv in [12, 24, 36, 60]:
    o1 = kombi(ben(XF, CARRY / sd(XF, vv), BF), ben(XD, SPAEND / sd(XD, vv), BD))
    gitter[f"O1 vol{vv}"] = o1
    row = {"volvindue": vv, "uden VIX": f"{sharpe(o1):.2f} / {maksfald(o1):.1f}"}
    for vw in [6, 12, 24]:
        r = (o1 * vixskala(vw).reindex(o1.index)).dropna()
        gitter[f"O1 vol{vv} + VIX{vw}"] = r
        row[f"VIX {vw}"] = f"{sharpe(r):.2f} / {maksfald(r):.1f}"
    rows.append(row)
print(pd.DataFrame(rows).set_index("volvindue").to_string())
srs = [sharpe(v) for k, v in gitter.items() if "VIX" in k]
print(f"  12 kombinationer med VIX: Sharpe fra {min(srs):.2f} til {max(srs):.2f}; basis V0 = {sharpe(V0):.2f}")

# ---------------- B. halvdele ----------------
alle = pd.concat({**{k: ref[k] for k in ref.columns}, **gitter}, axis=1).dropna()
h1 = alle.loc[:"2015-12-31"]
h2 = alle.loc["2016-01-01":]
s1 = h1.mean() / h1.std() * np.sqrt(12)
s2 = h2.mean() / h2.std() * np.sqrt(12)
rho, prho = ss.spearmanr(s1, s2)
print(f"\nB. Halvdele ({alle.index[0].date()}-2015 og 2016-2026), {alle.shape[1]} varianter:")
print(f"  Rangkorrelation mellem Sharpe i de to halvdele: {rho:.2f} (p = {prho:.3f})")
bedst1 = s1.idxmax()
print(f"  Bedste i første halvdel: {bedst1} (SR {s1[bedst1]:.2f}); i anden halvdel SR {s2[bedst1]:.2f}, "
      f"rang {int((s2 > s2[bedst1]).sum()) + 1} af {len(s2)}")
k = "O6 Carry-til-risiko + VIX"
print(f"  {k}: SR {s1[k]:.2f} i første og {s2[k]:.2f} i anden halvdel; V0: {s1['V0 Basis']:.2f} og {s2['V0 Basis']:.2f}")

# ---------------- C. PBO ----------------
M = alle.values
T = (len(M) // 16) * 16
M = M[-T:]
blokke = np.array_split(np.arange(T), 16)
logits = []
for valg in itertools.combinations(range(16), 8):
    i_s = np.concatenate([blokke[j] for j in valg])
    o_s = np.concatenate([blokke[j] for j in range(16) if j not in valg])
    sr_is = M[i_s].mean(0) / M[i_s].std(0)
    sr_os = M[o_s].mean(0) / M[o_s].std(0)
    n_ = np.argmax(sr_is)
    rel = (ss.rankdata(sr_os)[n_]) / (M.shape[1] + 1)
    logits.append(np.log(rel / (1 - rel)))
logits = np.array(logits)
pbo = float((logits < 0).mean())
print(f"\nC. PBO over {M.shape[1]} varianter og {len(logits)} opdelinger: {pbo:.3f} "
      f"(andel af opdelinger, hvor den bedste i stikprøven ender under medianen uden for den)")

# ---------------- D. placebo ----------------
O1 = gitter["O1 vol36"]
ægte_vix = sharpe((O1 * vixskala(12).reindex(O1.index)).dropna())
sk = vixskala(12).reindex(O1.index).values
pl = []
for _ in range(1000):
    k_ = rng.integers(24, len(sk) - 24)
    pl.append(sharpe(pd.Series(O1.values * np.roll(sk, k_), index=O1.index)))
p_vix = float((np.array(pl) >= ægte_vix).mean())
print(f"\nD1. VIX-timing: ægte Sharpe {ægte_vix:.2f}; tilfældigt forskudt VIX-skala: median {np.median(pl):.2f}, "
      f"95 %-fraktil {np.quantile(pl, 0.95):.2f}; p = {p_vix:.3f}")

sdF, sdD = sd(XF, 36), sd(XD, 36)
ægte_o1 = sharpe(O1)
pl2 = []
for _ in range(300):
    pF, pD = sdF.copy(), sdD.copy()
    for t in range(len(pF)):
        pF[t] = pF[t][rng.permutation(len(L))]
        pD[t] = pD[t][rng.permutation(len(L))]
    pl2.append(sharpe(kombi(ben(XF, CARRY / pF, BF), ben(XD, SPAEND / pD, BD))))
p_o1 = float((np.array(pl2) >= ægte_o1).mean())
print(f"D2. Carry-til-risiko: ægte Sharpe {ægte_o1:.2f}; med volatiliteter byttet mellem lande: median "
      f"{np.median(pl2):.2f}, 95 %-fraktil {np.quantile(pl2, 0.95):.2f}; p = {p_o1:.3f}")

# ---------------- E. DSR ----------------
r = alle[k]
srm = r.mean() / r.std()
g3, g4 = ss.skew(r), ss.kurtosis(r, fisher=False)
sr_var = float((alle.mean() / alle.std()).var())
for N in [25, 60, 100]:
    em = 0.5772156649
    sr0 = np.sqrt(sr_var) * ((1 - em) * ss.norm.ppf(1 - 1 / N) + em * ss.norm.ppf(1 - 1 / (N * np.e)))
    z = (srm - sr0) * np.sqrt(len(r) - 1) / np.sqrt(1 - g3 * srm + (g4 - 1) / 4 * srm ** 2)
    print(f"E. DSR med N = {N}: {ss.norm.cdf(z):.3f} (held alene giver bedste Sharpe ~ {sr0*np.sqrt(12):.2f})")

pd.concat(gitter, axis=1).to_csv(ROD / "v3/resultater/serier_overfitting_v3.csv")
