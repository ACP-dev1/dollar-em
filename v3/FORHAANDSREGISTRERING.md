# Forhåndsregistrering: dollar-neutral EM-carry (dollar-em v3)

Skrevet 2026-12-10 kl. 22:35 UTC (23:35 dansk tid), **før** v2's rådata (`data/gratis/raa_maanedlig.csv`) er indlæst eller set.
Filens SHA-256 sendes til Albert i chatten, når den er skrevet, så det kan efterprøves, at specifikationen ikke er ændret bagefter.

**Hvad der allerede er set:** v2's offentliggjorte resultater (`resultater/noegletal.json`, paperet). Herunder carry long–short top 4 – bund 4 for alle 12 lande: 5,3 % p.a. ($t = 2{,}35$), og i det investerbare univers mod EMLC: 2,4 pp ($t = 1{,}67$). Desuden v1's rådata i repoet (spotkurser, ETF'er, ingen renter). Valgene nedenfor bygger på v2's hovedfund og litteraturen. De er ikke valgt ud fra v2's rådata.

## 1. Idé

v2 viser, at:

1. EM-afkast i lokalvaluta domineres af en dollarfaktor ($R^2 = 0{,}53$ for en dollarinvestor).
2. Dollarfaktoren kan ikke forudsiges, og valutarisikoen er ikke blevet betalt for en dollarinvestor (afdækket Sharpe 0,50 mod uafdækket 0,18 i 2012–2026).
3. Forskellene *mellem* lande kan delvist forudsiges, især med carry.

En carry-strategi på tværs af lande er lang i højrentelande med høj dollarbeta (BRL, ZAR, IDR, MXN) og kort i lavrentelande med lav dollarbeta (CNY, THB, MYR, CZK). Den bærer derfor en netto-short-dollarposition, som tilfører volatilitet og crashrisiko uden et forudsigeligt afkast. **Hypotesen er, at det at fjerne dollarbetaen med landebetaerne fra v2 hæver strategiens risikojusterede afkast og dermed dens statistiske styrke.**

## 2. Data og afkast

- Data: v2's `raa_maanedlig.csv` uændret. Afkast bygges med `hent_gratis_data.byg_afkast(raa, "afe")` uændret. Alle tilgængelige måneder til og med sidste måned i filen.
- v2's log-afkast (%) omregnes til simple afkast før porteføljesummering: $R = e^{r/100}-1$.
- Afkast pr. land $c$ i måned $t+1$ (overskudsafkast for en dollarinvestor; i long–short-porteføljer går de amerikanske renter ud):
  - Total (uafdækket obligation): $x^{A}_{c} = A_c - i^{US}_{t}/12$
  - Kun valuta (termin/NDF): $x^{FX}_{c} = A_c - H_c$, dvs. valutaafkast plus renteforskel
  - Kun varighed (afdækket obligation): $x^{D}_{c} = H_c - i^{US}_{t}/12$
- Afdækningsinstrument: lang USD/kort EUR via 1-måneds termin. $h_{t+1} = -\Delta\ln \text{EURUSD}_{t+1} + (i^{US}_t - i^{EA}_t)/12$ (styringsrenter, som i v2).

## 3. Signaler (kendt ved udgangen af måned $t$)

- **Carry:** $i_{c,t-1} - i^{US}_{t-1}$ (præcis v2's definition, én måneds publiceringslag).
- **Rentespænd:** $y^{10}_{c,t} - i_{c,t-1}$ (obligations-carry, jf. Koijen et al. 2018).
- **Komposit:** v2's komposit (gennemsnit af tværsnitsstandardiserede carry, 12–1-momentum og value).

## 4. Porteføljekonstruktion (fælles for alle strategier)

- Univers: alle 12 lande. Et land indgår i måned $t$, hvis det har signal, et betaestimat (mindst 24 måneder i vinduet) og afkast i $t+1$. Måneden indgår, hvis mindst 8 lande opfylder det (som v2). Ved lige rang bruges gennemsnitsrang.
- **Rangvægte** (Asness, Moskowitz og Pedersen 2013): $w_{c,t} = \kappa_t\,(\text{rang}_{c,t} - \overline{\text{rang}}_t)$, hvor $\kappa_t$ sætter $\sum_c |w_{c,t}| = 2$ (1 krone lang, 1 krone kort).
- **Dollarneutralisering:** landets dollarbeta $\hat\beta_{c,t}$ estimeres ved OLS af $x_c$ på $h$ over de 36 måneder til og med $t$ (mindst 24). Porteføljens beta er $\hat\beta_{P,t} = \sum_c w_{c,t}\hat\beta_{c,t}$, og afdækningspositionen er $q_t = -\hat\beta_{P,t}$ enheder af $h$.
- Afkast: $R_{t+1} = \sum_c w_{c,t}\,x_{c,t+1} + q_t\,h_{t+1} - \text{omk}_{t+1}$.
- **Handelsomkostninger:** 0,20 % pr. enhed handlet nominel værdi i landepositioner og 0,02 % i EUR/USD-afdækningen. Omsætningen er $\sum_c |w_{c,t}-w_{c,t-1}|$ og $|q_t - q_{t-1}|$.
- Månedlig rebalancering. Evalueringen starter i den første måned, hvor den primære strategi kan beregnes, og er fælles for hele familien.

## 5. Strategifamilien F (de eneste test, der tæller som bekræftende)

| Nr. | Strategi | Afkast | Signal |
|---|---|---|---|
| **P (primær)** | Dollar-neutral carry | $x^{A}$ | Carry |
| F2 | Dollar-neutral valuta-carry (termin/NDF) | $x^{FX}$ | Carry |
| F3 | Dollar-neutral varigheds-carry | $x^{D}$ | Rentespænd |
| F4 | Dollar-neutral komposit | $x^{A}$ | Komposit |

## 6. Statistisk test og beslutningsregel

- $H_0$: $E[R] \le 0$ mod $H_1$: $E[R] > 0$, testet på nettoafkast (efter omkostninger).
- $t$-værdi med Newey-West-standardfejl (3 lags, som i v2). Ensidet $p$.
- **Holm-korrektion** over de fire test i F.
- **Romano-Wolf-stepdown** med stationær blok-bootstrap (gennemsnitlig bloklængde 6 måneder, 10.000 trækninger, seed 20261210). Familien trækkes simultant.
- **Beslutningsregel:** P kaldes statistisk signifikant, kun hvis *både* den Holm-korrigerede $p$ og den Romano-Wolf-korrigerede $p$ er under 0,05. Desuden rapporteres, om $t > 3$ (Harvey, Liu og Zhu 2016).
- Består P ikke testen, rapporteres det. Alt, der testes derefter, mærkes **eksplorativt** og kræver bekræftelse på nye data.

## 7. Rapporteres uanset udfald (robusthed, bruges ikke til at vælge strategi)

- Afkast, volatilitet, Sharpe, maksimalt drawdown, skævhed, værste måned, hitrate og beta til $\Delta$USD (AFE) og $\Delta$VIX.
- **Dekomponering af afdækningen:** afdækningsbenets bidrag og en *konservativ* version, der antager nul dollarpræmie (afdækningsbenets realiserede gennemsnit trækkes ud).
- Samme strategi uden afdækning (effekten af dollarneutraliseringen) og med v2's top 4 – bund 4.
- Delperioder: før/efter 2015 og før/efter 2022 (v2's holdout).
- Omkostningsniveauer: 0; 0,10; 0,20; 0,40 % og breakeven-omkostning.
- Betavindue 24 og 60 måneder; AFE-indekset som dollarmål i stedet for EUR/USD.
- Uden 2008–2009; uden Kina og Indien; kun lande med positiv EMLC-vægt på tidspunktet (investerbart univers).

## 8. Implementerbar fondsvariant (beskrivende)

Til en EM-lokalvalutafond med EMLC som benchmark: benchmarkvægte (EMLC's senest kendte vægte, investerbart univers) plus en aktiv tilt på $0{,}5\times$ P's rangvægte. Negative fondsvægte sættes til nul, og vægtene renormaliseres. Den aktive dollarbeta afdækkes med EUR/USD. Rapporteres: aktivt afkast, tracking error, informationsratio, $t$ og omsætning.

## 9. Euroinvestoren

Long–short-afkast er uafhængige af investorens basisvaluta (bortset fra andenordensled), så resultaterne gælder også for en investor i DKK eller EUR. Fondsvarianten rapporteres både i USD og EUR.
