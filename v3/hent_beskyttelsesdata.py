"""
hent_beskyttelsesdata.py  -  henter de ekstra data til beskyttelsestesten (v3), uden at hente alt igen.

    python3 v3/hent_beskyttelsesdata.py

1. VXEEM og EVZ fra FRED (bruger din fred_key.txt).
2. VIX-futures pr. kontrakt fra CBOE (gratis fra 2013). Scriptet prøver at hente filerne automatisk.
   Lykkes det ikke, så hent dem manuelt fra
   https://www.cboe.com/us/futures/market_statistics/historical_data/  (VX, én CSV pr. kontrakt)
   og læg dem i data/manuelt/vix_futures/ med navne som VX_2020-03-18.csv.

Output: data/gratis/beskyttelse_maanedlig.csv (VXEEM, EVZ og månedligt afkast på en rullende
VIX-futures-position i andenmånedskontrakten).
"""
import io
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROD))
import hent_gratis_data as hg  # noqa: E402

VXDIR = ROD / "data/manuelt/vix_futures"
URL = "https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_{d}.csv"


def vix_udloeb(aar, md):
    """VIX-futures udløber onsdagen 30 dage før tredje fredag i den følgende måned."""
    ny_md, ny_aar = (md % 12) + 1, aar + (md // 12)
    d = date(ny_aar, ny_md, 1)
    fredage = [d + timedelta(days=i) for i in range(31) if (d + timedelta(days=i)).weekday() == 4
               and (d + timedelta(days=i)).month == ny_md]
    return fredage[2] - timedelta(days=30)


def hent_vix_futures(fra=2013):
    import requests
    VXDIR.mkdir(parents=True, exist_ok=True)
    i_dag = date.today()
    hentet, fejl = 0, 0
    for aar in range(fra, i_dag.year + 1):
        for md in range(1, 13):
            u = vix_udloeb(aar, md)
            if u > i_dag + timedelta(days=270):
                continue
            fil = VXDIR / f"VX_{u.isoformat()}.csv"
            if fil.exists():
                continue
            for dd in (u, u - timedelta(days=1)):          # helligdage flytter enkelte udløb
                try:
                    r = requests.get(URL.format(d=dd.isoformat()), timeout=30)
                    if r.ok and "Settle" in r.text[:500]:
                        fil.write_text(r.text, encoding="utf-8")
                        hentet += 1
                        break
                except Exception:
                    pass
            else:
                fejl += 1
    print(f"  VIX-futures: {hentet} nye kontraktfiler, {fejl} kunne ikke hentes")


def vix_rulleafkast():
    """Månedligt afkast på en lang position i andenmånedskontrakten, rullet ved månedsskifte.
    Afkastet er ændringen i futureprisen divideret med prisen ved månedens start (overskudsafkast,
    da en future ikke kræver kapital ud over margin)."""
    filer = sorted(VXDIR.glob("VX_*.csv"))
    if not filer:
        return None
    kontrakter = {}
    for f in filer:
        df = pd.read_csv(f)
        dcol = [c for c in df.columns if "date" in c.lower()][0]
        scol = [c for c in df.columns if "settle" in c.lower()][0]
        s = pd.Series(pd.to_numeric(df[scol], errors="coerce").values, index=pd.to_datetime(df[dcol])).dropna()
        s = s[s > 0]
        kontrakter[pd.Timestamp(f.stem.split("_")[1])] = s
    udloeb = sorted(kontrakter)
    maaneder = pd.date_range(min(udloeb) - pd.offsets.MonthEnd(3), max(udloeb), freq="ME")
    ud = {}
    for t0, t1 in zip(maaneder[:-1], maaneder[1:]):
        efter = [u for u in udloeb if u > t1]                 # kontrakter, der lever hele måneden
        if len(efter) < 2:
            continue
        k = kontrakter[efter[1]]                               # andenmåned set fra månedens slutning
        p0, p1 = k.loc[:t0], k.loc[:t1]
        if len(p0) == 0 or len(p1) == 0 or p0.index[-1] < t0 - pd.Timedelta(days=7):
            continue
        ud[t1] = p1.iloc[-1] / p0.iloc[-1] - 1
    return pd.Series(ud, name="VIXFUT_2M")


def main():
    print("Henter beskyttelsesdata ...")
    serier = {}
    for navn, sid in [("VXEEM", "VXEEMCLS"), ("EVZ", "EVZCLS"), ("VIX", "VIXCLS")]:
        s = hg.fred(sid)
        if s is not None and len(s):
            serier[navn] = hg.ultimo(s)
            print(f"  {navn}: {s.index.min().date()} - {s.index.max().date()}")
        else:
            print(f"  {navn}: kunne ikke hentes fra FRED")
    try:
        hent_vix_futures()
    except Exception as e:
        print("  VIX-futures: automatisk hentning fejlede:", e)
    vf = vix_rulleafkast()
    if vf is not None and len(vf):
        serier["VIXFUT_2M"] = vf
        print(f"  VIX-futures (andenmåned): {vf.index.min().date()} - {vf.index.max().date()}, {len(vf)} måneder")
    else:
        print(f"  VIX-futures: ingen kontraktfiler i {VXDIR}. Se vejledningen øverst i scriptet.")
    if serier:
        df = pd.concat(serier, axis=1)
        (ROD / "data/gratis").mkdir(parents=True, exist_ok=True)
        df.to_csv(ROD / "data/gratis/beskyttelse_maanedlig.csv")
        print("Skrev data/gratis/beskyttelse_maanedlig.csv")


if __name__ == "__main__":
    main()
