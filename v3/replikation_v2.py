"""
replikation_v2.py  -  kontrol af, at v3 bruger præcis de samme data som v2.

Genberegner v2's carry long-short (top 4 - bund 4, alle 12 lande) og komposit med v2's
egen kode-logik og sammenligner med resultater/noegletal.json (5,29 % p.a., t = 2,35).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD))
import hent_gratis_data as hg  # noqa: E402


def ols_t(x, lags=3):
    x = np.asarray(x, float)
    n = len(x)
    X = np.ones((n, 1))
    e = x - x.mean()
    Xe = X * e[:, None]
    S = Xe.T @ Xe
    for l in range(1, lags + 1):
        G = Xe[l:].T @ Xe[:-l]
        S += (1 - l / (lags + 1)) * (G + G.T)
    V = S / n / n * n / (n - 1)
    return x.mean() / np.sqrt(V[0, 0])


def main(raa_sti):
    raa = pd.read_csv(raa_sti, index_col=0, parse_dates=True)
    for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
        s = hg.manuel(p.stem)
        if s is not None and len(s):
            raa[p.stem] = hg.ultimo(s).reindex(raa.index)
    panel = hg.byg_afkast(raa, "afe")
    LANDE = list(hg.LANDE)
    ret_c = panel.pivot(index="dato", columns="valuta", values="A_USD_uafd")
    pol = pd.DataFrame({c: raa[f"POL_{c}"] for c in LANDE}).shift(1)
    carry_c = pol.sub(raa["POL_US"].shift(1), axis=0).reindex(ret_c.index)
    lreer = pd.DataFrame({c: np.log(raa[f"REER_{c}"]) for c in LANDE})
    val_c = -(lreer - lreer.expanding(36).mean()).shift(1) * 100
    fx_c = panel.pivot(index="dato", columns="valuta", values="fx_USD")
    mom_c = fx_c.rolling(12).sum().shift(1)
    sig = {"carry": carry_c, "mom": mom_c.reindex(ret_c.index), "value": val_c.reindex(ret_c.index)}
    z = {}
    for k, s in sig.items():
        s = s.where(ret_c.notna())
        z[k] = s.sub(s.mean(axis=1), axis=0).div(s.std(axis=1), axis=0)
    z["komposit"] = pd.concat([z["carry"], z["mom"], z["value"]]).groupby(level=0).mean()
    ud = {}
    for k in ["carry", "komposit"]:
        ls = {}
        for t in ret_c.index[:-1]:
            s = z[k].loc[t].dropna()
            nxt = ret_c.index[ret_c.index.get_loc(t) + 1]
            r1 = ret_c.loc[nxt]
            s = s[r1.reindex(s.index).notna()]
            if len(s) < 8:
                continue
            rk = s.sort_values()
            ls[nxt] = r1[rk.index[-4:]].mean() - r1[rk.index[:4]].mean()
        ls = pd.Series(ls)
        ud[k] = dict(ls=12 * ls.mean(), t=ols_t(ls.values), n=len(ls), start=str(ls.index.min().date()))
    v2 = json.loads((ROD / "resultater/noegletal.json").read_text())["tvaersnit"]
    print("Replikation af v2 (long-short top 4 - bund 4):")
    for k in ud:
        print(f"  {k:9s} v3-data: {ud[k]['ls']:.4f} % p.a., t = {ud[k]['t']:.4f}, N = {ud[k]['n']}, start {ud[k]['start']}"
              f"   |  v2: {v2[k]['ls']:.4f}, t = {v2[k]['ls_t']:.4f}, N = {v2[k]['n']}")
    return ud, v2


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROD / "data/gratis/raa_maanedlig.csv")
