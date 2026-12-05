"""Dial view through browser fakes; no camera, network or model required."""
from test_live_browser import BROWSER, STATION, run_js


CAMERA = r"""
import assert from 'node:assert/strict';
import {createCamera} from './web/station/camera.js';
const elements = new Map(), frames = [], uploads = [], captures = [];
let stopped = 0, enabled = true, permission = null, endedHandlers = [], jpegBytes = 4;
class Element {
  constructor() { this.hidden = true; this.handlers = {}; this.style = {}; this.dataset = {}; this.videoWidth = 1920; this.videoHeight = 1080; }
  addEventListener(name, fn) {this.handlers[name] = fn;}
  setAttribute(name, value) {this[name] = value;}
  click() {return this.handlers.click?.();}
  play() {return Promise.resolve();} pause() {}
  getContext() {return {drawImage(){}};}
  toDataURL(type, quality) {captures.push([this.width,this.height,type,quality]);return 'data:image/jpeg;base64,' + (jpegBytes > 4 ? 'A'.repeat(Math.round(jpegBytes * (quality ?? 1))) : '/9g=');}
  toBlob(callback, type, quality) {captures.push([this.width,this.height,type,quality]); callback(new Blob(['still'], {type}));}
}
const get = (id) => {if (!elements.has(id)) elements.set(id,new Element());return elements.get(id);};
const docHandlers = {}, winHandlers = {};
globalThis.document = {hidden:false,getElementById:get,createElement:()=>new Element(),addEventListener:(n,f)=>{docHandlers[n]=f;}};
globalThis.addEventListener = (n,f)=>{winHandlers[n]=f;};
Object.defineProperty(globalThis,'navigator',{value:{mediaDevices:{getUserMedia:async (constraints)=>{
  permission = constraints;return {getTracks:()=>[{stop(){stopped++;},addEventListener(n,f){endedHandlers.push(f);}}]};
}}},configurable:true});
let clock = 0, nextId = 0;
const timers = new Map();
globalThis.setTimeout = (fn,ms) => {const id=++nextId;timers.set(id,{fn,at:clock+ms});return id;};
globalThis.clearTimeout = (id) => timers.delete(id);
globalThis.setInterval = (fn,ms) => {const id=++nextId;timers.set(id,{fn,at:clock+ms,interval:ms});return id;};
globalThis.clearInterval = clearTimeout;
const tick = () => new Promise(setImmediate);
async function advance(ms) {
  const end=clock+ms;
  while (true) {
    const next=[...timers].filter(([,t])=>t.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];
    if (!next) break;
    const [id,t]=next;clock=t.at;
    if(t.interval)t.at+=t.interval;else timers.delete(id);
    t.fn();await tick();
  }
  clock=end;
}
const camera = createCamera({getContext:()=>({enabled}),sendFrame:(data)=>frames.push(data),
  upload:async(file,options)=>{uploads.push({file,options});}});
"""


def test_preview_sends_one_scaled_frame_per_second_and_stops_on_close():
    run_js(CAMERA + r"""
camera.refresh();
assert.equal(get('show-dial').hidden,false);
await get('show-dial').click();
assert.deepEqual(permission,{audio:false,video:{facingMode:'environment'}});
assert.equal(get('dial-view').hidden,false);
await advance(999);assert.equal(frames.length,0);
await advance(1);assert.deepEqual(frames,['/9g=']);
assert.deepEqual(captures[0],[768,432,'image/jpeg',0.8]);
await advance(1000);assert.equal(frames.length,2);
get('show-dial').click();
assert.equal(stopped,1);assert.equal(get('dial-view').hidden,true);
assert.equal(get('dial-preview').srcObject,null);
await advance(5000);assert.equal(frames.length,2);
""")


def test_witness_upload_displays_and_attaches_still_but_drops_stale_result():
    run_js(CAMERA + r"""
import {createWitness} from './web/station/witness.js';
const attached=[], requests=[];let current=true,respond;
globalThis.fetch=async (url,options)=>{requests.push({url,options});return new Promise(r=>respond=r);};
const witness=createWitness({getContext:()=>({enabled:true,station_id:'oven-line',spoken_c:180,engine:'live'}),
  run:fn=>fn(),onUploaded:data=>attached.push(data.witness_id)});
const pending=witness.upload(new Blob(['jpeg'],{type:'image/jpeg'}),{isCurrent:()=>current});
assert.equal(requests[0].url,'/api/witness');
assert.equal(requests[0].options.body.get('spoken_c'),'180');
respond({ok:true,json:async()=>({witness_id:'p1',reading:190,legible:true,unit:'C',status:'mismatch'})});
await pending;
assert.deepEqual(attached,['p1']);
assert.match(get('witness-message').textContent,/190.*180/);
assert.equal(get('witness-message').style.color,'var(--danger)');
const late=witness.upload(new Blob(['jpeg'],{type:'image/jpeg'}),{isCurrent:()=>current});
current=false;
respond({ok:true,json:async()=>({witness_id:'p2',reading:180,legible:true,unit:'C',status:'match'})});
await late;
assert.deepEqual(attached,['p1']);
assert.deepEqual(witness.fields(),{});
""")


def test_one_full_quality_still_is_taken_early_for_each_record():
    run_js(CAMERA + r"""
await get('show-dial').click();
await advance(1499);assert.equal(uploads.length,0);
await advance(1);
assert.equal(uploads.length,1);
assert.equal(uploads[0].file.type,'image/jpeg');
assert.deepEqual(captures.find(c=>c[0]===1600),[1600,900,'image/jpeg',0.85]);
assert.equal(uploads[0].options.isCurrent(),true);
await advance(5000);assert.equal(uploads.length,1);
camera.recordEnded();
assert.equal(uploads[0].options.isCurrent(),false);
await advance(1500);
assert.equal(uploads.length,2);
assert.equal(uploads[1].options.isCurrent(),true);
camera.close();
assert.equal(uploads[1].options.isCurrent(),false);
camera.recordEnded();
await advance(5000);assert.equal(uploads.length,2);
""")


def test_still_is_not_taken_if_closed_before_the_delay():
    run_js(CAMERA + r"""
await get('show-dial').click();
await advance(1000);
get('show-dial').click();
await advance(5000);
assert.equal(uploads.length,0);
""")


def test_camera_closes_after_ninety_seconds_and_when_disabled():
    run_js(CAMERA + r"""
await get('show-dial').click();
await advance(90000);
assert.equal(stopped,1);assert.equal(get('dial-view').hidden,true);
const count=frames.length;await advance(2000);assert.equal(frames.length,count);
await get('show-dial').click();
enabled=false;camera.refresh();
assert.equal(stopped,2);assert.equal(get('show-dial').hidden,true);
""")


def test_permission_denied_and_late_grant_leave_no_stream_or_timer():
    run_js(CAMERA + r"""
navigator.mediaDevices.getUserMedia=async()=>{throw new Error('denied');};
await get('show-dial').click();
assert.equal(get('camera-message').hidden,false);
assert.match(get('camera-message').textContent,/Camera unavailable/);
assert.equal(get('dial-view').hidden,true);assert.equal(timers.size,0);
let grant;
navigator.mediaDevices.getUserMedia=()=>new Promise(r=>grant=r);
const pending=get('show-dial').click();
get('show-dial').click();
grant({getTracks:()=>[{stop(){stopped++;}}]});
await pending;
assert.equal(stopped,1);assert.equal(timers.size,0);
""")


def test_live_camera_frame_has_no_audio_activity_and_never_queues_old_images():
    run_js(BROWSER + r"""
live.frame('/9g=');
await tick();
assert.equal(sockets.length,1);
assert.equal(sockets[0].sent.length,0);
live.frame('/9g=');
assert.deepEqual(sockets[0].sent,[{type:'frame',jpeg_b64:'/9g='}]);
live.close();
assert.equal(fallbacks.length,0);
""")


WITNESS = r"""
import {createWitness} from './web/station/witness.js';
const requests=[], changes=[], attached=[];let respond,spoken=undefined;
globalThis.fetch=async (url,options)=>{requests.push({url,options});return new Promise(r=>respond=r);};
const witness=createWitness({getContext:()=>({enabled:true,station_id:'oven-line',spoken_c:spoken,engine:'live'}),
  run:fn=>fn(),onUploaded:d=>attached.push(d.witness_id),onChange:()=>changes.push(1),slowAfter:30});
const jpeg=()=>new Blob(['jpeg'],{type:'image/jpeg'});
const msg=()=>get('witness-message');
"""


def test_check_in_flight_shows_message_blocks_haan_then_frees_it_after_the_limit():
    run_js(CAMERA + WITNESS + r"""
const pending=witness.upload(jpeg());
assert.equal(requests[0].options.body.get('spoken_c'),null);
assert.match(msg().textContent,/^Gemini is reading the dial… usually 15–30 s\. You can keep talking\. \(0 s\)$/);
assert.equal(msg().dataset.tone,'wait');
assert.equal(witness.blocking(),true);
await advance(30);
assert.equal(witness.blocking(),false);
assert.equal(msg().textContent,'Dial check is slow; you can save without it');
respond({ok:true,json:async()=>({witness_id:'p1',reading:190,legible:true,unit:'C',status:'unreadable'})});
await pending;
assert.equal(witness.blocking(),false);
assert.deepEqual(attached,['p1']);
""")


def test_early_result_waits_for_the_spoken_value_and_then_compares():
    run_js(CAMERA + WITNESS + r"""
const pending=witness.upload(jpeg());
respond({ok:true,json:async()=>({witness_id:'p1',reading:190,legible:true,unit:'C',status:'unreadable'})});
await pending;
assert.equal(witness.blocking(),false);
assert.equal(msg().textContent,'Dial photo mil gaya.');
spoken=180;witness.refresh();
assert.match(msg().textContent,/190.*180/);
""")


def test_reset_and_failed_check_free_haan():
    run_js(CAMERA + WITNESS + r"""
witness.upload(jpeg()).catch(()=>{});
assert.equal(witness.blocking(),true);
witness.reset();
assert.equal(witness.blocking(),false);
const failing=witness.upload(jpeg());
assert.equal(witness.blocking(),true);
respond({ok:false,json:async()=>({message:'no'})});
await assert.rejects(failing);
assert.equal(witness.blocking(),false);
""")


def test_photo_finishing_after_save_is_dropped_and_never_attached():
    run_js(CAMERA + WITNESS + r"""
const pending=witness.upload(jpeg());
witness.endRecord('saved');
assert.equal(witness.blocking(),false);
assert.equal(msg().textContent,'Dial photo was not used: the record was already saved');
respond({ok:true,json:async()=>({witness_id:'late',reading:190,legible:true,unit:'C',status:'mismatch'})});
await pending;
assert.deepEqual(attached,[]);
assert.deepEqual(witness.fields(),{});
assert.equal(msg().textContent,'Dial photo was not used: the record was already saved');
witness.reset();
assert.deepEqual(witness.fields(),{});
""")


def test_photo_finishing_after_discard_is_dropped_and_never_attached():
    run_js(CAMERA + WITNESS + r"""
const pending=witness.upload(jpeg());
witness.reset('discarded');
assert.equal(msg().hidden,false);
assert.equal(msg().textContent,'Dial photo was not used: the record was already discarded');
respond({ok:true,json:async()=>({witness_id:'late',reading:190,legible:true,unit:'C',status:'mismatch'})});
await pending;
assert.deepEqual(attached,[]);
assert.deepEqual(witness.fields(),{});
assert.equal(msg().textContent,'Dial photo was not used: the record was already discarded');
""")


def test_camera_still_finishing_after_save_is_dropped():
    run_js(CAMERA + WITNESS + r"""
const cam=createCamera({getContext:()=>({enabled:true}),sendFrame(){},
  upload:(file,options)=>witness.upload(file,options)});
await get('show-dial').click();
await advance(1500);
assert.equal(requests.length,1);
witness.endRecord('saved');cam.close();
respond({ok:true,json:async()=>({witness_id:'late',reading:190,legible:true,unit:'C',status:'mismatch'})});
await tick();
assert.deepEqual(attached,[]);
assert.match(msg().textContent,/was already saved/);
""")


def test_missing_rear_camera_falls_back_to_any_camera():
    run_js(CAMERA + r"""
const asked=[];
navigator.mediaDevices.getUserMedia=async(c)=>{asked.push(c);
  if(c.video.facingMode){const e=new Error('x');e.name='OverconstrainedError';throw e;}
  return {getTracks:()=>[{stop(){stopped++;}}]};};
await get('show-dial').click();
assert.deepEqual(asked.map(c=>c.video),[{facingMode:'environment'},true]);
assert.equal(get('dial-view').hidden,false);assert.equal(get('camera-message').hidden,true);
""")


def test_camera_failures_say_what_to_do():
    run_js(CAMERA + r"""
for (const [name,pattern] of [['NotAllowedError',/blocked.*Allow camera access/],['NotFoundError',/No camera found/],
    ['NotReadableError',/busy in another app/]]) {
  navigator.mediaDevices.getUserMedia=async()=>{const e=new Error(name);e.name=name;throw e;};
  await get('show-dial').click();
  assert.match(get('camera-message').textContent,pattern);assert.equal(get('camera-message').hidden,false);
  assert.equal(get('show-dial').textContent,'Show dial');assert.equal(get('show-dial')['aria-expanded'],'false');
}
Object.defineProperty(globalThis,'navigator',{value:{},configurable:true});
await get('show-dial').click();
assert.match(get('camera-message').textContent,/secure page/);
""")


def test_hidden_page_and_pagehide_stop_the_camera_and_frames():
    run_js(CAMERA + r"""
await get('show-dial').click();
await advance(1000);assert.equal(frames.length,1);
document.hidden=true;docHandlers.visibilitychange();
assert.equal(stopped,1);assert.equal(get('dial-view').hidden,true);
assert.match(get('camera-message').textContent,/page was hidden/);
await advance(5000);assert.equal(frames.length,1);assert.equal(timers.size,0);
document.hidden=false;
await get('show-dial').click();
assert.equal(get('camera-message').hidden,true);
winHandlers.pagehide();
assert.equal(stopped,2);assert.equal(timers.size,0);
""")


def test_camera_taken_away_by_the_system_closes_the_view():
    run_js(CAMERA + r"""
await get('show-dial').click();
endedHandlers[0]();
assert.equal(get('dial-view').hidden,true);assert.match(get('camera-message').textContent,/camera stopped/);
""")


def test_oversize_frames_get_lower_quality_then_smaller_size_and_stay_under_the_cap():
    run_js(CAMERA + r"""
jpegBytes = 200 * 1024 * 4 / 3;  // 0.8 quality alone would be over the limit
await get('show-dial').click();
await advance(1000);
assert.equal(frames.length,1);
assert.ok(frames[0].length * 0.75 <= 150 * 1024);
assert.ok(captures.filter(c=>c[3]!==undefined&&c[3]<0.8).length>0);
jpegBytes = 10 * 1024 * 1024;  // hopeless: nothing is sent rather than something too large
frames.length=0;await advance(3000);assert.equal(frames.length,0);
""")


def test_still_shows_photo_taken_status_and_close_button_closes():
    run_js(CAMERA + r"""
await get('show-dial').click();
assert.match(get('dial-status').textContent,/Sending pictures to Gemini/);
await advance(1500);
assert.match(get('dial-status').textContent,/Photo taken/);
get('dial-close').click();
assert.equal(stopped,1);assert.equal(get('dial-view').hidden,true);assert.equal(get('camera-message').hidden,true);
""")


def test_save_closes_the_view_says_how_to_reopen_and_never_leaks_a_still_to_the_next_record():
    run_js(CAMERA + r"""
await get('show-dial').click();await advance(1500);
assert.equal(uploads.length,1);
camera.close();   // what the station does on save
assert.equal(uploads[0].options.isCurrent(),false);
assert.match(get('camera-message').textContent,/Tap Show dial for the next reading/);
assert.equal(get('dial-view').hidden,true);
camera.close();   // the later idle reset must not wipe the hint
assert.match(get('camera-message').textContent,/Tap Show dial/);
await get('show-dial').click();await advance(1500);
assert.equal(uploads.length,2);assert.equal(uploads[1].options.isCurrent(),true);
assert.equal(uploads[0].options.isCurrent(),false);
""")


def test_auto_close_explains_itself():
    run_js(CAMERA + r"""
await get('show-dial').click();await advance(90000);
assert.match(get('camera-message').textContent,/after 90 seconds/);
""")


def test_progress_line_counts_seconds_and_is_announced_once_by_the_status_box():
    run_js(CAMERA + WITNESS.replace("slowAfter:30", "slowAfter:60000") + r"""
const live=[];const box=msg();box.setAttribute=(k,v)=>live.push([k,v]);
const pending=witness.upload(jpeg());
assert.equal(box.dataset.tone,'wait');
assert.match(box.textContent,/Gemini is reading the dial… usually 15–30 s\. You can keep talking\. \(0 s\)/);
assert.deepEqual(live,[['aria-live','off']]);
await advance(2100);
assert.match(box.textContent,/\(2 s\)/);
assert.deepEqual(live,[['aria-live','off']]);
respond({ok:true,json:async()=>({witness_id:'p1',reading:180,legible:true,unit:'C',status:'match'})});
await pending;
assert.deepEqual(live.at(-1),['aria-live','polite']);
""")


def test_timeout_shows_take_the_photo_again():
    run_js(CAMERA + WITNESS.replace("slowAfter:30", "slowAfter:60000") + r"""
const pending=witness.upload(jpeg()).catch(e=>e);
respond({ok:false,status:504,json:async()=>({error:'vision_timeout',message:'x'})});
await pending;
assert.equal(msg().textContent,'Dial check timed out. Take the photo again.');
assert.equal(witness.blocking(),false);
""")
