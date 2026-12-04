# Market, gaps and savings model (checked 4 Dec 2026)

## Market in one paragraph
Global connected-worker and MES tools (Augmentir, Tulip about $100–250 per interface per month with a 10-interface minimum, MaintainX $20–75 per user, Guidewheel from $25k/yr, Redzone, Poka/IFS, Parsable/CAI) are English-first, priced for enterprises, and not voice-first. Indian MES and ERP tools (Infinite Uptime/Altizon, FlowSense, MAFLO, Kladana, Vyapar) use tablets or counters, with no voice. Indic voice AI companies (Sarvam Samvaad, Gnani) serve banking and finance, not factories. Udyog has Hindi voice for billing only. **We found no Indian product for voice-first production logging, and no product that checks a phone photo of a dial against a spoken value.**

## Why now
Revised Schedule M (pharma GMP) applies to MSMEs from 1 Jan 2026, covering about 8,500 units ([Business Standard](https://www.business-standard.com/industry/news/schedule-m-extension-for-msme-pharma-firms-unlikely-125122901058_1.html)). FSSAI licence conditions require daily production records. Udyam has 10.26 crore registrations ([PIB](https://www.pib.gov.in/FactsheetDetails.aspx?Id=149117)).

## Cited numbers
- 21 minutes per shift spent on logging and reporting ([OFS/Machinery Market](https://www.machinery-market.co.uk/news/42708)).
- 65% of supervisors spend up to 4 hours a shift on manual data work ([L2L 2025](https://www.l2l.com/blog/2025-report-manufacturing-downtime)).
- OEE in Indian SMEs is 15–60%, against 85% world class ([EUDL](https://eudl.eu/pdf/10.4108/eai.7-12-2021.2315114)).
- Loss in the bakery production section is 1.56–1.85% ([MDPI 2023](https://mdpi.com/2305-6290/7/1/2)).
- Moulding scrap: best practice is 0–1.5% ([PlasticsToday](https://plasticstoday.com/injection-molding/the-troubleshooter-a-primer-on-plastics-processing-fundamentals)).
- Errors copying from paper: 0.5–6.4% per field (clinical data, [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC2409998)).
- 1-10-100 rule for how cost grows the later a defect is found (a heuristic).

## Savings model (section 4)
Monthly saving = A + B + C + D. Every input is editable in the app, and results are shown at 0.5x and 2x.
- **A, scrap avoided** = output value × baseline loss % × share avoided by live flags × cost factor
- **B, downtime recovered** = downtime hours × share recovered via reason Pareto × contribution per hour
- **C, logging time** = operators × shifts × days × (paper minutes − Gawah minutes)/60 × labour rate
- **D, supervisor compiling** = hours/day × days × supervisor rate
- Risk avoided (compliance penalties, recalls) goes on a separate line, never inside the total.

Worked examples (inputs other than 1.8% and 21 minutes are assumptions):
- **Bakery:** 2,000 kg/day, 26 days, Rs 60/kg, 1.8% loss, 25% avoided, 6 operators × 2 shifts, 21 to 5 minutes, about **Rs 27,500/month**.
- **Moulding (10 machines):** 5% scrap cut by 1 point at cost factor 0.6, 8% downtime with 10% recovered at Rs 600/hour, 8 operators, about **Rs 87,000/month**.

## What the app records to prove it
Event time vs entry time, seconds per record, read-back corrections, dial mismatch rate and size, time to acknowledge an out-of-limit value, rejects per batch, downtime with start, end and reason, records completed by follow-up questions, and a 2-week paper baseline vs 2 weeks of Gawah.
