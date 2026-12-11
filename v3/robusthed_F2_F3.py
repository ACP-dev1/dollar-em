"""
robusthed_F2_F3.py  -  beskrivende robusthed for de to strategier, der bestod den forhåndsregistrerede test
(F2: dollar-neutral valuta-carry; F3: dollar-neutral varigheds-carry), samt 50/50-kombinationen.

Intet her bruges til at vælge parametre: alle varianter er dem, der var listet for P i
FORHAANDSREGISTRERING.md afsnit 7, anvendt på F2 og F3, plus jackknife over lande og kriseperioder.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD / "v3"))
sys.path.insert(0, str(ROD))
import backtest_v3 as bt  # noqa: E402
import hent_gratis_data as hg  # noqa: E402

os.chdir(ROD)
raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True)
for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
    s = hg.manuel(p.stem)
    if s is not None and len(s):
        raa[p.stem] = hg.ultimo(s).reindex(raa.index)
D = bt.byg_data(raa)

SPEC = {"F2": dict(aktiv="FX", signal="carry"), "F3": dict(aktiv="D", signal="spaend")}
START = pd.Timestamp("2005-02-28")          # fælles evalueringsstart fra hovedkørslen


def kor(**kw):
    out = {}
    for k, v in SPEC.items():
        out[k] = bt.strategi(D, **{**v, **kw}).loc[START:]
    return out


def kombi(f2, f3):
    d = pd.concat([f2.rename("F2"), f3.rename("F3")], axis=1).dropna()
    return 0.5 * d["F2"] + 0.5 * d["F3"]


def nt(r, navn):
    x = bt.noegletal(r, navn, D["dusd"], D["dvix"])
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in x.items()
            if k in ("start", "slut", "n", "afkast_pa", "vol_pa", "sharpe", "t_nw", "max_dd", "skaevhed",
                     "vaerste_md", "hitrate", "beta_dUSD_AFE", "t_beta_dUSD_AFE", "beta_dVIX_pct_pr_point")}


R = {}
basis = kor()
R["basis"] = {k: nt(v["netto"], k) for k, v in basis.items()}
K = kombi(basis["F2"]["netto"], basis["F3"]["netto"])
R["basis"]["Kombi_50_50"] = nt(K, "50/50 F2+F3")
R["basis"]["Kombi_brutto"] = nt(kombi(basis["F2"]["brutto"], basis["F3"]["brutto"]), "50/50 brutto")
R["korrelation_F2_F3"] = float(pd.concat([basis["F2"]["netto"], basis["F3"]["netto"]], axis=1).dropna().corr().iloc[0, 1])

# Varianter (samme liste som for P)
var = {
    "uden_afdaekning": dict(afdaek=False),
    "top4_bund4": dict(vaegtning="top4"),
    "omk_0.00": dict(omk_land=0.0), "omk_0.10": dict(omk_land=0.0010), "omk_0.40": dict(omk_land=0.0040),
    "betavindue_24": dict(vindue=24), "betavindue_60": dict(vindue=60),
    "afe_afdaekning": dict(h_navn="h_afe"),
    "uden_CNY_INR": dict(ekskl=("CNY", "INR")),
    "investerbart_univers": dict(univers="investerbar"),
}
R["varianter"] = {}
for navn, kw in var.items():
    v = kor(**kw)
    R["varianter"][navn] = {k: nt(s["netto"], k) for k, s in v.items()}
    R["varianter"][navn]["Kombi_50_50"] = nt(kombi(v["F2"]["netto"], v["F3"]["netto"]), "kombi")

# Breakeven-omkostning
R["breakeven_omk_pct"] = {k: float(100 * v["brutto"].mean() / v["oms_land"].mean()) for k, v in basis.items()}
R["omsaetning_pr_md"] = {k: float(v["oms_land"].mean()) for k, v in basis.items()}

# Delperioder
per = {"2005-2014": ("2005-01-01", "2014-12-31"), "2015-2026": ("2015-01-01", None),
       "2005-2021": ("2005-01-01", "2021-12-31"), "2022-2026": ("2022-01-01", None),
       "uden_2008_2009": None}
R["delperioder"] = {}
serier = {"F2": basis["F2"]["netto"], "F3": basis["F3"]["netto"], "Kombi": K}
for navn, ab in per.items():
    R["delperioder"][navn] = {}
    for k, s in serier.items():
        x = s[(s.index.year < 2008) | (s.index.year > 2009)] if ab is None else s.loc[ab[0]:ab[1]]
        R["delperioder"][navn][k] = nt(x, k)

# Jackknife: udelad ét land ad gangen
R["jackknife"] = {}
for c in bt.LANDE:
    v = kor(ekskl=(c,))
    R["jackknife"][c] = {k: round(float(bt.nw_t(s["netto"].dropna().values)), 2) for k, s in v.items()}
    R["jackknife"][c]["Kombi"] = round(float(bt.nw_t(kombi(v["F2"]["netto"], v["F3"]["netto"]).dropna().values)), 2)

# Kalenderår
aar = pd.concat(serier, axis=1).groupby(lambda d: d.year).apply(lambda g: 100 * ((1 + g).prod() - 1))
R["aar"] = aar.round(2).to_dict()

# Kriser
kriser = {"Lehman (sep-nov 2008)": ("2008-09-01", "2008-11-30"), "Taper tantrum (maj-aug 2013)": ("2013-05-01", "2013-08-31"),
          "Kina/råvarer (aug 2015-jan 2016)": ("2015-08-01", "2016-01-31"), "EM-uro (apr-sep 2018)": ("2018-04-01", "2018-09-30"),
          "Covid (feb-mar 2020)": ("2020-02-01", "2020-03-31"), "Fed-stramning (2022)": ("2022-01-01", "2022-10-31"),
          "Nov. 2026": ("2026-11-01", "2026-11-30")}
R["kriser"] = {}
emlc = None
for navn, (a, b) in kriser.items():
    R["kriser"][navn] = {k: round(float(100 * ((1 + s.loc[a:b]).prod() - 1)), 2) for k, s in serier.items()}

# Bootstrap-p for kombinationen (beskrivende)
t, p1, padj = bt.romano_wolf(K.dropna().values.reshape(-1, 1))
R["Kombi_bootstrap"] = dict(t=float(t[0]), p_ensidet=float(p1[0]))

(ROD / "v3/resultater/robusthed_F2_F3.json").write_text(json.dumps(R, indent=1, ensure_ascii=False, default=float),
                                                       encoding="utf-8")
pd.concat({**serier, "F2_brutto": basis["F2"]["brutto"], "F3_brutto": basis["F3"]["brutto"],
           "F2_oms": basis["F2"]["oms_land"], "F3_oms": basis["F3"]["oms_land"]}, axis=1).to_csv(
    ROD / "v3/resultater/serier_F2_F3_kombi.csv")

# Udskrift
def linje(n, d):
    return (f"{n:26s} afk {d['afkast_pa']:6.2f}  vol {d['vol_pa']:5.2f}  SR {d['sharpe']:5.2f}  t {d['t_nw']:5.2f}"
            f"  DD {d['max_dd']:6.1f}  bUSD {d.get('beta_dUSD_AFE', float('nan')):6.3f}")
print("BASIS"); [print(linje(k, v)) for k, v in R["basis"].items()]
print("korrelation F2-F3:", round(R["korrelation_F2_F3"], 3), " breakeven:", R["breakeven_omk_pct"], " oms:", R["omsaetning_pr_md"])
print("Kombi bootstrap:", R["Kombi_bootstrap"])
for navn, d in R["varianter"].items():
    print(f"-- {navn}")
    for k, v in d.items():
        print("   " + linje(k, v))
for navn, d in R["delperioder"].items():
    print(f"-- {navn}")
    for k, v in d.items():
        print("   " + linje(k, v))
print("JACKKNIFE (t-værdier):")
for c, d in R["jackknife"].items():
    print(f"   uden {c}: {d}")
print("KRISER (kumuleret %):")
for n, d in R["kriser"].items():
    print(f"   {n:32s} {d}")
print("ÅR:")
print(aar.round(1).to_string())
