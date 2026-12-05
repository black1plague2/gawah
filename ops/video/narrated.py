"""Render one of four named narrated styles from the existing recorder's footage.

Example:
  python ops/video/narrated.py <official run> --tamper-run <local run> \
    --style A-paper --cut main --voice-manifest <voiceover/manifest.json> \
    --clip1 <r01.wav> --clip2 <r14.wav> --out <silent.mp4>

The MP4 is silent. Its adjacent .edit.json is an explicit audio conform for the
final mixer; original speech is never accelerated. Only video waits are edited.
"""
import argparse
import io
import json
import math
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
from PIL import Image

from compose import Rec
from styles import FPS, PRESETS, caption_chunks, edit_plan, frame

FFMPEG=imageio_ffmpeg.get_ffmpeg_exe()
HERE=Path(__file__).resolve().parent


def duration(path):
    with wave.open(str(path),"rb") as w:
        return w.getnframes()/w.getframerate()


def _point(rec,name,delta=0):
    if name not in rec.marks:
        raise ValueError(f"Recording has no {name!r} mark")
    return max(0,float(rec.marks[name])+delta)


def _rect(rec,names,pane,pad=55):
    boxes=[rec.rects[n] for n in names if n in rec.rects and rec.rects[n].get("pane")==pane]
    if not boxes:return None
    W,H=(390,1200) if pane=="op" else (1280,800)
    x0=min(b["x"] for b in boxes)-pad; y0=min(b["y"] for b in boxes)-pad
    x1=max(b["x"]+b["w"] for b in boxes)+pad; y1=max(b["y"]+b["h"] for b in boxes)+pad
    x0=max(0,x0); y0=max(0,y0); x1=min(W,x1); y1=min(H,y1)
    if x1-x0<80 or y1-y0<60:return None
    # Phone evidence is always full width; the camera selects the action vertically.
    if pane=="op":x0,x1=0,W
    return (x0,y0,x1,y1)


def source_plan(rec,tamper,cut):
    """Conform the shared story to real marks; each source stretch is explicit."""
    output=[]
    for beat in edit_plan(cut):
        ident=beat["id"]; start=beat["start"]; end=beat["end"]; length=end-start
        def add(lo,hi,pane,a,b,phase="",focus=None,local=False,freeze=False):
            a=max(0,float(a)); b=max(a+.04,float(b))
            output.append(dict(beat=ident,start=lo,end=hi,pane=pane,source_start=a,source_end=b,
                               phase=phase,focus=focus,local=local,freeze=freeze))
        if ident in ("intro","noise","architecture","tagline"):
            add(start,end,"op",0,.1,"graphics",freeze=True)
        elif ident=="live_intro":
            a=_point(rec,"b2_start")
            add(start,end,"op",a,a+.05,"phone",freeze=True)
        elif ident=="live":
            a=_point(rec,"c1_audio_start") if "c1_audio_start" in rec.marks else _point(rec,"b2_start",1)
            box=_rect(rec,["op_mic","op_values","op_yesno"],"op",25)
            if cut=="teaser":
                # A complete read-back at native speed; hold its displayed draft
                # where the real network delivered speech after the Haan tap.
                add(start,end-.25,"op",_point(rec,"b2_haan",-.35),_point(rec,"b2_haan",-.3),"phone",box,freeze=True)
                add(end-.25,end,"op",_point(rec,"b2_haan",-.25),_point(rec,"b2_saved",.45),"phone",box)
            else:
                # The first worker clip is 6.656 s. Removing the network pause
                # leaves the native read-back audible before confirmation.
                k=min(end-2,start+6.656)
                add(start,k,"op",a,a+(k-start),"phone",box)
                add(k,end,"op",_point(rec,"b2_haan",-.35),_point(rec,"b2_haan",-.3),"phone",box,freeze=True)
        elif ident=="confirm":
            half=min(4,length*.48)
            add(start,start+half,"op",_point(rec,"b2_haan",-.65),_point(rec,"b2_saved",.7),"phone",_rect(rec,["op_values","op_yesno","op_saved"],"op"))
            add(start+half,end,"dash",_point(rec,"b2_dash_row",-.25),_point(rec,"b2_end"),"dashboard",_rect(rec,["dash_log_first"],"dash",100))
        elif ident=="witness":
            # The long vision wait is omitted. These are real before/after states.
            if cut=="teaser":
                add(start,end,"op",_point(rec,"b3_wait_end",-.15),_point(rec,"b3_saved",.4),"result",_rect(rec,["op_witness2"],"op",95))
            else:
                k=start+length*.42; m=start+length*.61; n=start+length*.72
                add(start,k,"op",_point(rec,"b3_start"),_point(rec,"b3_readback",.5),"phone",_rect(rec,["op_values3"],"op",85))
                add(k,m,"op",_point(rec,"b3_photo",-.8),_point(rec,"b3_photo",.8),"photo",_rect(rec,["op_witness"],"op",130))
                add(m,n,"op",_point(rec,"b3_wait_start"),_point(rec,"b3_wait_start",.4),"wait",_rect(rec,["op_witness"],"op",130),freeze=True)
                add(n,end,"op",_point(rec,"b3_wait_end",-.1),_point(rec,"b3_saved",.4),"result",_rect(rec,["op_witness2"],"op",100))
        elif ident=="review":
            k=start+length*.64
            add(start,k,"dash",_point(rec,"b4_start"),_point(rec,"b4_cleared",1.3),"review",_rect(rec,["dash_review_item","dash_review_cleared"],"dash",65))
            add(k,end,"reg",_point(rec,"b5_reviews"),_point(rec,"b5_end"),"register",_rect(rec,["reg_reviews","reg_seal_status2"],"reg",60))
        elif ident=="ask":
            k=start+min(3,length*.25)
            add(start,k,"dash",_point(rec,"ask_start"),_point(rec,"ask_wait_start",.2),"question",_rect(rec,["dash_ask_form"],"dash",80))
            add(k,end,"dash",_point(rec,"ask_wait_end"),_point(rec,"ask_end"),"answer",_rect(rec,["dash_ask_answer"],"dash",65))
        elif ident=="tamper":
            if tamper is None:raise ValueError("The tamper beat requires --tamper-run from a local server")
            k=start+min(3,length*.37)
            add(start,k,"dash",_point(tamper,"tamper_start"),_point(tamper,"tamper_edit",.3),"local",_rect(tamper,["dash_seal_chip2"],"dash",90),local=True)
            add(k,end,"dash",_point(tamper,"tamper_broken"),_point(tamper,"tamper_end"),"broken",_rect(tamper,["dash_seal_chip3"],"dash",90),local=True)
    return output


class Frames:
    """Sequential ffmpeg reader for one real source stretch at output frame rate."""
    def __init__(self,rec,pane,segment):
        self.p=None;self.last=None;self.buffer=bytearray()
        self.size=(390,1200) if pane=="op" else (1280,800)
        raw=Path(rec.tl["videos"][pane])
        if not raw.exists():
            candidates=list((rec.dir/"raw"/pane).glob("*.webm"))
            if len(candidates)==1:raw=candidates[0]
        if not raw.exists():raise FileNotFoundError(raw)
        off=rec.tl.get("offsets",{}).get(pane,0)
        a=segment["source_start"]+off
        outlen=segment["end"]-segment["start"]
        srclen=segment["source_end"]-segment["source_start"]
        speed=srclen/outlen
        if segment.get("freeze"):
            vf=f"scale={self.size[0]}:{self.size[1]},fps={FPS},tpad=stop_mode=clone:stop_duration={outlen+1}"
            limit=["-t","0.06"]
        else:
            vf=f"setpts=(PTS-STARTPTS)/{speed:.9f},scale={self.size[0]}:{self.size[1]},fps={FPS},tpad=stop_mode=clone:stop_duration=2"
            limit=["-t",f"{srclen+.2:.4f}"]
        cmd=[FFMPEG,"-hide_banner","-loglevel","error","-threads","1","-ss",f"{a:.4f}",*limit,"-i",str(raw),"-vf",vf,"-t",f"{outlen+.1:.4f}","-an","-f","image2pipe","-vcodec","mjpeg","-threads","1","-q:v","2","-pix_fmt","yuvj444p","pipe:1"]
        self.p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)

    def next(self):
        while True:
            end=self.buffer.find(b"\xff\xd9")
            if end>=0:
                data=bytes(self.buffer[:end+2]);del self.buffer[:end+2]
                self.last=Image.open(io.BytesIO(data)).convert("RGB")
                break
            more=self.p.stdout.read(65536)
            if not more:break
            self.buffer.extend(more)
        if self.last is None:raise RuntimeError("The video source yielded no frame")
        return self.last

    def close(self):
        if self.p:
            self.p.stdout.close()
            if self.p.poll() is None:self.p.terminate()
            self.p.wait()


def _live_segments(rec,tag):
    a=_point(rec,f"{tag}_released")
    b=_point(rec,f"{tag}_haan")
    segs=[s for s in rec.tl.get("audio",{}).get("segments",[]) if s.get("duration",0)>.025 and a-.5<=s["at"]<b]
    if not segs:return []
    groups=[]
    for seg in segs:
        at=float(seg["at"]);end=at+float(seg["duration"])
        if groups and at-groups[-1][1]<.3:groups[-1][1]=max(groups[-1][1],end)
        else:groups.append([at,end])
    return groups


def audio_conform(rec,cut,clip1=None,clip2=None):
    """Return exact original speech ranges at native speed, with translation captions."""
    plan=edit_plan(cut)
    live=next(b for b in plan if b["id"]=="live")
    events=[]
    raw_audio=rec.tl.get("audio",{}).get("file")
    if raw_audio:
        raw_audio=Path(raw_audio)
        if not raw_audio.is_absolute():raw_audio=rec.dir/raw_audio
    def worker(path,at,label,source):
        if path:
            length=duration(path)
            events.append(dict(source=source,file=str(Path(path).resolve()),source_start=0,source_end=length,start=at,gain=1,caption=label))
            return length
        return 6.656 if source=="worker1" else 6.912
    first_read=_live_segments(rec,"b2")
    if cut=="teaser":
        # Keep the complete worker line under the intro, then the entire
        # read-back in the clear; neither voice is shortened or accelerated.
        length=worker(clip1,0,"Worker: Batch 14, Oven 2, 180 degrees, 3 rejects.","worker1")
        at=length+.12
        for a,b in first_read:
            if raw_audio:
                events.append(dict(source="live",file=str(raw_audio),source_start=a,source_end=b,start=at,gain=1,caption="Batch 14, Oven 2, 180 degrees, 3 rejects. Is that right?"))
                at+=b-a+.08
    else:
        a0=live["start"]
        length=worker(clip1,a0,"Worker: Batch 14, Oven 2, 180 degrees, 3 rejects.","worker1")
        at=a0+length+.12
        for a,b in first_read:
            if raw_audio:
                events.append(dict(source="live",file=str(raw_audio),source_start=a,source_end=b,start=at,gain=1,caption="Gawah: Batch 14, Oven 2, 180 degrees, 3 rejects. Is that right?"))
                at+=b-a+.08
    if cut in ("main","backup"):
        witness=next(b for b in plan if b["id"]=="witness")
        at=witness["start"]
        length=worker(clip2,at,"Worker: Batch 25, Oven 2, 210 degrees, 2 rejects.","worker2")
        at+=length+.1
        for a,b in _live_segments(rec,"b3"):
            if raw_audio:
                events.append(dict(source="live",file=str(raw_audio),source_start=a,source_end=b,start=at,gain=1,caption="Gawah: Batch 25, Oven 2, 210 degrees, 2 rejects. Is that right?"))
                at+=b-a+.08
    return events


def captions(rec,cut,voice_manifest,events):
    records=[]
    raw=voice_manifest.get("cuts",{}).get("main" if cut=="backup" else cut,[])
    for line in raw:
        end=line["start"]+line.get("duration",3)
        records += [dict(c, role="narration") for c in caption_chunks(line.get("display_text",line["text"]),line["start"],max(line["start"]+2,end))]
    # Hindi captions take priority while a worker or Gawah is speaking. For
    # overlap beats keep narrator meaning available in the prominent beat label.
    groups=[]
    for event in events:
        end=event["start"]+event["source_end"]-event["source_start"]
        if groups and groups[-1]["text"]==event["caption"] and event["start"]-groups[-1]["end"]<.5:
            groups[-1]["end"]=end
        else:groups.append(dict(text=event["caption"],start=event["start"],end=end))
    for group in groups:
        records += [dict(c, role="original") for c in caption_chunks(group["text"],group["start"],max(group["start"]+2,group["end"]),max_chars=92)]
    return records


def compose_narrated(run,out,style="A-paper",cut="main",tamper_run=None,voice_manifest=None,clip1=None,clip2=None,sample=None):
    rec=Rec(run);tamper=Rec(tamper_run) if tamper_run else None
    beats=edit_plan(cut);segments=source_plan(rec,tamper,cut)
    manifest=json.loads(Path(voice_manifest).read_text(encoding="utf-8")) if voice_manifest else {}
    events=audio_conform(rec,cut,clip1,clip2)
    caps=captions(rec,cut,manifest,events)
    W,H=(1080,1920) if cut=="teaser" else (1920,1080)
    total=beats[-1]["end"]
    path=Path(out);path.parent.mkdir(parents=True,exist_ok=True)
    edit=dict(duration=total,width=W,height=H,fps=FPS,style=style,cut=cut,
              source_base=rec.tl.get("base"),beats=beats,segments=segments,audio_events=events,captions=caps)
    path.with_suffix(".edit.json").write_text(json.dumps(edit,indent=2),encoding="utf-8")
    def cap_at(t):
        hit=[c for c in caps if c["start"]<=t<c["end"]]
        original=[c["text"] for c in hit if c["role"]=="original"]
        narrator=[c["text"] for c in hit if c["role"]=="narration"]
        return ((original[-1],narrator[-1] if narrator else "") if original else (narrator[-1] if narrator else "",""))
    # A sample is a reviewable still at an actual cut time, not a final render.
    if sample is not None:
        t=float(sample);seg=next(s for s in segments if s["start"]<=t<s["end"])
        beat=next(b for b in beats if b["start"]<=t<b["end"])
        source=tamper if seg["local"] else rec
        s2=dict(seg);ratio=(t-seg["start"])/(seg["end"]-seg["start"])
        s2["source_start"]+=ratio*(seg["source_end"]-seg["source_start"])
        s2["end"]=s2["start"]+.04;s2["freeze"]=True
        reader=Frames(source,seg["pane"],s2)
        try:
            picture=reader.next()
            bottom,top=cap_at(t)
            frame(style,beat,t,{seg["pane"]:picture},width=W,height=H,caption=bottom,secondary=top,focuses={seg["pane"]:seg["focus"]},phase=seg["phase"],total_duration=total).save(path)
        finally:reader.close()
        return edit
    log=path.with_suffix(".ffmpeg.log")
    with log.open("w",encoding="utf-8") as errors:
        # JPEG frames preserve full chroma for UI text and avoid pushing six
        # megabytes per frame through Windows anonymous pipes.
        cmd=[FFMPEG,"-y","-hide_banner","-loglevel","warning","-f","image2pipe","-vcodec","mjpeg","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-threads","4","-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-movflags","+faststart",str(path)]
        writer=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=errors)
        readers={};previous=None
        try:
            for fi in range(round(total*FPS)):
                t=fi/FPS
                seg=next(s for s in segments if s["start"]<=t<s["end"])
                beat=next(b for b in beats if b["start"]<=t<b["end"])
                if seg is not previous:
                    for reader in readers.values():reader.close()
                    readers={};previous=seg
                    if seg["phase"]!="graphics":
                        source=tamper if seg["local"] else rec
                        panes=[seg["pane"]]
                        if style=="D-grid" and cut!="teaser":panes=list(source.tl["videos"])
                        readers={pane:Frames(source,pane,seg) for pane in panes}
                    print(f"{style} {cut} {t:.2f}s {seg['beat']} / {seg['phase']}",flush=True)
                sources={k:reader.next() for k,reader in readers.items()}
                bottom,top=cap_at(t)
                picture=frame(style,beat,t,sources,width=W,height=H,caption=bottom,secondary=top,focuses={seg["pane"]:seg["focus"]},phase=seg["phase"],total_duration=total)
                buf=io.BytesIO()
                picture.save(buf,format="JPEG",quality=95,subsampling=0)
                writer.stdin.write(buf.getvalue())
        except BaseException:
            writer.stdin.close();writer.terminate();writer.wait();raise
        finally:
            for reader in readers.values():reader.close()
        writer.stdin.close()
        code=writer.wait()
    if code:raise RuntimeError(f"ffmpeg encoder failed: see {log}")
    print(f"wrote {path} ({total}s, {W}x{H}, {style})",flush=True)
    return edit


def main():
    ap=argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    ap.add_argument("--tamper-run")
    ap.add_argument("--style",choices=PRESETS,default="A-paper")
    ap.add_argument("--cut",choices=("main","short","teaser","backup"),default="main")
    ap.add_argument("--voice-manifest")
    ap.add_argument("--clip1");ap.add_argument("--clip2")
    ap.add_argument("--out",required=True)
    ap.add_argument("--sample",type=float,help="write a still at this edit time, for inspection")
    args=ap.parse_args()
    compose_narrated(args.run,args.out,args.style,args.cut,args.tamper_run,args.voice_manifest,args.clip1,args.clip2,args.sample)


if __name__=="__main__":main()
