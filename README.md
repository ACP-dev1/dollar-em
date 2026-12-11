# Dollaren og EM-obligationer i lokalvaluta, version 3

📄 **Paper:** [`paper/EM_Paper_v3.pdf`](paper/EM_Paper_v3.pdf) · LaTeX-kilde: [`paper/EM_Paper_v3.tex`](paper/EM_Paper_v3.tex) · Version 1: tag [`v1.0`](https://github.com/ACP-dev1/dollar-em/tree/v1.0)

Albert Claes Poulsen, Økonomisk Institut, Københavns Universitet. Selvstændigt analyseprojekt, december 2026.

**Spørgsmål:** Hvor dollarfølsomme er emerging markets-obligationer i lokalvaluta i de enkelte lande, hvordan afhænger det af, om investoren måler sit afkast i dollar eller euro og afdækker valutaen, og kan afkastet forudsiges eller udnyttes?

**Nyt i forhold til version 1:** Version 1 så på EMLC-fonden som helhed for en dollarinvestor og kunne kun opdele dollarfølsomheden i valuta og rente med en valutaproxy (CEW), der ikke matchede fondens lande. Version 2 konstruerer afkastet fra bunden for 12 lande, vægter dem med EMLC's faktiske historiske vægte og ser på fire investortyper.

**Nyt i version 3:** Prognose- og tværsnitsafsnittet (afsnit 4.1–4.2) er erstattet af en forhåndsregistreret, markedsneutral carry-strategi, der høster carry separat i valutaen og i rentekurven. Se [`v3/`](v3/).

## Hovedresultater

Vægtet aggregat, februar 2006 – november 2026 ($N = 250$). Dollarbeta = procentvis ændring i afkastet, når Feds dollarindeks (AFE) stiger 1 %.

| Investor | Dollarbeta | $t$ |
|---|---|---|
| A: USD-investor, uafdækket | −1,33 | −12,3 |
| B: EUR-investor, uafdækket | **−0,19** | −1,9 |
| C: EUR-investor i USD-hedged andelsklasse | **−1,33** | −12,4 |
| D: EUR-investor, fuldt afdækket | −0,32 | −4,8 |

- **Landene er meget forskellige:** dollarbetaen går fra −2,0 (Ungarn) og −1,9 (Brasilien) til −0,1 (Kina). Valutaen står for 76 % af følsomheden.
- **En uafdækket euroinvestor har næsten ingen dollarrisiko**, fordi euroen selv svækkes, når dollaren styrkes. En euroinvestor i en "EUR-hedged" andelsklasse har derimod den fulde dollarrisiko.
- **For euroinvestoren kommer dollarrisikoen fra Centraleuropa og Brasilien.** De asiatiske lande med styrede valutaer (Kina, Indien, Thailand, Malaysia) har positiv beta.
- **Hverken markedet eller den enkelte valutakurs kan forudsiges:** ingen model slår det historiske gennemsnit eller en random walk uden for stikprøven (hitrate for kursens retning 50–51 %). Terminskursen er derimod skæv: en højrentevaluta har i gennemsnit kun mistet en femtedel af renteforskellen (Fama-koefficient −0,22).

## Version 3: forhåndsregistreret carry-strategi

Fire strategier blev fastlagt i [`v3/FORHAANDSREGISTRERING.md`](v3/FORHAANDSREGISTRERING.md), før dataene blev læst (SHA-256 `568cd939…`, 10.12.2026 22:35 UTC). Februar 2005 – november 2026, efter 0,20 % handelsomkostninger, ensidede $p$-værdier korrigeret for fire test:

| Strategi | Afkast p.a. | Vol. | Sharpe | $t$ | Holm $p$ | Romano-Wolf $p$ |
|---|---|---|---|---|---|---|
| P: carry på hele obligationsafkastet (primær) | 4,28 % | 10,97 % | 0,39 | 1,67 | 0,095 | 0,077 |
| **F2: valuta-carry (termin/NDF)** | 3,73 % | 7,33 % | 0,51 | 2,16 | **0,046** | **0,037** |
| **F3: rentekurve-carry (afdækkede obligationer/swaps)** | 3,41 % | 5,94 % | 0,57 | 2,73 | **0,013** | **0,025** |
| F4: kompositsignal | 3,75 % | 9,80 % | 0,38 | 1,56 | 0,095 | 0,077 |
| 50/50 F2 + F3 (valgt efter resultaterne) | 3,57 % | 5,35 % | 0,67 | 3,10 | – | – |

- Den primære hypotese holdt ikke, men begge rene ben er signifikante efter korrektion. Produktets $t$-værdi er beskrivende.
- Produktet har tjent penge i alle fire delperioder (ANOVA $p$ = 0,93 for ens gennemsnit). Som overlay på det EMLC-vægtede benchmark med 3 % tracking error har det givet 1,9 procentpoint mere om året.
- **Forbehold:** universet mangler Tyrkiet og Rusland (store carry-crash), renterne er styringsrenter og ikke terminskurser/swaprenter (Kinas styringsrente er særligt misvisende), strategien taber i kriser (−12 % i efteråret 2008) og har en beta på 0,21 til benchmark. Den bør bekræftes med Bloomberg-data, før den bruges.

**Risikostyring (afsnit 4.5, eksplorativt):** Ranger landene efter carry i forhold til risiko, og skalér positionen ned, når VIX ligger over sit 12-måneders gennemsnit. Sharpe stiger fra 0,67 til 0,95, og det største fald halveres (−8,1 % mod −15,9 %). Parameterplateau 0,83–0,96, placebo $p<0{,}001$, men PBO 0,53 for finjusteringer; realistisk Sharpe omkring 0,85.

![Ren præmie mod risikostyret](resultater/fig_v3_risikostyring.png)

![Strategien mod benchmark](resultater/fig_v3_benchmark.png)

![De to ben og delperioder](resultater/fig_v3_ben.png)

![Dollarbeta pr. land](resultater/fig_lande.png)

![Rullende dollarbeta](resultater/fig_rullende.png)

## Hurtig start

Du kan læse paperet og alle tabeller uden at køre noget: [`paper/EM_Paper_v3.pdf`](paper/EM_Paper_v3.pdf) og [`resultater/`](resultater/).

For at genskabe resultaterne (Python 3.10+):

```bash
git clone https://github.com/ACP-dev1/dollar-em && cd dollar-em
python3 -m pip install -r requirements.txt

# 1. Gratis FRED-nøgle: fred.stlouisfed.org -> My Account -> API Keys
echo "DIN_FRED_NØGLE" > fred_key.txt

# 2. Renter fra investing.com (se "Data" nedenfor) i data/manuelt/

# 3. Hent data og byg afkast (ca. 2-5 minutter)
python3 hent_gratis_data.py

# 4. Kør analysen: tabeller, figurer og noegletal.json i resultater/
python3 analyse_v2.py

# 5. Version 3: strategi, robusthed, uafhængig kontrol og tabeller/figurer til afsnit 4
python3 v3/replikation_v2.py      # kontrol: genskaber v2's carry-tal præcist
python3 v3/backtest_v3.py         # den forhåndsregistrerede test
python3 v3/robusthed_F2_F3.py
python3 v3/uafhaengig_kontrol.py  # genberegning skrevet fra bunden
python3 v3/lav_paper_v3.py

# 6. Kompilér paperet (valgfrit, kræver LaTeX)
cd paper && pdflatex EM_Paper_v3.tex && pdflatex EM_Paper_v3.tex
```

Ved senere kørsler genbruges de hentede rådata, så du ikke skal hente alt igen:

```bash
python3 hent_gratis_data.py --genbrug && python3 analyse_v2.py
```

**Test uden internet:** `python3 hent_gratis_data.py --demo` kører hele beregningen på syntetiske data med kendte betaer. `python3 v3/backtest_v3.py --syntetisk null` og `--syntetisk carry` tester strategimotoren på data uden og med en indplantet carry-præmie.

## Data

| Data | Kilde | Hentes |
|---|---|---|
| Spotkurser (11 valutaer + EUR/USD) | ECB's referencekurser | Automatisk |
| Spotkurs COP | Yahoo Finance | Automatisk |
| Dollarindeks (AFE og bredt), VIX, Brent, US-renter, tysk 10-årig | FRED (`DTWEXAFEGS`, `DTWEXBGS`, `VIXCLS`, ...) | Automatisk (kræver FRED-nøgle) |
| 10-årige renter: PLN, CZK, HUF, ZAR | OECD via FRED (`IRLTLT01..M156N`) | Automatisk |
| Styringsrenter (12 lande, USA, euroområdet) og reale effektive valutakurser | BIS | Automatisk |
| Råvarebytteforhold | IMF via DBnomics | Automatisk |
| EMLC og EMB (til validering) | Yahoo Finance, justeret for udlodninger | Automatisk |
| **10-årige renter: BRL, CNY, COP, IDR, INR, MXN, MYR, THB** | investing.com | **Manuelt**, se nedenfor |
| **EMLC's historiske valutavægte** | SEC: N-PORT (2019–2026), N-Q/N-CSR (2010–2019) | Ligger i repoet: [`data/manuelt/vaegte_historisk.csv`](data/manuelt/vaegte_historisk.csv) |

Alle serier måles ved månedens udgang.

### Renter fra investing.com

FRED har ikke de 10-årige renter for otte af landene. Data fra investing.com må ikke videredistribueres, så de ligger ikke i repoet. Sådan henter du dem (kræver gratis login):

1. Åbn fx [Brazil 10-Year Bond Yield Historical Data](https://www.investing.com/rates-bonds/brazil-10-year-bond-yield-historical-data).
2. Vælg **Time Frame: Monthly** og perioden 01/01/2003 – i dag, og klik **Download**.
3. Gem filen som `data/manuelt/yield10_BRL.csv`.

Gentag for `CNY` (China), `COP` (Colombia), `IDR` (Indonesia), `INR` (India), `MXN` (Mexico), `MYR` (Malaysia) og `THB` (Thailand). Scriptet læser investing.com's format direkte (første kolonne er dato, anden er renten).

Mangler en rentefil, springes landet over, og resultaterne afviger fra paperet. `data/gratis/log.csv` viser, hvilke serier der mangler.

### Valutavægte

`vaegte_historisk.csv` indeholder EMLC's valutafordeling på 51 tidspunkter (juli 2010 – juni 2026), opgjort ved at summere fondens beholdninger efter valuta i SEC-indberetningerne. Vægtene er normaliseret blandt de 12 lande. Hver måned bruges de senest kendte vægte, så der ikke er look-ahead. Uden filen bruges lige vægte.

## Metode

- **Afkast pr. land:** obligationsdel fra en 10-årig par-obligation + valutadel fra spotkursen. Opdelingen i valuta og rente er eksakt.
- **Fire investortyper:** USD uafdækket, EUR uafdækket, EUR i USD-hedged andelsklasse og EUR fuldt afdækket. Afdækning via styringsrenteforskellen.
- **Regressioner:** OLS med Newey-West-standardfejl (3 lags), AFE-dollarindeks som hovedspecifikation og det brede indeks som robusthed.
- **Robusthed:** delperioder, asymmetri (stigende/faldende dollar), kontrol for VIX, US-renter og olie.
- **Prognoser:** udvidende vindue (mindst 60 måneder), fortegnsbegrænsede koefficienter, Clark-West-test og økonomisk værdi (ΔCER). Holdout: 2022–2026.
- **Strategi (v3):** rangvægtede long–short-porteføljer over 12 lande, valuta-carry og rentekurve-carry, dollarbeta afdækket med EUR/USD, 0,20 % omkostninger, Holm- og Romano-Wolf-korrektion (stationær bootstrap).

Prædiktorer, fortegn, estimationsvindue og holdout står øverst i `analyse_v2.py`. De blev fastlagt, før prognoserne blev kørt, men det er ikke dokumenteret med et tidsstempel. Strategierne i version 3 er forhåndsregistreret med tidsstempel.

## Struktur

```
hent_gratis_data.py             datahentning, afkastkonstruktion, vægtning
analyse_v2.py                   regressioner, robusthed, prognoser, afdækning
v3/FORHAANDSREGISTRERING.md     forhåndsregistrering af strategierne (før data blev læst)
v3/backtest_v3.py               den forhåndsregistrerede backtest
v3/robusthed_F2_F3.py           robusthed, delperioder, kriser, jackknife
v3/uafhaengig_kontrol.py        uafhængig genberegning
v3/replikation_v2.py            kontrol af, at data er identiske med v2
v3/lav_paper_v3.py              tabeller og figurer til afsnit 4
v3/lav_risikostyring_v3.py      figur og tabel til afsnit 4.5 (ren præmie mod risikostyret)
v3/drawdown_v3.py               eksplorativ: beta-neutral, regionsneutral, risikobalanceret, VIX-regime
v3/optimering_v3.py             eksplorativ: carry-til-risiko, udglatning, walk-forward, deflated Sharpe
v3/overfitting_v3.py            overfitting-tests: parametergitter, halvdele, PBO, placebo
v3/hent_beskyttelsesdata.py     henter VXEEM, EVZ (FRED) og VIX-futures (CBOE, fra 2013)
v3/beskyttelse_v3.py            eksplorativ: gearing + crashbeskyttelse (puts og VIX-futures)
v3/resultater/                  resultater og afkastserier for strategierne
requirements.txt                Python-pakker
data/manuelt/                   manuelle data (kun vaegte_historisk.csv ligger i repoet)
data/gratis/                    hentede rådata og afkast (genereres, ikke i repoet)
resultater/                     tabeller (.tex), figurer (.pdf/.png), noegletal.json
paper/EM_Paper_v3.tex           paperet; indlæser tabeller og figurer fra ../resultater/
paper/EM_Paper_v3.pdf           færdigt paper
```

## Fejlfinding

| Problem | Løsning |
|---|---|
| FRED-serier fejler med timeout | Læg din FRED-nøgle i `fred_key.txt`. Uden nøgle bruges FRED's CSV-download, som ofte blokerer automatiske kald |
| `SSL: CERTIFICATE_VERIFY_FAILED` på Mac | Kør `"/Applications/Python 3.13/Install Certificates.command"` én gang |
| Lande springes over | Mangler rentefil i `data/manuelt/`. Se `data/gratis/log.csv` |

## Begrænsninger

- Obligationsdelen bygger på én generisk 10-årig obligation pr. land, ikke en indekskurv. Valideret mod EMLC: korrelation 0,96, tracking error 3,3 procentpoint om året.
- Afdækning og carry er beregnet med styringsrenter, ikke terminskurser og swaprenter, så afvigelser fra dækket renteparitet er ikke med. Kinas styringsrente ligger langt over den reelle finansieringsrente.
- Strategiens univers er de 12 nuværende EMLC-lande; Tyrkiet og Rusland mangler.
- De 12 lande dækker 68–83 % af EMLC.
- Implicit valutavolatilitet og cross-currency basis kræver Bloomberg og er ikke med.
- Samtidige regressioner viser eksponering, ikke kausalitet.
