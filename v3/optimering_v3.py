"""
optimering_v3.py  -  EKSPLORATIV runde 2: flere måder at forbedre 50/50-produktet på.
Varianterne blev låst, før testen blev kørt første gang, og alle rapporteres.

O1  Carry-til-risiko: signal = carry / landets 36-mdr. volatilitet (begge ben).
O2  Carry + value i valutabenet: gennemsnit af tværsnits-z for carry og REER-value (Jordà og Taylor, 2012).
O3  Udglattede signaler: 3-måneders gennemsnit af signalerne (lavere omsætning).
O4  Dynamiske benvægte: vægt omvendt proportional med benets 36-mdr. volatilitet i stedet for 50/50.
O5  EM-valutaregime: som VIX-reglen, men med EM-valutaernes egen realiserede volatilitet
    (gns. absolut månedlig kursændring på tværs af de 12 valutaer, 3-mdr. gns. mod 12-mdr. gns.) i stedet for VIX.
O6  VIX-regime (V4) oven på O1-O5 hver for sig.

Ærlighedstjek:
- Walk-forward: hver januar vælges den variant, der har haft den højeste Sharpe de seneste 60 måneder.
  Det viser, hvad man reelt ville have opnået ved at vælge blandt ideerne undervejs.
- Deflated Sharpe Ratio (Bailey og López de Prado, 2014) for den bedste variant med alle forsøg i
  projektet talt med.
"""
import json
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
raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True)
for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
    s = hg.manuel(p.stem)
    if s is not None and len(s):
        raa[p.stem] = hg.ultimo(s).reindex(raa.index)
D = bt.byg_data(raa)
L = bt.LANDE
START = pd.Timestamp("2005-02-28")
OMK = 0.0020


def zcs(df):
    return df.sub(df.mean(axis=1), axis=0).div(df.std(axis=1), axis=0)


def ben(x, sig):
    """Rangvægtet long-short med EUR/USD-afdækning af dollarbeta, som F2/F3."""
    h = D["h"]
    beta = bt.rullende_beta(x, h)
    idx = D["idx"]
    rows, w_prev, q_prev = {}, pd.Series(0.0, index=L), 0.0
    for i in range(len(idx) - 1):
        t, t1 = idx[i], idx[i + 1]
        s = sig.loc[t]
        ok = s.notna() & beta.loc[t].notna() & x.loc[t1].notna()
        s = s[ok]
        if len(s) < bt.MIN_LANDE:
            continue
        w = bt.rangvaegte(s).reindex(L).fillna(0.0)
        q = -float((w * beta.loc[t].fillna(0)).sum())
        r = float((w * x.loc[t1].fillna(0)).sum()) + q * float(h.loc[t1])
        r -= OMK * float((w - w_prev).abs().sum()) + 0.0002 * abs(q - q_prev)
        rows[t1] = r
        w_prev, q_prev = w, q
    return pd.Series(rows).loc[START:]


xF, xD = D["x"]["FX"], D["x"]["D"]
carry, spaend = D["sig"]["carry"], D["sig"]["spaend"]
sdF = xF.rolling(36, min_periods=24).std()
sdD = xD.rolling(36, min_periods=24).std()
lreer = pd.DataFrame({c: np.log(raa[f"REER_{c}"]) for c in L})
value = (-(lreer - lreer.expanding(36).mean()).shift(1) * 100).reindex(D["idx"])


def kombi(a, b, vaegt="50/50"):
    d = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    if vaegt == "50/50":
        return 0.5 * d.a + 0.5 * d.b
    va = d.a.rolling(36, min_periods=24).std().shift(1)
    vb = d.b.rolling(36, min_periods=24).std().shift(1)
    wa = (1 / va) / (1 / va + 1 / vb)
    wa = wa.fillna(0.5)
    # skaler, så den samlede bruttoposition er som 50/50
    return (wa * d.a + (1 - wa) * d.b)


basis_F2, basis_F3 = ben(xF, carry), ben(xD, spaend)
V = {}
V["V0 Basis"] = kombi(basis_F2, basis_F3)
V["O1 Carry-til-risiko"] = kombi(ben(xF, carry / sdF), ben(xD, spaend / sdD))
V["O2 Carry + value (valuta)"] = kombi(ben(xF, (zcs(carry) + zcs(value)) / 2), basis_F3)
V["O3 Udglattede signaler"] = kombi(ben(xF, carry.rolling(3, min_periods=1).mean()),
                                    ben(xD, spaend.rolling(3, min_periods=1).mean()))
V["O4 Dynamiske benvægte"] = kombi(basis_F2, basis_F3, "dyn")

vix = raa["VIX"]
skala_vix = (vix.rolling(12).mean() / vix).clip(upper=1).shift(1)
Sp = pd.DataFrame({c: raa[f"SPOT_{c}"] for c in L})
fxvol = (100 * np.log(Sp.shift(1) / Sp)).reindex(D["idx"])
emvol = fxvol.abs().mean(axis=1)
skala_em = (emvol.rolling(12).mean() / emvol.rolling(3).mean()).clip(upper=1).shift(1)
V["O5 EM-valutaregime"] = (V["V0 Basis"] * skala_em.reindex(V["V0 Basis"].index)).dropna()
V["V4 VIX-regime"] = (V["V0 Basis"] * skala_vix.reindex(V["V0 Basis"].index)).dropna()
for k in ["O1 Carry-til-risiko", "O2 Carry + value (valuta)", "O3 Udglattede signaler", "O4 Dynamiske benvægte"]:
    V[f"O6 {k.split(' ', 1)[1]} + VIX"] = (V[k] * skala_vix.reindex(V[k].index)).dropna()

rf = raa["POL_US"].shift(1) / 1200


def stats(r, navn):
    r = r.dropna()
    f = (1 + r).cumprod()
    kum = lambda a, b: 100 * ((1 + r.loc[a:b]).prod() - 1)  # noqa: E731
    return dict(variant=navn, afkast=1200 * r.mean(), vol=100 * np.sqrt(12) * r.std(),
                sharpe=np.sqrt(12) * r.mean() / r.std(), t=bt.nw_t(r.values),
                maks_fald=100 * (f / f.cummax() - 1).min(), efteraar_2008=kum("2008-09", "2008-11"),
                covid=kum("2020-02", "2020-03"), skaevhed=float(ss.skew(r)))


tab = pd.DataFrame([stats(v, k) for k, v in V.items()]).set_index("variant")

# Walk-forward-udvælgelse blandt alle varianter
alle = pd.concat(V, axis=1).dropna()
valg, wf = {}, {}
for aar in range(alle.index[0].year + 5, alle.index[-1].year + 1):
    hist = alle[alle.index < pd.Timestamp(f"{aar}-01-01")].iloc[-60:]
    if len(hist) < 60:
        continue
    bedst = (hist.mean() / hist.std()).idxmax()
    valg[aar] = bedst
    nu = alle.loc[str(aar), bedst]
    for d_, v_ in nu.items():
        wf[d_] = v_
wf = pd.Series(wf)
wf_stats = stats(wf, "Walk-forward-valg")
v0_samme = stats(alle["V0 Basis"].loc[wf.index], "V0 Basis, samme periode")
v4_samme = stats(alle["V4 VIX-regime"].loc[wf.index], "V4 VIX-regime, samme periode")

# Deflated Sharpe Ratio
def dsr(r, n_forsoeg, sr_var):
    r = r.dropna()
    sr = r.mean() / r.std()                      # månedlig
    g3, g4 = ss.skew(r), ss.kurtosis(r, fisher=False)
    em = 0.5772156649
    sr0 = np.sqrt(sr_var) * ((1 - em) * ss.norm.ppf(1 - 1 / n_forsoeg) + em * ss.norm.ppf(1 - 1 / (n_forsoeg * np.e)))
    z = (sr - sr0) * np.sqrt(len(r) - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return float(ss.norm.cdf(z)), float(sr0 * np.sqrt(12))


sr_m = (alle.mean() / alle.std())
bedste = sr_m.idxmax()
N_FORSOEG = 4 + 4 + 6 + len(V)        # forhåndsregistreret familie, momentum/vol-test, drawdown-runde, denne runde
dsr_p, sr0 = dsr(alle[bedste], N_FORSOEG, float(sr_m.var()))

pd.set_option("display.width", 220)
print(tab.round(2).to_string())
print("\nWalk-forward (valg hver januar ud fra seneste 60 mdr.):")
print(pd.DataFrame([wf_stats, v0_samme, v4_samme]).set_index("variant").round(2).to_string())
print("Valg pr. år:", valg)
print(f"\nDeflated Sharpe for bedste variant ({bedste}): sandsynlighed for ægte Sharpe > 0 = {dsr_p:.3f}; "
      f"forventet bedste Sharpe ved held alene = {sr0:.2f} p.a. (N = {N_FORSOEG} forsøg)")
pd.concat(V, axis=1).to_csv(ROD / "v3/resultater/serier_optimering_v3.csv")
(ROD / "v3/resultater/optimering_v3.json").write_text(json.dumps(
    dict(varianter=tab.round(4).reset_index().to_dict("records"), walk_forward=wf_stats, valg=valg,
         dsr=dict(bedste=bedste, p=dsr_p, sr0_pa=sr0, n_forsoeg=N_FORSOEG)), indent=1, ensure_ascii=False,
    default=float), encoding="utf-8")
