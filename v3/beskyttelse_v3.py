"""
beskyttelse_v3.py  -  EKSPLORATIV test af gearing kombineret med crashbeskyttelse for 50/50-produktet.

Ikke en del af forhåndsregistreringen. Varianterne nedenfor blev låst, før testen blev kørt første gang,
og alle rapporteres.

A. Model-prissat put (kører på eksisterende data, feb. 2005 - okt. 2026)
   Hver måned købes en 1-måneds put på den gearede portefølje med et gulv på -4 % for måneden.
   Prisen sættes med Black-Scholes. Den implicitte volatilitet er strategiens realiserede volatilitet
   over de seneste 12 måneder, skaleret med VIX i forhold til VIX' 12-måneders gennemsnit (så
   beskyttelsen bliver dyr, når frygten stiger), gange et tillæg k for volatilitetsrisikopræmien.
   Gearing L = 1, 2, 3; tillæg k = 1,00, 1,25, 1,50.
   Med VXEEM (fra 2011, hent_beskyttelsesdata.py) køres samme beregning med VXEEM i stedet for VIX, k = 1,25.

B. VIX-futures (kræver data/gratis/beskyttelse_maanedlig.csv; gratis CBOE-data fra 2013)
   Lang position i andenmånedens VIX-future med h = 0,05 og 0,10 pr. enhed gearing, L = 1 og 2.
   Rigtige handlede priser, ingen modelantagelser.

Al information er kendt ved månedens start (realiseret volatilitet og VIX til og med forrige måned).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD / "v3"))
import backtest_v3 as bt  # noqa: E402

GULV = -0.04
T = 1 / 12

K = pd.read_csv(ROD / "v3/resultater/serier_F2_F3_kombi.csv", index_col=0, parse_dates=True)["Kombi"].dropna()
raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True)
bes_fil = ROD / "data/gratis/beskyttelse_maanedlig.csv"
bes = pd.read_csv(bes_fil, index_col=0, parse_dates=True) if bes_fil.exists() else pd.DataFrame()


def bs_put(K_strike, sigma):
    """Put på en portefølje med værdi 1, løbetid 1 måned, rente 0 (afkast er overskudsafkast)."""
    s = sigma * np.sqrt(T)
    d1 = (np.log(1 / K_strike) + 0.5 * s ** 2) / s
    return K_strike * norm.cdf(-(d1 - s)) - norm.cdf(-d1)


def stats(r, navn, praemie=None):
    r = r.dropna()
    f = (1 + r).cumprod()
    kum = lambda a, b: 100 * ((1 + r.loc[a:b]).prod() - 1) if len(r.loc[a:b]) else np.nan  # noqa: E731
    d = dict(navn=navn, start=str(r.index.min().date()), n=len(r), afkast=1200 * r.mean(),
             vol=100 * np.sqrt(12) * r.std(), sharpe=np.sqrt(12) * r.mean() / r.std(), t=bt.nw_t(r.values),
             maks_fald=100 * (f / f.cummax() - 1).min(), vaerste_md=100 * r.min(),
             efteraar_2008=kum("2008-09", "2008-11"), covid=kum("2020-02", "2020-03"))
    if praemie is not None:
        d["praemie_pa"] = 1200 * praemie.loc[r.index].mean()
    return d


def put_strategi(L, k, frygt):
    sig_real = K.rolling(12).std().shift(1) * np.sqrt(12)
    ratio = (frygt / frygt.rolling(12).mean()).shift(1).reindex(K.index)
    sigma = (L * sig_real * ratio * k).dropna()
    rL = (L * K).loc[sigma.index]
    pris = pd.Series(bs_put(1 + GULV, sigma.values), index=sigma.index)
    udbetaling = np.maximum(GULV - rL, 0)
    return rL + udbetaling - pris, pris


res = {"A_put_VIX": [], "A_put_VXEEM": [], "B_vixfutures": []}
vix = raa["VIX"]
start_A = K.index[0] + pd.offsets.MonthEnd(13)
for L in [1, 2, 3]:
    res["A_put_VIX"].append(stats((L * K).loc[start_A:], f"{L}x uden beskyttelse"))
    for k in [1.00, 1.25, 1.50]:
        r, pris = put_strategi(L, k, vix)
        res["A_put_VIX"].append(stats(r.loc[start_A:], f"{L}x, put (gulv -4 %), tillæg {k:.2f}", pris))

if "VXEEM" in bes and bes["VXEEM"].notna().sum() > 24:
    vx = bes["VXEEM"]
    for L in [1, 2, 3]:
        r, pris = put_strategi(L, 1.25, vx)
        s0 = r.dropna().index.min()
        res["A_put_VXEEM"].append(stats((L * K).loc[s0:], f"{L}x uden beskyttelse"))
        res["A_put_VXEEM"].append(stats(r, f"{L}x, put med VXEEM, tillæg 1,25", pris))

if "VIXFUT_2M" in bes and bes["VIXFUT_2M"].notna().sum() > 24:
    vf = bes["VIXFUT_2M"].reindex(K.index)
    idx = vf.dropna().index
    for L in [1, 2]:
        res["B_vixfutures"].append(stats((L * K).loc[idx], f"{L}x uden beskyttelse"))
        for h in [0.05, 0.10]:
            res["B_vixfutures"].append(stats((L * K + h * L * vf).loc[idx], f"{L}x + {h:.2f}x{L} VIX-future"))

ud = ROD / "v3/resultater/beskyttelse_v3.json"
ud.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
for navn, rows in res.items():
    if not rows:
        print(f"\n{navn}: mangler data (kør v3/hent_beskyttelsesdata.py)")
        continue
    print(f"\n{navn}")
    print(pd.DataFrame(rows).set_index("navn").drop(columns=["start"]).round(2).to_string())
