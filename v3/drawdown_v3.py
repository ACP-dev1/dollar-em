"""
drawdown_v3.py  -  EKSPLORATIV test af strukturelle måder at mindske drawdowns i 50/50-produktet,
mens carry-præmien i terminer og rentekurver bevares. Varianterne blev låst, før testen blev kørt,
og alle rapporteres.

V0  Basis: F2 + F3 som forhåndsregistreret (rangvægte, EUR/USD-afdækning af dollarbeta).
V1  Risikobalancerede ben: vægt ~ rangafvigelse / landets 36-mdr. volatilitet; lange og korte ben
    normaliseres hver til 1.
V2  Beta-neutral til EM-markedet: benets rullende 36-mdr. beta til det EMLC-vægtede aggregat af
    samme afkasttype afdækkes med en modposition i aggregatet (i stedet for EUR/USD).
V3  Regionsneutral: rangvægte inden for Asien, Latinamerika og CEEMEA; regionerne vægtes ens.
V4  Risikoregime: eksponering = min(1, VIX' 12-mdr. gns. / VIX) ved udgangen af måneden før.
V5  V1 + V2 + V3.

Alle signaler, volatiliteter og betaer bruger kun information til og med måneden før.
Omkostninger: 0,20 % pr. enhed omsætning i landepositioner og aggregatafdækning.
"""
import json
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD / "v3"))
sys.path.insert(0, str(ROD))
import backtest_v3 as bt  # noqa: E402
import hent_gratis_data as hg  # noqa: E402

warnings.filterwarnings("ignore")
os.chdir(ROD)
raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True)
for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
    s = hg.manuel(p.stem)
    if s is not None and len(s):
        raa[p.stem] = hg.ultimo(s).reindex(raa.index)
D = bt.byg_data(raa)
L = bt.LANDE
REGION = {"CNY": "Asien", "INR": "Asien", "IDR": "Asien", "MYR": "Asien", "THB": "Asien",
          "MXN": "LatAm", "BRL": "LatAm", "COP": "LatAm",
          "ZAR": "CEEMEA", "PLN": "CEEMEA", "CZK": "CEEMEA", "HUF": "CEEMEA"}
OMK = 0.0020
START = pd.Timestamp("2005-02-28")


def aggregat(x):
    W = D["W"]
    agg = {}
    for i in range(1, len(x.index)):
        t0, t1 = x.index[i - 1], x.index[i]
        w = W.loc[t0]
        ok = (w > 0) & x.loc[t1].notna()
        if ok.sum() >= 6:
            agg[t1] = float((w[ok] / w[ok].sum() * x.loc[t1][ok]).sum())
    return pd.Series(agg).reindex(x.index)


def vaegte(s, sd, metode):
    if metode == "rang":
        return bt.rangvaegte(s)
    if metode == "risiko":
        r = s.rank(method="average")
        a = (r - r.mean()) / sd[s.index]
        lang, kort = a.clip(lower=0), a.clip(upper=0)
        return lang / lang.sum() - kort / kort.sum() if lang.sum() > 0 and kort.sum() < 0 else a * 0
    if metode == "region":
        w = pd.Series(0.0, index=s.index)
        reg = pd.Series({c: REGION[c] for c in s.index})
        grupper = [g for g, idx in reg.groupby(reg) if len(idx) >= 2]
        for g in grupper:
            idx = reg[reg == g].index
            w[idx] = bt.rangvaegte(s[idx]) / len(grupper)
        return w


def ben(aktiv, signal, metode="rang", afd="eurusd"):
    x = D["x"][aktiv]
    sig = D["sig"][signal]
    h = D["h"]
    beta_h = bt.rullende_beta(x, h)
    sd = x.rolling(36, min_periods=24).std()
    agg = aggregat(x)
    idx = D["idx"]
    rows = {}
    w_prev, q_prev = pd.Series(0.0, index=L), 0.0
    ls_hist = []
    for i in range(len(idx) - 1):
        t, t1 = idx[i], idx[i + 1]
        s = sig.loc[t]
        ok = s.notna() & beta_h.loc[t].notna() & x.loc[t1].notna() & sd.loc[t].notna()
        s = s[ok]
        if len(s) < bt.MIN_LANDE:
            continue
        w = vaegte(s, sd.loc[t], metode).reindex(L).fillna(0.0)
        if afd == "eurusd":
            q = -float((w * beta_h.loc[t].fillna(0)).sum())
            hedge_ret = q * float(h.loc[t1])
        else:   # beta til aggregatet, estimeret på porteføljens pseudo-afkast med nuværende vægte
            hist = x.loc[:t].iloc[-36:]
            pr = (hist.fillna(0) * w).sum(axis=1)
            a = agg.loc[pr.index]
            m = a.notna()
            q = -float(np.cov(pr[m], a[m])[0, 1] / a[m].var()) if m.sum() >= 24 else 0.0
            hedge_ret = q * float(agg.loc[t1]) if pd.notna(agg.loc[t1]) else 0.0
        r = float((w * x.loc[t1].fillna(0)).sum()) + hedge_ret
        omk = OMK * float((w - w_prev).abs().sum()) + (0.0002 if afd == "eurusd" else OMK) * abs(q - q_prev)
        rows[t1] = r - omk
        w_prev, q_prev = w, q
    return pd.Series(rows).loc[START:]


def kombi(a, b):
    d = pd.concat([a, b], axis=1).dropna()
    return 0.5 * d.iloc[:, 0] + 0.5 * d.iloc[:, 1]


def bench():
    A = np.exp(D["A"] / 100) - 1
    return aggregat(A)


B = bench()
rf = (raa["POL_US"].shift(1) / 1200)


def stats(r, navn):
    r = r.dropna()
    f = (1 + r).cumprod()
    kum = lambda a, b: 100 * ((1 + r.loc[a:b]).prod() - 1)  # noqa: E731
    bb = B.reindex(r.index) - rf.reindex(r.index)
    m = bb.notna()
    beta = np.polyfit(bb[m], r[m], 1)[0]
    # gennemsnitligt tab i de 12 værste måneder for benchmark (krisemåneder)
    vaerste_b = bb.nsmallest(12).index
    return dict(variant=navn, afkast=1200 * r.mean(), vol=100 * np.sqrt(12) * r.std(),
                sharpe=np.sqrt(12) * r.mean() / r.std(), t=bt.nw_t(r.values),
                maks_fald=100 * (f / f.cummax() - 1).min(), vaerste_md=100 * r.min(),
                calmar=(1200 * r.mean()) / abs(100 * (f / f.cummax() - 1).min()),
                efteraar_2008=kum("2008-09", "2008-11"), covid=kum("2020-02", "2020-03"),
                beta_bench=beta, korr_bench=float(np.corrcoef(bb[m], r[m])[0, 1]),
                i_bench_krise=100 * r.reindex(vaerste_b).mean())


res = {}
V = {
    "V0 Basis": dict(metode="rang", afd="eurusd"),
    "V1 Risikobalancerede ben": dict(metode="risiko", afd="eurusd"),
    "V2 Beta-neutral til EM-markedet": dict(metode="rang", afd="aggregat"),
    "V3 Regionsneutral": dict(metode="region", afd="eurusd"),
    "V5 V1+V2+V3": dict(metode="risikoregion", afd="aggregat"),
}


def vaegte_v5(s, sd):
    w = pd.Series(0.0, index=s.index)
    reg = pd.Series({c: REGION[c] for c in s.index})
    grupper = [g for g, idx in reg.groupby(reg) if len(idx) >= 2]
    for g in grupper:
        idx = reg[reg == g].index
        w[idx] = vaegte(s[idx], sd, "risiko") / len(grupper)
    return w


_orig = vaegte


def vaegte(s, sd, metode):  # noqa: F811
    if metode == "risikoregion":
        return vaegte_v5(s, sd)
    return _orig(s, sd, metode)


serier = {}
for navn, kw in V.items():
    f2 = ben("FX", "carry", **kw)
    f3 = ben("D", "spaend", **kw)
    serier[navn] = kombi(f2, f3)
vix = raa["VIX"]
skala = (vix.rolling(12).mean() / vix).clip(upper=1).shift(1).reindex(serier["V0 Basis"].index)   # VIX kendt ved månedens start
serier["V4 Risikoregime (VIX)"] = (serier["V0 Basis"] * skala).dropna()
orden = ["V0 Basis", "V1 Risikobalancerede ben", "V2 Beta-neutral til EM-markedet", "V3 Regionsneutral",
         "V4 Risikoregime (VIX)", "V5 V1+V2+V3"]
tab = pd.DataFrame([stats(serier[k], k) for k in orden]).set_index("variant")
# fælles risikoniveau: skaler hver variant til basisvolatiliteten, så faldene kan sammenlignes
vol0 = serier["V0 Basis"].std()
tab2 = pd.DataFrame([stats(serier[k] * vol0 / serier[k].std(), k) for k in orden]).set_index("variant")
pd.concat(serier, axis=1).to_csv(ROD / "v3/resultater/serier_drawdown_v3.csv")
(ROD / "v3/resultater/drawdown_v3.json").write_text(
    json.dumps({"som_de_er": tab.round(4).reset_index().to_dict("records"),
                "samme_vol": tab2.round(4).reset_index().to_dict("records")}, indent=1, ensure_ascii=False),
    encoding="utf-8")
pd.set_option("display.width", 220)
print("Som de er:")
print(tab.round(2).to_string())
print("\nSkaleret til samme volatilitet som basis:")
print(tab2[["afkast", "vol", "sharpe", "maks_fald", "vaerste_md", "efteraar_2008", "covid", "i_bench_krise"]].round(2).to_string())
