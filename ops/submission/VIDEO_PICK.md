# Submission video pick

Checked 5 December 2026. The rule recorded in [DEMO_VIDEO_SCRIPT.md](DEMO_VIDEO_SCRIPT.md) is **1–2 minutes** (60–120 seconds).

**Main visual cut: `demo_sbs_classic.mp4`.** At 109.36 seconds it fits the limit, keeps the fuller demonstration sequence and uses bilingual captions to explain the operator-to-dashboard flow.

**Backup visual cut: `demo_story.mp4`.** At 92.92 seconds it fits the limit with more spare time and larger single-screen views; its edit drops the explicit supervisor-review beat, so prefer classic when showing the complete human hand-off.

**Both picks need audio before submission. Every file in this inventory has zero audio streams.** These are silent visual cuts; they do not contain the worker's speech, Gemini's read-back or narration. Garv should watch the final narrated export from beginning to end and confirm its duration before uploading. A separate narrated-video lane is in progress; its exports are outside this requested `v3-final` inventory and have not been verified here. Nothing was uploaded.

## Measured inventory

Folder: `C:\Users\GARV BANSAL\Documents\gawah-lanes\video\v3-final`.

| File | Duration | Resolution | Frame rate | Audio streams | Fits 60–120 s? |
|---|---:|---|---:|---:|---|
| `demo_sbs_classic.mp4` | 109.36 s (1:49.36) | 1920 × 1080 | 25 fps | 0 | Yes |
| `demo_sbs_classic_nocaptions.mp4` | 104.52 s (1:44.52) | 1920 × 1080 | 25 fps | 0 | Yes |
| `demo_sbs_fast.mp4` | 59.16 s (0:59.16) | 1920 × 1080 | 25 fps | 0 | No: below one minute |
| `demo_sbs_triptych.mp4` | 110.28 s (1:50.28) | 1920 × 1080 | 25 fps | 0 | Yes |
| `demo_story.mp4` | 92.92 s (1:32.92) | 1920 × 1080 | 25 fps | 0 | Yes |
| `teaser_20s.mp4` | 20.52 s (0:20.52) | 1080 × 1920 | 25 fps | 0 | No: social teaser only |

The triptych fits the duration rule, but the sampled register view has smaller text than the focused classic/story views. The no-captions cut leaves more explanation dependent on narration. Keep the fast cut and vertical teaser for social posts rather than the submission video.

## Verification

All six local MP4s were probed successfully with `ffprobe 9.1-essentials_build-www.gyan.dev`:

```powershell
ffprobe -v error -show_entries format=duration:stream=codec_type,width,height,r_frame_rate -of json "<file.mp4>"
```

The JSON output lists one video stream and no audio stream for each file. Frames at 28 seconds were visually inspected for classic, story and triptych; `ops/video/beats.json` and `compose.py` were checked for the variant layout and omitted beats. This was metadata and sampled-frame review, not full playback of a narrated export.

The probe binary was obtained through the [Windows build provider linked by FFmpeg](https://ffmpeg.org/download.html#build-windows), using [Gyan's release build](https://www.gyan.dev/ffmpeg/builds/). The downloaded archive's SHA-256 matched the [published checksum](https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip.sha256): `b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd`. The binary, archive and sampled frames stayed in the local temporary directory; no media was added to git.
