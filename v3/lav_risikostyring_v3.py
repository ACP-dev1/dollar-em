"""
lav_risikostyring_v3.py  -  figur og tabel til afsnit 4.5: den rene carry-præmie (50/50-produktet)
mod den risikostyrede version (carry-til-risiko + VIX-regime).

Forudsætter, at optimering_v3.py er kørt (v3/resultater/serier_optimering_v3.csv).
"""
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROD = Path(__file__).resolve().parents[1]
UD = ROD / "resultater"
S = pd.read_csv(ROD / "v3/resultater/serier_optimering_v3.csv", index_col=0, parse_dates=True)
ren = S["V0 Basis"].dropna()
styret = S["O6 Carry-til-risiko + VIX"].dropna()
ren = ren.loc[styret.index]
styret_sv = styret * ren.std() / styret.std()          # skaleret til samme volatilitet som den rene præmie


def f(x, d=1):
    return f"{x:.{d}f}".replace(".", "{,}").replace("-", "$-$")


def nt(r):
    fo = (1 + r).cumprod()
    kum = lambda a, b: 100 * ((1 + r.loc[a:b]).prod() - 1)  # noqa: E731
    return dict(afk=1200 * r.mean(), vol=100 * np.sqrt(12) * r.std(), sr=np.sqrt(12) * r.mean() / r.std(),
                dd=100 * (fo / fo.cummax() - 1).min(), l08=kum("2008-09", "2008-11"), cov=kum("2020-02", "2020-03"))


rk = [("Ren carry-præmie", nt(ren)), ("Risikostyret", nt(styret)), ("Risikostyret, samme vol.", nt(styret_sv))]
t = ["\\begin{tabular}{lrrrrrr}", "\\toprule",
     "& Afkast & Vol. & Sharpe & Største fald & Efterår 2008 & Covid \\\\", "\\midrule"]
for navn, d in rk:
    t.append(f"{navn} & {f(d['afk'])} & {f(d['vol'])} & {f(d['sr'], 2)} & {f(d['dd'])} & {f(d['l08'])} & {f(d['cov'])} \\\\")
t += ["\\bottomrule", "\\end{tabular}"]
(UD / "tab_v3_risikostyring.tex").write_text("\n".join(t), encoding="utf-8")

# ---- figur ----
plt.rcParams.update({"font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titlesize": 9, "axes.titleweight": "bold", "legend.frameon": False})
GY, RD = "#8c8c8c", "#b23a3a"
fig = plt.figure(figsize=(7.4, 5.6))
gs = fig.add_gridspec(2, 2, height_ratios=[1.35, 1], hspace=0.45, wspace=0.28)
ax = fig.add_subplot(gs[0, :])
for r, c, navn, lw in [(ren, GY, "Ren carry-præmie", 1.3), (styret_sv, RD, "Risikostyret (samme volatilitet)", 1.6)]:
    lvl = 100 * (1 + r).cumprod()
    lvl = pd.concat([pd.Series(100.0, index=[r.index[0] - pd.offsets.MonthEnd(1)]), lvl])
    ax.plot(lvl.index, lvl, color=c, lw=lw, label=navn)
ax.set_yscale("log")
ax.set_yticks([100, 150, 200, 250, 300])
ax.get_yaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}"))
ax.set_title("A. Kumuleret afkast ved samme risiko (indeks, log-skala)")
ax.legend(loc="upper left")
ax.xaxis.set_major_locator(mdates.YearLocator(3))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for a, b in [("2008-09-01", "2008-11-30"), ("2020-02-01", "2020-03-31")]:
    ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#eeeeee", zorder=0)

ax = fig.add_subplot(gs[1, 0])
for r, c in [(ren, GY), (styret_sv, RD)]:
    fo = (1 + r).cumprod()
    ax.fill_between(fo.index, 100 * (fo / fo.cummax() - 1), 0, color=c, alpha=0.35 if c == GY else 0.6, lw=0)
ax.set_title("B. Fald fra top, %")
ax.xaxis.set_major_locator(mdates.YearLocator(6))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

ax = fig.add_subplot(gs[1, 1])
ep = [("Lehman\n2008", "2008-09", "2008-11"), ("Taper\n2013", "2013-05", "2013-08"),
      ("Kina\n2015", "2015-08", "2016-01"), ("EM-uro\n2018", "2018-04", "2018-09"), ("Covid\n2020", "2020-02", "2020-03")]
x = np.arange(len(ep))
for j, (r, c, navn) in enumerate([(ren, GY, "Ren"), (styret_sv, RD, "Risikostyret")]):
    v = [100 * ((1 + r.loc[a:b]).prod() - 1) for _, a, b in ep]
    ax.bar(x + (j - 0.5) * 0.38, v, width=0.38, color=c, label=navn)
ax.axhline(0, color="black", lw=0.6)
ax.set_xticks(x)
ax.set_xticklabels([e[0] for e in ep], fontsize=7.5)
ax.set_title("C. Tab i kriser, %")
ax.legend(fontsize=7, loc="lower right")
fig.savefig(UD / "fig_v3_risikostyring.pdf", bbox_inches="tight")
fig.savefig(UD / "fig_v3_risikostyring.png", dpi=170, bbox_inches="tight")
for navn, d in rk:
    print(navn, {k: round(v, 2) for k, v in d.items()})
