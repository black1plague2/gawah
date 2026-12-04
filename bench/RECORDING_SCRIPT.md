# Real-voice recording script

Read each numbered line into its own file: `bench/real/garv/hi01.wav`,
`hinglish01.wav`, or `en01.wav`, matching `bench/real/recordings.csv`.
These are planned recordings; no real speech has been supplied yet.

Use WAV, preferably 16 kHz, mono, 16-bit PCM. Keep the same phone, microphone
distance (about 20 cm), and input gain throughout. Leave about half a second
of room sound before and after each line. Speak naturally; keep mistakes and
write what you actually said in the CSV transcript rather than silently
correcting the reference. Record a quiet set first. For a floor set, use a
different speaker/set directory and new IDs, and note the machine, distance,
location and background conditions. Capture 20–30 seconds of noise without
speech separately in `bench/noise/real/`. Follow the site's recording rules.

The numbers below are spoken production observations, not instructions to
operate machinery. Out-of-limit values deliberately test the parser. The CSV
contains their intended fields. Change `recorded` to `true` only after the
corresponding file exists. Add each recorded clip to `bench/corpus.json` with
`source: "real"`; unrecorded CSV rows must not enter a measurement.

## Hindi

1. `hi01` — बैच चौदह, ओवन दो, एक सौ अस्सी डिग्री, तीन रिजेक्ट।
2. `hi02` — बैच पंद्रह, ओवन एक, दो सौ दस डिग्री, दो रिजेक्ट।
3. `hi03` — बैच सोलह, ओवन दो, एक सौ पचहत्तर डिग्री, चार रिजेक्ट।
4. `hi04` — बैच सत्रह, ओवन दो, एक सौ पचासी डिग्री, सात रिजेक्ट।
5. `hi05` — बैच अठारह, ओवन एक, एक सौ नब्बे डिग्री, शून्य रिजेक्ट।
6. `hi06` — बैच उन्नीस, ओवन दो, एक सौ सत्तर डिग्री, पाँच रिजेक्ट।
7. `hi07` — बैच बीस, ओवन एक, एक सौ पचास डिग्री, एक रिजेक्ट।
8. `hi08` — बैच इक्कीस, ओवन दो, दो सौ डिग्री, छह रिजेक्ट।
9. `hi09` — बैच बाईस, ओवन एक, एक सौ अस्सी डिग्री, दस रिजेक्ट।
10. `hi10` — बैच तेईस, ओवन दो, एक सौ पचहत्तर डिग्री, दो रिजेक्ट।

## Hinglish

11. `hinglish01` — Batch chaudah, oven two, ek sau assi degree, teen reject.
12. `hinglish02` — Batch fifteen, oven ek, do sau das degree, two rejects.
13. `hinglish03` — Batch solah, oven two, one seventy five degree, chaar reject.
14. `hinglish04` — Batch seventeen, oven do, one eighty five degree, saat reject.
15. `hinglish05` — Batch atharah, oven one, ek sau nabbe degree, zero rejects.
16. `hinglish06` — Batch nineteen, oven do, one seventy degree, paanch reject.
17. `hinglish07` — Batch bees, oven one, ek sau pachaas degree, one reject.
18. `hinglish08` — Batch twenty one, oven do, do sau degree, six rejects.
19. `hinglish09` — Batch baees, oven one, one eighty degree, das reject.
20. `hinglish10` — Batch twenty three, oven do, ek sau pachattar degree, two rejects.

## English

21. `en01` — Batch fourteen, oven two, one hundred eighty degrees, three rejects.
22. `en02` — Batch fifteen, oven one, two hundred ten degrees, two rejects.
23. `en03` — Batch sixteen, oven two, one hundred seventy five degrees, four rejects.
24. `en04` — Batch seventeen, oven two, one hundred eighty five degrees, seven rejects.
25. `en05` — Batch eighteen, oven one, one hundred ninety degrees, zero rejects.
26. `en06` — Batch nineteen, oven two, one hundred seventy degrees, five rejects.
27. `en07` — Batch twenty, oven one, one hundred fifty degrees, one reject.
28. `en08` — Batch twenty one, oven two, two hundred degrees, six rejects.
29. `en09` — Batch twenty two, oven one, one hundred eighty degrees, ten rejects.
30. `en10` — Batch twenty three, oven two, one hundred seventy five degrees, two rejects.
