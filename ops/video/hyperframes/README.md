# HyperFrames main cut (v5)

The source of `main-hyperframes-final.mp4`: one paper-and-ink world rendered with
[HyperFrames](https://github.com/heygen-com/hyperframes) 0.10.15 (Apache-2.0). It reuses the real
app recording and the checked narration mix from the v4 narrated cut; every frame of app footage
comes from that recording.

Media stays out of git. To rebuild, make a HyperFrames project (`npx hyperframes init`), copy these
files into it, and fill `assets/` with:

- `clips/*.mp4`: run `prep_clips.py` (reads `gawah-lanes\video\v4-narrated` and its recordings)
- `mix.wav`: the v4 `main-A-paper.mix.wav`
- `dial.jpg`: the d10 dial photo
- `gsap.min.js` 3.15.0, and the Kokila and Mangal Devanagari fonts in `fonts/`

Then run `python build_captions.py` and `npx hyperframes render -o ../main-hyperframes.mp4 --crf 18`.
Finally, remux the audio normalised to -16 LUFS:
`ffmpeg -i main-hyperframes.mp4 -i assets/mix.wav -map 0:v -map 1:a -c:v copy -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:a aac -b:a 192k main-hyperframes-final.mp4`.

## v5.1 (5 Dec 2026): Show dial and Gemini Enterprise

The cut is now 119.6 s. `showdial.html` replaces the photo-upload witness beat (34-47 s): it uses a
recording of the operator's Show dial flow on the official service, made with `record_showdial.py`
(the d10 photo as the camera, the r14 clip as the mic; it ends on Nahi, so nothing is saved). The
dial check returned "Dial 180 dikha raha hai, aapne 210 bola. Supervisor dekhega." Clips 30-32 are cut
from that recording (5 s at 1x, 4 s at 3x, then a 4 s hold on the result). `enterprise.html` (73-82 s)
shows the Ask gawah agent in Gemini Enterprise. Its screenshots were taken in the browser and cropped to
the chat column, with no account details. Its answer, Oven 2 23 rejects, Oven 1 11 and 0 needing review,
matched `/api/rows` at that time. Later beats move 9 s later, and the tagline shortens to 5.6 s.
`build_mix.py` rebuilds `mix.wav` from the v4 narration, the first worker and Live clips, and two new Kore
lines synthesised with `ops/video/narration.py` through Vertex AI and ADC.

## v5 inspection

Inspected on 5 Dec 2026: 112.0 s at 1920x1080 and 30 fps, -16.3 LUFS integrated, -1.5 dBTP,
`hyperframes check` with no errors, and a contact sheet of a frame every 2 s.
