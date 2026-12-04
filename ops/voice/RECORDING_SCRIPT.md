0# Gawah voice recording kit

Time needed: about 25 minutes. Phone voice recorder is fine.

## What to do (read this first)

1. **Set A (quiet room):** record all 30 lines below. Say each line ONCE, naturally, at normal speed, like a worker at a machine. Not slow, not like a news reader.
2. **Set B (noise):** record lines r01 to r12 AGAIN near real noise: kitchen exhaust, mixer grinder, fan on high, traffic from a window, or a workshop. Write the noise type into `raw\noisy\noise.txt` (one line, for example `mixer grinder running, phone 50 cm away`).
3. Leave **1 second of silence before and after** each line.
4. Do not fix mistakes by editing. If you stumble, say the line again after a pause and keep only the good take (or note it in `notes.txt`).
5. Read the line from the **Roman Hindi** column. The Devanagari is only there to help you say numbers the right way. Lines with no Devanagari (r20 to r22) are meant to be said with English numbers.

### File options (pick ONE per set)

- **Separate files (best):** one file per line, named by id: `r01.m4a`, `r02.m4a` ... Any of m4a, mp3, wav, aac, ogg, opus, amr, 3gp is fine.
- **One long file:** say lines in order r01 to r30 with a clear 2 second pause between lines. Name it anything (for example `quiet_all.m4a`). The converter splits on silence and matches lines in order. If it finds a different number of pieces than lines, it tells you and stops, so you can re-record or split by hand.

### Where to drop the files

- Set A: `C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\raw\quiet\`
- Set B: `C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\raw\noisy\` (plus `noise.txt`)

Then run: `python voice\convert.py` (details in the file header).

## Dial photos (3 short instructions, separate from voice)

- **What to photograph:** any real analog thermometer, pressure gauge, or oven dial you can reach (kitchen oven knob, pressure cooker, tyre gauge, water heater dial). If you have none, a printed gauge picture on a screen is acceptable, but then set `is_screen_image` to `yes` in the csv. Never pass a screen photo off as a real dial.
- **How many:** 6 to 10 photos. Include at least: 2 clear straight-on, 2 angled, 1 with glare, 1 blurry, 1 where the needle is hidden or the dial is dark (unreadable).
- **Where to drop and label:** put photos in `C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\dials\` named d01.jpg, d02.jpg ... and fill in `voice\dials\dials.csv` (a template with 6 example rows is already there, edit it). `true_reading` is what YOU read by eye in person. Leave it empty for unreadable ones.

## The 30 lines

Station shown is where the line would be spoken (oven-line = Oven 1 to 2, 170 to 190 C, rejects up to 5; moulding-line = Machine 1 to 3, 200 to 240 C, rejects up to 10). Set B repeats r01 to r12 only (marked B).

| id | set | station | say this (Roman) | Devanagari | expected fields |
|---|---|---|---|---|---|
| r01 | A+B | oven-line | Batch chaudah, oven do, ek sau assi degree, teen reject | बैच चौदह, ओवन दो, एक सौ अस्सी डिग्री, तीन रिजेक्ट | `{"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3}` |
| r02 | A+B | oven-line | Batch pandrah, oven ek, ek sau pachattar degree, do reject | बैच पंद्रह, ओवन एक, एक सौ पचहत्तर डिग्री, दो रिजेक्ट | `{"batch_no": 15, "machine": "Oven 1", "temperature_c": 175, "rejects": 2}` |
| r03 | A+B | oven-line | Batch pachas, oven do, ek sau pachasi degree, ek reject | बैच पचास, ओवन दो, एक सौ पचासी डिग्री, एक रिजेक्ट | `{"batch_no": 50, "machine": "Oven 2", "temperature_c": 185, "rejects": 1}` |
| r04 | A+B | oven-line | Batch satrah, oven ek, ek sau sattar degree, paanch reject | बैच सत्रह, ओवन एक, एक सौ सत्तर डिग्री, पांच रिजेक्ट | `{"batch_no": 17, "machine": "Oven 1", "temperature_c": 170, "rejects": 5}` |
| r05 | A+B | oven-line | Batch unnis, oven do, ek sau nabbe degree, koi reject nahi | बैच उन्नीस, ओवन दो, एक सौ नब्बे डिग्री, कोई रिजेक्ट नहीं | `{"batch_no": 19, "machine": "Oven 2", "temperature_c": 190, "rejects": 0}` |
| r06 | A+B | oven-line | Batch bayalis, oven ek, ek sau athahattar degree, chaar reject | बैच बयालीस, ओवन एक, एक सौ अठहत्तर डिग्री, चार रिजेक्ट | `{"batch_no": 42, "machine": "Oven 1", "temperature_c": 178, "rejects": 4}` |
| r07 | A+B | moulding-line | Batch baarah, machine do, do sau bees degree, chaar reject | बैच बारह, मशीन दो, दो सौ बीस डिग्री, चार रिजेक्ट | `{"batch_no": 12, "machine": "Machine 2", "temperature_c": 220, "rejects": 4}` |
| r08 | A+B | moulding-line | Batch tees, machine ek, do sau das degree, do reject | बैच तीस, मशीन एक, दो सौ दस डिग्री, दो रिजेक्ट | `{"batch_no": 30, "machine": "Machine 1", "temperature_c": 210, "rejects": 2}` |
| r09 | A+B | moulding-line | Batch solah, machine teen, do sau tees degree, nau reject | बैच सोलह, मशीन तीन, दो सौ तीस डिग्री, नौ रिजेक्ट | `{"batch_no": 16, "machine": "Machine 3", "temperature_c": 230, "rejects": 9}` |
| r10 | A+B | moulding-line | Batch pandrah, machine do, do sau chalis degree, das reject | बैच पंद्रह, मशीन दो, दो सौ चालीस डिग्री, दस रिजेक्ट | `{"batch_no": 15, "machine": "Machine 2", "temperature_c": 240, "rejects": 10}` |
| r11 | A+B | moulding-line | Batch sattar, machine ek, do sau paanch degree, shunya reject | बैच सत्तर, मशीन एक, दो सौ पांच डिग्री, शून्य रिजेक्ट | `{"batch_no": 70, "machine": "Machine 1", "temperature_c": 205, "rejects": 0}` |
| r12 | A+B | moulding-line | Batch ek sau paanch, machine teen, do sau pachchis degree, teen reject | बैच एक सौ पांच, मशीन तीन, दो सौ पच्चीस डिग्री, तीन रिजेक्ट | `{"batch_no": 105, "machine": "Machine 3", "temperature_c": 225, "rejects": 3}` |
| r13 | A | oven-line | Batch baais, oven ek, dedh sau degree, do reject | बैच बाईस, ओवन एक, डेढ़ सौ डिग्री, दो रिजेक्ट | `{"batch_no": 22, "machine": "Oven 1", "temperature_c": 150, "rejects": 2, "flags": ["temperature_low"]}` |
| r14 | A | oven-line | Batch pachchis, oven do, do sau das degree, do reject | बैच पच्चीस, ओवन दो, दो सौ दस डिग्री, दो रिजेक्ट | `{"batch_no": 25, "machine": "Oven 2", "temperature_c": 210, "rejects": 2, "flags": ["temperature_high"]}` |
| r15 | A | moulding-line | Batch solah, machine ek, saadhe do sau degree, teen reject | बैच सोलह, मशीन एक, साढ़े दो सौ डिग्री, तीन रिजेक्ट | `{"batch_no": 16, "machine": "Machine 1", "temperature_c": 250, "rejects": 3, "flags": ["temperature_high"]}` |
| r16 | A | moulding-line | Batch atharah, machine do, do sau tees degree, pandrah reject | बैच अठारह, मशीन दो, दो सौ तीस डिग्री, पंद्रह रिजेक्ट | `{"batch_no": 18, "machine": "Machine 2", "temperature_c": 230, "rejects": 15, "flags": ["rejects_high"]}` |
| r17 | A | oven-line | Batch solah, oven do, chaar reject | बैच सोलह, ओवन दो, चार रिजेक्ट | `{"batch_no": 16, "machine": "Oven 2", "temperature_c": null, "rejects": 4, "followup": "ask_temperature_c"}` |
| r18 | A | moulding-line | Batch baarah, machine teen, do sau bees degree | बैच बारह, मशीन तीन, दो सौ बीस डिग्री | `{"batch_no": 12, "machine": "Machine 3", "temperature_c": 220, "rejects": null, "followup": "ask_rejects"}` |
| r19 | A | oven-line | Oven ek, ek sau assi degree, do reject | ओवन एक, एक सौ अस्सी डिग्री, दो रिजेक्ट | `{"batch_no": null, "machine": "Oven 1", "temperature_c": 180, "rejects": 2, "followup": "ask_batch_no"}` |
| r20 | A | oven-line | batch seventeen, oven two, one eighty five degree, saat reject | (say in English numbers) | `{"batch_no": 17, "machine": "Oven 2", "temperature_c": 185, "rejects": 7, "flags": ["rejects_high"]}` |
| r21 | A | moulding-line | batch 21, machine 3, 220 degree, 4 reject | (say in English numbers) | `{"batch_no": 21, "machine": "Machine 3", "temperature_c": 220, "rejects": 4}` |
| r22 | A | oven-line | Batch twenty three, oven one, ek sau assi degree, do reject | (say in English numbers) | `{"batch_no": 23, "machine": "Oven 1", "temperature_c": 180, "rejects": 2}` |
| r23 | A | moulding-line | Machine teen band, mould change, pachchis minute | मशीन तीन बंद, मोल्ड बदलना, पच्चीस मिनट | `{"machine": "Machine 3", "reason_code": "mould_change", "minutes": 25}` |
| r24 | A | moulding-line | Machine ek band, bijli gayi, tees minute | मशीन एक बंद, बिजली गई, तीस मिनट | `{"machine": "Machine 1", "reason_code": "power_cut", "minutes": 30}` |
| r25 | A | oven-line | Oven do band, maal nahi, paintalis minute | ओवन दो बंद, माल नहीं, पैंतालीस मिनट | `{"machine": "Oven 2", "reason_code": "no_material", "minutes": 45}` |
| r26 | A | oven-line | Oven ek band, safai, das minute | ओवन एक बंद, सफाई, दस मिनट | `{"machine": "Oven 1", "reason_code": "cleaning", "minutes": 10}` |
| r27 | A | any | Haan | हां | `{"answer": "yes"}` |
| r28 | A | any | Nahi | नहीं | `{"answer": "no"}` |
| r29 | A | any | Haan sahi hai | हां सही है | `{"answer": "yes"}` |
| r30 | A | any | Nahi galat hai | नहीं गलत है | `{"answer": "no"}` |

## Notes per line

- **r01** (normal): Same as app example
- **r02** (normal): 15 vs 50 trap
- **r03** (normal): 50 vs 15, and 185 (pachasi)
- **r04** (normal): 17 vs 70; both limits exactly on the edge, so NOT out of limit
- **r05** (normal): 19 vs 90; zero rejects said as 'koi reject nahi'
- **r06** (normal): long number words
- **r07** (normal): Same as moulding example
- **r08** (normal): 210 trap (do sau das)
- **r09** (normal): nau vs no
- **r10** (normal): both limits on the edge, so NOT out of limit
- **r11** (normal): 205; shunya = 0
- **r12** (normal): 3-digit batch 105
- **r13** (out_of_limit): dedh sau = 150, below 170
- **r14** (out_of_limit): too hot, like the app sample
- **r15** (out_of_limit): saadhe do sau = 250. The parser word list has dedh/dhai but NOT saadhe, so this may legitimately fail to parse; that is a finding, not a recording error
- **r16** (out_of_limit): rejects above 10
- **r17** (missing_field): temperature missing, same as app sample s3
- **r18** (missing_field): rejects missing
- **r19** (missing_field): batch number missing
- **r20** (hinglish): English numbers inside Hindi; same as app sample s4. 7 is above the oven limit of 5
- **r21** (hinglish): say the digits as English: twenty one, three, two twenty, four
- **r22** (hinglish): English batch number, Hindi temperature
- **r23** (downtime): app example 'pachees' is not in the word list; use pachchis
- **r24** (downtime): power cut
- **r25** (downtime): 'nahi' inside a reason, must not become a 'no' answer
- **r26** (downtime): cleaning
- **r27** (answer): short answer
- **r28** (answer): short answer
- **r29** (answer): longer yes
- **r30** (answer): longer no

## Group summary

r01 to r12 normal batch (6 oven, 6 moulding). r13 to r16 out of limit. r17 to r19 one field missing. r20 to r22 Hinglish and English digits. r23 to r26 downtime. r27 to r30 short answers.

`flags` and `followup` in the expected fields are what the app should show or ask, not words you say. `minutes` is the downtime length. Machine names follow stations.json ("Oven 1", "Machine 3").
