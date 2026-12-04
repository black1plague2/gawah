## Voice: whole-row and per-field (non-downtime, non-answer lines)

| Transcript used | Set | Whole row | batch_no | machine | temperature_c | rejects |
|---|---|---|---|---|---|---|
| Script text (parser alone, no model) | quiet | 21/22 (95%) | 22/22 (100%) | 22/22 (100%) | 21/22 (95%) | 22/22 (100%) |
| Script text (parser alone, no model) | noisy | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) |
| Devanagari transcript | quiet | 15/22 (68%) | 17/22 (77%) | 19/22 (86%) | 19/22 (86%) | 20/22 (91%) |
| Devanagari transcript | noisy | 11/12 (92%) | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) | 11/12 (92%) |
| Roman transcript | quiet | 16/22 (73%) | 19/22 (86%) | 22/22 (100%) | 20/22 (91%) | 21/22 (95%) |
| Roman transcript | noisy | 11/12 (92%) | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) | 11/12 (92%) |

Whole row also requires the right status/ask (complete, or the expected follow-up for missing-field lines).

Fallback policy (Devanagari first; use Roman only when Devanagari did not give a complete row): quiet 17/22 (77%), noisy 11/12 (92%). This is a post-hoc view: it is not what the product does today.

## Voice: per line (Y = whole row right)

| Set | Id | Group | Script | Roman transcript | Dev | Roman | Verdict |
|---|---|---|---|---|---|---|---|
| quiet | r01 | normal | Batch chaudah, oven do, ek sau assi degree, teen reject | batch chaudah oven do ek sau assi degree teen reject | Y | Y | ok |
| quiet | r02 | normal | Batch pandrah, oven ek, ek sau pachattar degree, do reject | Batch pandrah, oven ek, ek sau pachahattar degree, do reject | Y | N | see notes |
| quiet | r03 | normal | Batch pachas, oven do, ek sau pachasi degree, ek reject | batch pachaas oven do ek sau pachaasi degree ek reject | Y | Y | ok |
| quiet | r04 | normal | Batch satrah, oven ek, ek sau sattar degree, paanch reject | batch satrah oven ek ek sau sattar degree paanch reject | Y | Y | ok |
| quiet | r05 | normal | Batch unnis, oven do, ek sau nabbe degree, koi reject nahi | Batch unnis oven do ek sau nabbe degree koi reject nahi | Y | Y | ok |
| quiet | r06 | normal | Batch bayalis, oven ek, ek sau athahattar degree, chaar reject | ech bayaalis ovan ek ek sau athahattar degree chaar rijekt | N | N | see notes |
| quiet | r07 | normal | Batch baarah, machine do, do sau bees degree, chaar reject | Batch barah machine do do sau bees degree chaar reject | Y | Y | ok |
| quiet | r08 | normal | Batch tees, machine ek, do sau das degree, do reject | batch tees machine ek do sau das degree do reject | Y | Y | ok |
| quiet | r09 | normal | Batch solah, machine teen, do sau tees degree, nau reject | Batch solah, machine teen, do sau tees degree, no reject. | N | N | see notes |
| quiet | r10 | normal | Batch pandrah, machine do, do sau chalis degree, das reject | Batch pandrah machine do do sau chalis degree das reject | Y | Y | ok |
| quiet | r11 | normal | Batch sattar, machine ek, do sau paanch degree, shunya reject | batch sattar machine ek do sau paanch degree shunya reject | Y | Y | ok |
| quiet | r12 | normal | Batch ek sau paanch, machine teen, do sau pachchis degree, teen reject | Batch ek sau paanch machine teen do sau pachchis degree teen reject | Y | Y | ok |
| quiet | r13 | out_of_limit | Batch baais, oven ek, dedh sau degree, do reject | Batch baees oven ek dedh sau degree do reject | Y | Y | ok |
| quiet | r14 | out_of_limit | Batch pachchis, oven do, do sau das degree, do reject | Batch pachchees avan do do sau das degree do reject | Y | Y | ok |
| quiet | r15 | out_of_limit | Batch solah, machine ek, saadhe do sau degree, teen reject | batch solah, machine ek, saadhe do sau degree, teen reject | N | N | parser gap |
| quiet | r16 | out_of_limit | Batch atharah, machine do, do sau tees degree, pandrah reject | batch atharah machine do do sau tees degree pandrah reject | Y | Y | ok |
| quiet | r17 | missing_field | Batch solah, oven do, chaar reject | batch solah, oven do, chaar reject | Y | Y | ok |
| quiet | r18 | missing_field | Batch baarah, machine teen, do sau bees degree | H baarah machine teen do sau bees degree | N | N | see notes |
| quiet | r19 | missing_field | Oven ek, ek sau assi degree, do reject | Oven ek ek sau assi degree do reject | Y | Y | ok |
| quiet | r20 | hinglish | batch seventeen, oven two, one eighty five degree, saat reject | Batch seventeen, oven two, one eighty five degree, saat reject | N | Y | see notes |
| quiet | r21 | hinglish | batch 21, machine 3, 220 degree, 4 reject | H twenty one machine three two twenty degree four reject | N | N | see notes |
| quiet | r22 | hinglish | Batch twenty three, oven one, ek sau assi degree, do reject | batch twenty three oven one ek sau assi degree do reject | N | Y | see notes |
| quiet | r23 | downtime | Machine teen band, mould change, pachchis minute | Machine teen band mould change pachchees minute | reason N, min Y | reason Y, min Y | no parser path; transcript check only |
| quiet | r24 | downtime | Machine ek band, bijli gayi, tees minute | machine ek band bijli gayi tees minute | reason Y, min Y | reason Y, min Y | no parser path; transcript check only |
| quiet | r25 | downtime | Oven do band, maal nahi, paintalis minute | Oven do band, maal nahi, paintalis minute | reason Y, min Y | reason Y, min Y | no parser path; transcript check only |
| quiet | r26 | downtime | Oven ek band, safai, das minute | Oven ek band safai das minute | reason Y, min Y | reason Y, min Y | no parser path; transcript check only |
| quiet | r27 | answer | Haan | Haan | Y | Y | ok |
| quiet | r28 | answer | Nahi | Nahi | Y | Y | ok |
| quiet | r29 | answer | Haan sahi hai | Haan sahi hai | Y | Y | ok |
| quiet | r30 | answer | Nahi galat hai | nahi galat hai | Y | Y | ok |
| noisy | r01 | normal | Batch chaudah, oven do, ek sau assi degree, teen reject | Batch chaudah oven do ek sau assi degree teen reject | Y | Y | ok |
| noisy | r02 | normal | Batch pandrah, oven ek, ek sau pachattar degree, do reject | batch pandrah, oven ek, ek sau pachhattar degree, do reject | Y | Y | ok |
| noisy | r03 | normal | Batch pachas, oven do, ek sau pachasi degree, ek reject | Batch pachaas, oven do, ek sau pachaasi degree, ek reject. | Y | Y | ok |
| noisy | r04 | normal | Batch satrah, oven ek, ek sau sattar degree, paanch reject | Batch satrah oven ek ek sau sattar degree paanch reject | Y | Y | ok |
| noisy | r05 | normal | Batch unnis, oven do, ek sau nabbe degree, koi reject nahi | Batch unnis, oven do, ek sau nabbe degree, koi reject nahi. | Y | Y | ok |
| noisy | r06 | normal | Batch bayalis, oven ek, ek sau athahattar degree, chaar reject | batch bayaalees avan ek ek sau athhattar degree chaar reject | Y | Y | ok |
| noisy | r07 | normal | Batch baarah, machine do, do sau bees degree, chaar reject | batch baarah machine do do sau bees degree chaar reject | Y | Y | ok |
| noisy | r08 | normal | Batch tees, machine ek, do sau das degree, do reject | Batch tees, machine ek, do sau das degree, do reject. | Y | Y | ok |
| noisy | r09 | normal | Batch solah, machine teen, do sau tees degree, nau reject | Batch sola, machine teen, do sau tees degree, no reject. | N | N | see notes |
| noisy | r10 | normal | Batch pandrah, machine do, do sau chalis degree, das reject | Batch pandrah machine do do sau chalis degree das reject | Y | Y | ok |
| noisy | r11 | normal | Batch sattar, machine ek, do sau paanch degree, shunya reject | batch sattar machine ek do sau paanch degree shunya reject | Y | Y | ok |
| noisy | r12 | normal | Batch ek sau paanch, machine teen, do sau pachchis degree, teen reject | Batch ek sau paanch machine teen do sau pachchees degree teen reject | Y | Y | ok |

Downtime (quiet, 4 clips, Roman transcript): reason phrase present 4/4, minutes number present 4/4. The repo has no downtime parser (log_downtime is a Live-agent tool), so this only shows the transcript carries what the tool needs.

Yes/no answers (confirm): Devanagari 4/4, Roman 4/4.

## Dials

| Photo | Truth | Model reading | Status | Conf | Grade (+-5 correct, +-10 near) | Cross-check vs spoken 180 | Expected cross-check |
|---|---|---|---|---|---|---|---|
| d01.jpg | 180 C | None | unreadable | 0.95 | wrong (said unreadable) | unreadable | match |
| d02.jpg | 170 C | 170 | readable | 0.9 | correct | mismatch | mismatch |
| d03.jpg | 190 C | 200 | readable | 0.95 | near | mismatch | mismatch |
| d04.jpg | 175 C | 180 | readable | 0.95 | correct | match | match |
| d05.jpg | 185 C | 200 | readable | 0.9 | wrong | mismatch | match |
| d06.jpg | 180 C | None | unreadable | 0.9 | wrong (said unreadable) | unreadable | match |
| d07.jpg | unreadable C | None | unreadable | 0.0 | correct | unreadable | None |
| d08.jpg | 0 min | 0 | readable | 0.99 | correct | None | None |
| d10.jpg | 180 C | 180 | readable | 0.95 | correct | match | match |

All 9 photos: 5 correct, 1 near, 3 wrong. Temperature photos with a true reading (7): 3 correct, 1 near.
Cross-check agrees with the expected match/mismatch on 4/7 temperature photos; 2 came back unreadable (the app would send these to review).
