"""
lav_paper_v3.py  -  tabeller og figurer til afsnit 4 i EM_Paper_v3.

Forudsætter, at backtest_v3.py og robusthed_F2_F3.py er kørt (de skriver til v3/resultater/).
Skriver LaTeX-tabeller og figurer til resultater/ (samme mappe som v2's tabeller).

    python3 v3/backtest_v3.py
    python3 v3/robusthed_F2_F3.py
    python3 v3/lav_paper_v3.py
"""
import json
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD / "v3"))
sys.path.insert(0, str(ROD))
import backtest_v3 as bt  # noqa: E402
import hent_gratis_data as hg  # noqa: E402

warnings.filterwarnings("ignore")
os.chdir(ROD)
UD = ROD / "resultater"
V3 = ROD / "v3/resultater"
R = json.loads((V3 / "resultater_v3.json").read_text())
RB = json.loads((V3 / "robusthed_F2_F3.json").read_text())
S = pd.read_csv(V3 / "serier_F2_F3_kombi.csv", index_col=0, parse_dates=True)

raa = pd.read_csv(ROD / "data/gratis/raa_maanedlig.csv", index_col=0, parse_dates=True)
for p in sorted((ROD / "data/manuelt").glob("yield10_*.csv")):
    s = hg.manuel(p.stem)
    if s is not None and len(s):
        raa[p.stem] = hg.ultimo(s).reindex(raa.index)
D = bt.byg_data(raa)


def f(x, d=2):
    """Dansk talformat med minus."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "--"
    s = f"{x:.{d}f}".replace(".", "{,}")
    return s.replace("-", "$-$")


def skriv(navn, tekst):
    (UD / navn).write_text(tekst, encoding="utf-8")
    print("skrev", navn)


# ---------------------------------------------------------------- 1. familien
rows = [("P: carry, samlet obligationsafkast", "P"), ("F2: valuta-carry", "F2"),
        ("F3: rentekurve-carry", "F3"), ("F4: komposit", "F4")]
t = ["\\begin{tabular}{lrrrrrrr}", "\\toprule",
     "Strategi & Afkast & Vol. & Sharpe & $t$ & Holm $p$ & R--W $p$ & Maks.\\ fald \\\\", "\\midrule"]
for navn, k in rows:
    a, b = R["familie"][k], R["test"][k]
    fed = b["p_holm"] < 0.05 and b["p_romano_wolf"] < 0.05
    nv = f"\\textbf{{{navn}}}" if fed else navn
    t.append(f"{nv} & {f(a['afkast_pa'])} & {f(a['vol_pa'])} & {f(a['sharpe'])} & {f(a['t_nw'])} & "
             f"{f(b['p_holm'], 3)} & {f(b['p_romano_wolf'], 3)} & {f(a['max_dd'], 1)} \\\\")
k = RB["basis"]["Kombi_50_50"]
t += ["\\midrule",
      f"50/50 F2 + F3 (produkt) & {f(k['afkast_pa'])} & {f(k['vol_pa'])} & {f(k['sharpe'])} & {f(k['t_nw'])} & -- & -- & {f(k['max_dd'], 1)} \\\\",
      "\\bottomrule", "\\end{tabular}"]
skriv("tab_v3_familie.tex", "\n".join(t))

# ---------------------------------------------------------------- 2. robusthed
v = RB["varianter"]
rob = [("Basis (omk.\\ 0,20\\,\\%)", RB["basis"]["Kombi_50_50"]),
       ("Omkostninger 0,10\\,\\%", v["omk_0.10"]["Kombi_50_50"]),
       ("Omkostninger 0,40\\,\\%", v["omk_0.40"]["Kombi_50_50"]),
       ("Uden dollarafdækning", v["uden_afdaekning"]["Kombi_50_50"]),
       ("AFE i stedet for EUR/USD som afdækning", v["afe_afdaekning"]["Kombi_50_50"]),
       ("Betavindue 24 måneder", v["betavindue_24"]["Kombi_50_50"]),
       ("Betavindue 60 måneder", v["betavindue_60"]["Kombi_50_50"]),
       ("Top 4 -- bund 4 i stedet for rangvægte", v["top4_bund4"]["Kombi_50_50"]),
       ("Uden Kina og Indien", v["uden_CNY_INR"]["Kombi_50_50"]),
       ("Kun lande i EMLC på tidspunktet", v["investerbart_univers"]["Kombi_50_50"])]
jk = {c: d["Kombi"] for c, d in RB["jackknife"].items()}
cmin, cmax = min(jk, key=jk.get), max(jk, key=jk.get)
t = ["\\begin{tabular}{lrrrr}", "\\toprule", "Variant af 50/50-produktet & Afkast & Vol. & Sharpe & $t$ \\\\", "\\midrule"]
for navn, d in rob:
    t.append(f"{navn} & {f(d['afkast_pa'])} & {f(d['vol_pa'])} & {f(d['sharpe'])} & {f(d['t_nw'])} \\\\")
t += ["\\midrule", f"Ét land udeladt ad gangen: laveste $t$ (uden {cmin}) & & & & {f(jk[cmin])} \\\\",
      f"Ét land udeladt ad gangen: højeste $t$ (uden {cmax}) & & & & {f(jk[cmax])} \\\\",
      "\\bottomrule", "\\end{tabular}"]
skriv("tab_v3_robusthed.tex", "\n".join(t))

# ---------------------------------------------------------------- 3. delperioder
per = [("2005--2009", "2005-01-01", "2009-12-31"), ("2010--2014", "2010-01-01", "2014-12-31"),
       ("2015--2019", "2015-01-01", "2019-12-31"), ("2020--2026", "2020-01-01", "2026-12-31")]
d = S[["F2", "F3", "Kombi"]].dropna()
t = ["\\begin{tabular}{lrrrrrrrr}", "\\toprule",
     "& \\multicolumn{2}{c}{F2: valuta} & \\multicolumn{2}{c}{F3: rentekurve} & \\multicolumn{4}{c}{50/50-produkt} \\\\",
     "\\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\\cmidrule(lr){6-9}",
     "Periode & Afkast & Sharpe & Afkast & Sharpe & Afkast & Vol. & Sharpe & $t$ \\\\", "\\midrule"]
anova = {}
for k in ["F2", "F3", "Kombi"]:
    anova[k] = stats.f_oneway(*[d[k].loc[a:b].values for _, a, b in per])[1]
per_stats = {}
for navn, a, b in per:
    x = d.loc[a:b]
    sr = {k: np.sqrt(12) * x[k].mean() / x[k].std() for k in x}
    mu = {k: 1200 * x[k].mean() for k in x}
    per_stats[navn] = sr
    t.append(f"{navn} & {f(mu['F2'])} & {f(sr['F2'])} & {f(mu['F3'])} & {f(sr['F3'])} & {f(mu['Kombi'])} & "
             f"{f(100*np.sqrt(12)*x['Kombi'].std())} & {f(sr['Kombi'])} & {f(bt.nw_t(x['Kombi'].values))} \\\\")
t += ["\\midrule", f"Ens gennemsnit, ANOVA $p$ & \\multicolumn{{2}}{{c}}{{{f(anova['F2'])}}} & "
      f"\\multicolumn{{2}}{{c}}{{{f(anova['F3'])}}} & \\multicolumn{{4}}{{c}}{{{f(anova['Kombi'])}}} \\\\",
      "\\bottomrule", "\\end{tabular}"]
skriv("tab_v3_perioder.tex", "\n".join(t))

# ---------------------------------------------------------------- 4. kan kursen forudsiges?
L = bt.LANDE
Sp = pd.DataFrame({c: raa[f"SPOT_{c}"] for c in L})
fx = 100 * np.log(Sp.shift(1) / Sp)
carry = pd.DataFrame({c: raa[f"POL_{c}"] for c in L}).shift(1).sub(raa["POL_US"].shift(1), axis=0)
mom = fx.rolling(12).sum().shift(1)
y = fx.shift(-1)
P = pd.concat([pd.DataFrame({"t": tt, "c": L, "y": y.loc[tt].values, "carry": carry.loc[tt].values,
                             "mom": mom.loc[tt].values}) for tt in fx.index]).dropna()
P["y_rel"] = P["y"] - P.groupby("t")["y"].transform("mean")
P["carry_rel"] = P["carry"] - P.groupby("t")["carry"].transform("mean")


def oos(target, X, start="2010-01-01"):
    ud = []
    for tt in sorted(P.t.unique()):
        if tt < pd.Timestamp(start):
            continue
        tr = P[P.t <= tt - pd.offsets.MonthEnd(1)]
        te = P[P.t == tt]
        A = np.column_stack([np.ones(len(tr))] + [tr[x] for x in X])
        b = np.linalg.lstsq(A, tr[target], rcond=None)[0]
        At = np.column_stack([np.ones(len(te))] + [te[x] for x in X])
        ud.append(pd.DataFrame({"y": te[target].values, "f": At @ b, "h": tr[target].mean()}))
    q = pd.concat(ud)
    r2h = 100 * (1 - ((q.y - q.f) ** 2).sum() / ((q.y - q.h) ** 2).sum())
    r2rw = 100 * (1 - ((q.y - q.f) ** 2).sum() / (q.y ** 2).sum())
    hit = (np.sign(q.f) == np.sign(q.y)).mean()
    n = len(q)
    p = 1 - stats.binom.cdf(int(round(hit * n)) - 1, n, 0.5)
    return n, r2h, r2rw, 100 * hit, p


kurs = [("Kurs mod USD: carry", "y", ["carry"]), ("Kurs mod USD: carry og momentum", "y", ["carry", "mom"]),
        ("Kurs mod de andre EM-valutaer: carry", "y_rel", ["carry_rel"])]
t = ["\\begin{tabular}{lrrrr}", "\\toprule",
     "Prognose for næste måneds kursændring & $R^2_{OOS}$, gns. & $R^2_{OOS}$, RW & Hitrate & $p$ \\\\", "\\midrule"]
kursres = {}
for navn, tg, X in kurs:
    n, r2h, r2rw, hit, p = oos(tg, X)
    kursres[navn] = (n, r2h, r2rw, hit, p)
    t.append(f"{navn} & {f(r2h)} & {f(r2rw)} & {f(hit, 1)} & {f(p)} \\\\")
Xf = np.column_stack([np.ones(len(P)), P.carry / 12])
bf = np.linalg.lstsq(Xf, P.y, rcond=None)[0]
e = P.y - Xf @ bf
# klyngerobust (måned) standardfejl for Fama-koefficienten
XtXi = np.linalg.inv(Xf.T @ Xf)
meat = sum(np.outer(Xf[(P.t == tt).values].T @ e[(P.t == tt).values], Xf[(P.t == tt).values].T @ e[(P.t == tt).values])
           for tt in P.t.unique())
se_b = np.sqrt((XtXi @ meat @ XtXi)[1, 1])
t += ["\\bottomrule", "\\end{tabular}"]
skriv("tab_v3_kurs.tex", "\n".join(t))
fama = dict(b=float(bf[1]), se=float(se_b), t_mod_minus1=float((bf[1] + 1) / se_b), n=int(len(P)),
            n_oos=int(kursres[kurs[0][0]][0]))
print("Fama:", fama)

# ---------------------------------------------------------------- 5. kriser
kriser = RB["kriser"]
t = ["\\begin{tabular}{lrrr}", "\\toprule", "Episode & F2 valuta & F3 rentekurve & 50/50 \\\\", "\\midrule"]
for navn in ["Lehman (sep-nov 2008)", "Covid (feb-mar 2020)", "Taper tantrum (maj-aug 2013)",
             "EM-uro (apr-sep 2018)", "Kina/råvarer (aug 2015-jan 2016)", "Fed-stramning (2022)"]:
    x = kriser[navn]
    pæn = navn.replace("-", "--").replace("sep--nov", "sep.--nov.").replace("feb--mar", "feb.--mar.")
    t.append(f"{pæn} & {f(x['F2'], 1)} & {f(x['F3'], 1)} & {f(x['Kombi'], 1)} \\\\")
t += ["\\bottomrule", "\\end{tabular}"]
skriv("tab_v3_kriser.tex", "\n".join(t))

# ---------------------------------------------------------------- 6. benchmark, strategi, overlay
A = np.exp(D["A"] / 100) - 1
W = D["W"]
bench = {}
for i in range(1, len(A.index)):
    t0, t1 = A.index[i - 1], A.index[i]
    w = W.loc[t0]
    ok = (w > 0) & A.loc[t1].notna()
    if ok.sum() < 6:
        continue
    b = w[ok] / w[ok].sum()
    bench[t1] = float((b * A.loc[t1][ok]).sum())
bench = pd.Series(bench)
K = S["Kombi"].dropna()
kont = (raa["POL_US"].shift(1) / 1200).reindex(K.index)
LAMBDA = 0.03 / (np.sqrt(12) * K.std())          # skalering til 3 % tracking error
dd = pd.concat({"bench": bench.reindex(K.index), "strat": kont + K, "overlay": bench.reindex(K.index) + LAMBDA * K,
                "kont": kont}, axis=1).dropna()


def nt(r, rf):
    yrs = len(r) / 12
    cagr = (1 + r).prod() ** (1 / yrs) - 1
    ex = r - rf
    fo = (1 + r).cumprod()
    return dict(cagr=100 * cagr, vol=100 * np.sqrt(12) * r.std(), sharpe=np.sqrt(12) * ex.mean() / ex.std(),
                maxdd=100 * (fo / fo.cummax() - 1).min(), slut=100 * fo.iloc[-1],
                beta=float(np.polyfit(dd["bench"], r, 1)[0]), korr=float(np.corrcoef(dd["bench"], r)[0, 1]))


bm = {k: nt(dd[k], dd["kont"]) for k in ["bench", "strat", "overlay"]}
akt = dd["overlay"] - dd["bench"]
bm["overlay"]["merafkast_t"] = float(bt.nw_t(akt.values))
bm["overlay"]["te"] = float(100 * np.sqrt(12) * akt.std())
bm["lambda"] = float(LAMBDA)
t = ["\\begin{tabular}{lrrrrrr}", "\\toprule",
     "& Afkast p.a. & Vol. & Sharpe & Maks.\\ fald & Beta til bench. & 100 blev til \\\\", "\\midrule"]
for navn, k in [("Benchmark: EMLC-vægtet aggregat", "bench"), ("Strategi alene (inkl.\\ kontantrente)", "strat"),
                ("Benchmark + overlay (3\\,\\% TE)", "overlay")]:
    x = bm[k]
    t.append(f"{navn} & {f(x['cagr'])} & {f(x['vol'])} & {f(x['sharpe'])} & {f(x['maxdd'], 1)} & {f(x['beta'])} & {x['slut']:.0f} \\\\")
t += ["\\bottomrule", "\\end{tabular}"]
skriv("tab_v3_benchmark.tex", "\n".join(t))

# ---------------------------------------------------------------- figurer
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.dates as mdates  # noqa: E402

plt.rcParams.update({"font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titlesize": 9, "axes.titleweight": "bold", "legend.frameon": False,
                     "font.family": "DejaVu Sans"})
BL, RD, GR, GY, OR = "#1f4e9c", "#b23a3a", "#3f8f5f", "#7f7f7f", "#d08a1f"

# Figur A: kumuleret mod benchmark + drawdown
lvl = 100 * (1 + dd[["bench", "strat", "overlay"]]).cumprod()
start = dd.index[0] - pd.offsets.MonthEnd(1)
lvl = pd.concat([pd.DataFrame(100.0, index=[start], columns=lvl.columns), lvl])
fig, axs = plt.subplots(2, 1, figsize=(7.2, 5.6), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
ax = axs[0]
ax.plot(lvl.index, lvl["bench"], color=GY, lw=1.3, label="Benchmark: EMLC-vægtet aggregat")
ax.plot(lvl.index, lvl["overlay"], color=BL, lw=1.3, label="Benchmark + overlay (3 % tracking error)")
ax.plot(lvl.index, lvl["strat"], color=RD, lw=1.5, label="Strategi alene (long–short + kontantrente)")
ax.set_yscale("log")
ax.set_yticks([100, 150, 200, 300, 400])
ax.get_yaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}"))
ax.set_ylabel("Indeks, log-skala (jan. 2005 = 100)")
ax.set_title("A. Kumuleret afkast i USD efter omkostninger")
ax.legend(loc="upper left", fontsize=7.5)
for navn, a, b in [("Lehman", "2008-09-01", "2008-11-30"), ("Covid", "2020-02-01", "2020-03-31")]:
    for a_ in axs:
        a_.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#eeeeee", zorder=0)
ax = axs[1]
for k, c in [("bench", GY), ("strat", RD)]:
    fo = (1 + dd[k]).cumprod()
    ax.plot(fo.index, 100 * (fo / fo.cummax() - 1), color=c, lw=1.1)
ax.set_ylabel("Fald fra top, %")
ax.set_title("B. Drawdown: strategi alene (rød) og benchmark (grå)")
ax.xaxis.set_major_locator(mdates.YearLocator(3))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
fig.tight_layout()
fig.savefig(UD / "fig_v3_benchmark.pdf")
fig.savefig(UD / "fig_v3_benchmark.png", dpi=170)
plt.close(fig)

# Figur B: de to ben, delperioder og rullende Sharpe
fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.1))
ax = axs[0]
for k, c, navn in [("F2", OR, "F2: valuta-carry"), ("F3", GR, "F3: rentekurve-carry"), ("Kombi", RD, "50/50-produkt")]:
    s = d[k]
    ax.plot(s.index, 100 * ((1 + s).cumprod() - 1), color=c, lw=1.5 if k == "Kombi" else 1.1, label=navn)
ax.axhline(0, color=GY, lw=0.6)
ax.set_title("A. Kumuleret long–short-afkast, %")
ax.legend(fontsize=7, loc="upper left")
ax.xaxis.set_major_locator(mdates.YearLocator(5))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax = axs[1]
x = np.arange(len(per))
w = 0.26
for j, (k, c, navn) in enumerate([("F2", OR, "F2"), ("F3", GR, "F3"), ("Kombi", RD, "50/50")]):
    ax.bar(x + (j - 1) * w, [per_stats[p[0]][k] for p in per], width=w, color=c, label=navn)
ax.axhline(0, color=GY, lw=0.6)
ax.axhline(RB["basis"]["Kombi_50_50"]["sharpe"], color=RD, lw=0.8, ls="--")
ax.set_xticks(x)
ax.set_xticklabels([p[0].replace("--", "–") for p in per])
ax.set_title("B. Sharpe-ratio pr. delperiode")
ax.legend(fontsize=7, ncol=3, loc="upper left")
ax.set_ylim(-0.2, 1.6)
fig.tight_layout()
fig.savefig(UD / "fig_v3_ben.pdf")
fig.savefig(UD / "fig_v3_ben.png", dpi=170)
plt.close(fig)

# Figur C: gennemsnitlige positioner pr. land
def vaegte(aktiv, signal):
    xx = D["x"][aktiv]
    sa = D["sig"][signal]
    be = bt.rullende_beta(xx, D["h"])
    out = {}
    for i in range(len(D["idx"]) - 1):
        t0, t1 = D["idx"][i], D["idx"][i + 1]
        s = sa.loc[t0]
        ok = s.notna() & be.loc[t0].notna() & xx.loc[t1].notna()
        if ok.sum() < 8 or t1 < pd.Timestamp("2005-02-28"):
            continue
        out[t1] = bt.rangvaegte(s[ok]).reindex(L).fillna(0.0)
    return 100 * pd.DataFrame(out).T.mean()


wv = pd.DataFrame({"F2": vaegte("FX", "carry"), "F3": vaegte("D", "spaend")})
wv = wv.loc[wv["F2"].sort_values().index]
fig, ax = plt.subplots(figsize=(7.0, 3.2))
yy = np.arange(len(wv))
ax.barh(yy + 0.2, wv["F2"], height=0.38, color=OR, label="F2: valuta (lang = køb valutaen på termin)")
ax.barh(yy - 0.2, wv["F3"], height=0.38, color=GR, label="F3: rentekurve (lang = modtag fast rente)")
ax.set_yticks(yy)
ax.set_yticklabels(wv.index)
ax.axvline(0, color=GY, lw=0.6)
ax.set_xlabel("Gennemsnitlig vægt 2005–2026, % (summen af |vægte| = 200 %)")
ax.legend(fontsize=7, loc="lower right")
fig.tight_layout()
fig.savefig(UD / "fig_v3_vaegte.pdf")
fig.savefig(UD / "fig_v3_vaegte.png", dpi=170)
plt.close(fig)

json.dump(dict(fama=fama, kurs={k: v for k, v in kursres.items()}, benchmark=bm, anova=anova,
               perioder_sharpe=per_stats, vaegte=wv.round(2).to_dict()),
          open(V3 / "paper_tal_v3.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(dict(fama=fama, benchmark=bm, anova=anova), indent=1, default=float))
print(wv.round(1).to_string())
