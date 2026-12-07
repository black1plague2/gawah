"""Run the audio interface against browser fakes, without a mic or network."""
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is required for browser audio checks")


def run_js(source):
    result = subprocess.run(
        [NODE, "--input-type=module"], input=source, text=True,
        cwd=ROOT, capture_output=True, timeout=10, encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("rate", [16000, 44100, 48000])
def test_capture_resamples_one_second_into_fifty_pcm_frames(rate):
    run_js("""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const frames = [];
let Processor;
class Base { constructor() { this.port = {postMessage: (data) => frames.push(data)}; } }
vm.runInNewContext(fs.readFileSync('web/station/pcm-worklet.js', 'utf8'), {
  AudioWorkletProcessor: Base, sampleRate: RATE, ArrayBuffer, DataView,
  registerProcessor: (name, value) => { assert.equal(name, 'gawah-pcm'); Processor = value; },
});
const processor = new Processor();
processor.port.onmessage({data: 'start'});
// Noninteger resampling ratios must preserve state across render quanta.
for (let offset = 0; offset < RATE; offset += 128) {
  processor.process([[new Float32Array(Math.min(128, RATE - offset)).fill(0.5)]]);
}
processor.port.onmessage({data: 'stop'});
assert.equal(frames.length, 51);
assert.equal(frames.pop().stopped, true);
for (const frame of frames) {
  assert.equal(frame.byteLength, 640);
  const view = new DataView(frame);
  for (let i = 0; i < 320; i++) assert.equal(view.getInt16(i * 2, true), 16384);
}
// Idle input is ignored and a new press has no samples left from the old one.
frames.length = 0;
processor.process([[new Float32Array(128).fill(-1)]]);
assert.equal(frames.length, 0);
processor.port.onmessage({data: 'start'});
processor.process([[new Float32Array(128).fill(-1)]]);
processor.port.onmessage({data: 'stop'});
assert.equal(new DataView(frames[0]).getInt16(0, true), -32768);
""".replace("RATE", str(rate)))


BROWSER = """
import assert from 'node:assert/strict';
import {createLive} from './web/station/live.js';
const sockets = [], sources = [], messages = [], fallbacks = [];
let tracksStopped = 0;
globalThis.location = {href: 'https://gawah.test/operator', protocol: 'https:'};
class Socket {
  static OPEN = 1;
  constructor(url) { this.url = url; this.sent = []; this.readyState = 0; this.bufferedAmount = 0; sockets.push(this); queueMicrotask(() => {this.readyState = 1; this.onopen?.();}); }
  send(value) { this.sent.push(value instanceof ArrayBuffer ? value : JSON.parse(value)); }
  close() { this.readyState = 3; this.onclose?.(); }
}
globalThis.WebSocket = Socket;
class Context {
  constructor() { this.currentTime = 1; this.destination = {}; this.audioWorklet = {addModule: async () => {}}; }
  async resume() {}
  async close() {}
  createGain() { return {gain: {}, connect() {return this;}, disconnect() {}}; }
  createMediaStreamSource() { return {connect() {}, disconnect() {}}; }
  createBuffer(channels, length, rate) { const data = new Float32Array(length); return {duration: length / rate, getChannelData: () => data}; }
  createBufferSource() { const source = {connect() {}, disconnect() {}, start(time) {this.at = time;}, stop() {this.stopped = true;}}; sources.push(source); return source; }
}
globalThis.AudioContext = Context;
globalThis.AudioWorkletNode = class {
  constructor() { this.port = {postMessage: (command) => {
    if (command === 'start') queueMicrotask(() => this.port.onmessage({data: new Int16Array(320).fill(1000).buffer}));
    if (command === 'stop') queueMicrotask(() => this.port.onmessage({data: {stopped: true}}));
  }}; }
  connect() { return this; }
  disconnect() {}
};
Object.defineProperty(globalThis, 'navigator', {value: {mediaDevices: {getUserMedia: async () => ({getTracks: () => [{stop() {tracksStopped++;}}]})}}, configurable: true});
const live = createLive({station: 'oven', language: 'hi', onMessage: (m) => messages.push(m), onFallback: (m) => fallbacks.push(m)});
const tick = () => new Promise((r) => setImmediate(r));
"""


def test_hold_streams_then_half_second_silence_and_playback_interrupts():
    run_js(BROWSER + """
const hold = live.listen();
await tick();
const socket = sockets[0];
assert.equal(socket.url.protocol, 'wss:');
assert.equal(socket.url.searchParams.get('station'), 'oven');
assert.equal(socket.sent[0].type, 'activity_start');
assert.equal(new Int16Array(socket.sent[1])[0], 1000);
hold.stop();
await hold.done;
assert.equal(socket.sent.at(-1).type, 'activity_end');
const tail = socket.sent.slice(2, -1);
assert.equal(tail.length, 25);
assert.equal(tail.reduce((n, frame) => n + frame.byteLength, 0), 16000);
assert.ok(tail.every((frame) => new Uint8Array(frame).every((sample) => sample === 0)));
assert.equal(tracksStopped, 1);
socket.onmessage({data: new Int16Array(2400).fill(16384).buffer});
socket.onmessage({data: new Int16Array(2400).fill(16384).buffer});
assert.equal(sources[0].buffer.duration, 0.1);
assert.equal(sources[0].buffer.getChannelData(0)[0], 0.5);
assert.equal(sources[1].at, 1.1);
socket.onmessage({data: JSON.stringify({type: 'interrupted'})});
assert.ok(sources.every((source) => source.stopped));
assert.equal(messages.at(-1).type, 'interrupted');
await live.text('haan');
assert.deepEqual(socket.sent.at(-1), {type: 'text', text: 'haan'});
socket.onmessage({data: JSON.stringify({type: 'saved', row: {batch_no: 1}})});
assert.equal(messages.at(-1).row.batch_no, 1);
live.close();
assert.equal(socket.sent.at(-1).type, 'end');
assert.equal(fallbacks.length, 0);
""")


def test_socket_error_returns_to_fallback_and_closes_audio():
    run_js(BROWSER + """
await live.text('batch 1');
sockets[0].onmessage({data: new Int16Array(2400).buffer});
sockets[0].onerror();
assert.equal(fallbacks.length, 1);
assert.match(fallbacks[0], /Browser speech/);
assert.equal(sockets[0].readyState, 3);
assert.ok(sources.every((source) => source.stopped));
""")


def test_response_timeout_returns_to_fallback():
    run_js(BROWSER + """
const realTimer = globalThis.setTimeout;
let timeout;
globalThis.setTimeout = (fn, ms) => ms === 45000 ? (timeout = fn, 0) : realTimer(fn, ms);
await live.text('batch 1');
assert.equal(typeof timeout, 'function');
timeout();
assert.equal(fallbacks.length, 1);
assert.match(fallbacks[0], /timed out/);
assert.equal(sockets[0].readyState, 3);
""")


def test_cancel_during_microphone_permission_stops_late_stream():
    run_js(BROWSER + """
let grant;
navigator.mediaDevices.getUserMedia = () => new Promise((r) => {grant = r;});
const hold = live.listen();
await tick();
hold.abort();
grant({getTracks: () => [{stop() {tracksStopped++;}}]});
await tick();
await hold.done;
assert.equal(tracksStopped, 1);
assert.ok(sockets[0].sent.every((message) => message.type !== 'activity_start'));
assert.equal(fallbacks.length, 0);
""")


STATION = r"""
import fs from 'node:fs';
import vm from 'node:vm';
const elements = new Map();
class Element {
  constructor(tag = 'div') { this.tagName = tag; this.hidden = false; this.disabled = false; this.dataset = {}; this.children = []; this.handlers = {}; this.classList = {toggle(){}, add(){}}; this.open = false; }
  set id(value) { this._id = value; elements.set(value, this); } get id() { return this._id; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(name, handler) { this.handlers[name] = handler; }
  setAttribute() {} remove() {} scrollIntoView() {} focus() {}
  querySelector(selector) {
    if (selector === '.dialog-close') return this.closeButton ??= new Element('button');
    return null;
  }
  querySelectorAll() { return []; }
  showModal() { this.open = true; }
  close() { if (this.open) { this.open = false; this.handlers.close?.(); } }
  click() { this.handlers.click?.({preventDefault(){}}); }
}
const get = (id) => { if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id); };
const station = {id:'oven-line', name:'Oven Line', operator:'A', machines:[{name:'Oven 2', number:2}],
  limits:{temperature_c:{min:170,max:190}, rejects:{max:5}}};
const prompts = {saved:{roman:'Saved'}, no_speech:{roman:'Try again'}};
const language = {code:'hi', locale:'hi-IN', name:'हिन्दी', name_en:'Hindi', status:'ready', prompts,
  labels:{mic:'Bolo', mic_unavailable:'Type', yes:'Haan', no:'Nahi', example:'Example', temp_limit:'{min}', rejects_limit:'{max}'}, samples:[]};
const config = {station, stations:[station], languages:[language], engines:{live:{configured:true}}, samples:[]};
const sent = []; let callbacks;
const fakeLive = {close(){}, text:async (value) => sent.push(value), listen(){}};
const noop = () => {};
const ctx = {
  URLSearchParams, setTimeout, clearTimeout, setInterval, clearInterval, performance,
  document:{getElementById:get, createElement:(tag)=>new Element(tag), body:new Element('body'), fonts:{ready:Promise.resolve()}, activeElement:null},
  window:{addEventListener:noop}, location:{search:''}, localStorage:{getItem:()=>null,setItem:noop},
  matchMedia:()=>({matches:false}), ResizeObserver:class {observe(){}},
  fetch:async()=>({ok:true,json:async()=>config}),
  speech:{stopSpeaking:noop,canListen:()=>true}, createLive:(options)=>(callbacks=options,fakeLive), canCapture:()=>true,
  createWitness:()=>({reset:noop,refresh:noop,blocking:()=>false,fields:()=>({})}),
  createCamera:()=>({refresh:noop,close:noop,onDraft:noop}),
  createOffline:async()=>({submit:async()=>({sent:true})}), createManual:()=>({open:noop,close:noop,isOpen:()=>false}),
  productionRegister:()=>({fields:[]}), summarise:()=>'',
  sketchBox:noop, sketchCircle:noop, sketchLoop:()=>({remove:noop}), sketchSwash:()=>({remove:noop}),
  sketchStrike:()=>({remove:noop}), sketchTick:noop, sketchArrow:noop,
  drawOn:()=>Promise.resolve(), icon:()=>new Element('svg'), reducedMotion:()=>true,
};
let source = fs.readFileSync('web/station/station.js','utf8').replace(/import\s+[\s\S]*?\s+from\s+['"][^'"]+['"];\s*/g, '');
"""


def test_operator_displays_exact_live_readback_and_sends_confirmation_taps():
    run_js(BROWSER + STATION + r"""
vm.runInNewContext(source, ctx);
await tick(); await tick();
const draft = {type:'draft', draft_id:'d1', status:'complete', fields:{batch_no:14,machine:'Oven 2',temperature_c:180,rejects:3},
  problems:[],flags:{temp_out_of_limit:false,rejects_over_limit:false}, say:{text:'बैच चौदह, ओवन दो। सही है?',roman:'different transliteration',hi:'बैच चौदह, ओवन दो। सही है?'}};
callbacks.onMessage(draft);
assert.equal(get('prompt').textContent, draft.say.text);
assert.equal(get('yesno').hidden, false);
assert.equal(get('val-batch_no').textContent, '14');
get('yes').click(); await new Promise(setImmediate);
get('no').click(); await new Promise(setImmediate);
assert.deepEqual(sent, ['Haan','Nahi']);
callbacks.onFallback('Live disconnected');
assert.equal(get('error').textContent, 'Live disconnected');
assert.equal(get('error').hidden, false);
assert.equal(get('typed').disabled, false);
""")


def test_sample_and_live_playback_are_mutually_exclusive():
    run_js(BROWSER + STATION + """
const clips = [];
ctx.createLive = createLive;
let speaking = false;
ctx.speech.stopSpeaking = () => { speaking = false; };
ctx.Audio = class {
  constructor() { this.handlers = {}; clips.push(this); }
  addEventListener(name, fn) { this.handlers[name] = fn; }
  play() { this.playing = true; return Promise.resolve(); }
  pause() { this.playing = false; }
};
config.samples = [{label:'Sample', when:'idle', text:'Batch', audio_url:'/sample.m4a'}];
vm.runInNewContext(source, ctx);
await tick(); await tick();
// Open Live using the operator's typed input, then start a sample.
get('typed').value = 'batch';
get('typed-form').handlers.submit({preventDefault(){}});
await tick(); await tick();
const socket = sockets[0];
socket.onmessage({data: new Int16Array(2400).buffer});
get('samples').children[0].click();
assert.ok(sources.every((s) => s.stopped), 'sample must flush Live');
assert.equal(clips[0].playing, true);
speaking = true;
socket.onmessage({data: new Int16Array(2400).buffer});
assert.equal(clips[0].playing, false, 'Live must stop sample');
assert.equal(speaking, false, 'Live must stop browser speech');
assert.ok(!sources.at(-1).stopped);
// Closing through the engine releases response timers and sample promises.
get('engine-select').value = 'browser';
get('engine-select').handlers.change();
await tick();
""")


@pytest.mark.parametrize("rate", [44100, 48000])
@pytest.mark.parametrize("seconds, count", [(1, 50), (0.021, 2)])
def test_sample_streams_mono_pcm_frames_at_input_clock(rate, seconds, count):
    run_js(BROWSER + """
const pending = [];
const realTimer = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms) => ms === 20 ? (pending.push(fn), 0) : realTimer(fn, ms);
let fetched;
globalThis.fetch = async (url) => { fetched = url; return {ok:true, arrayBuffer:async()=>new ArrayBuffer(8)}; };
Context.prototype.decodeAudioData = async () => ({
  sampleRate: RATE, length: Math.ceil(RATE * SECONDS), numberOfChannels: 2,
  getChannelData: (channel) => new Float32Array(Math.ceil(RATE * SECONDS)).fill(channel ? 0 : 1),
});
const done = live.speakClip('/sample.m4a');
await tick();
assert.equal(fetched, '/sample.m4a');
const socket = sockets[0];
assert.equal(socket.sent[0].type, 'activity_start');
// Each frame must wait for its 20 ms clock before another is sent.
assert.equal(socket.sent.length, 2);
for (let frame = 0; frame < COUNT + 25; frame++) {
  assert.equal(socket.sent.length, frame + 2);
  assert.equal(pending.length, 1);
  pending.shift()();
  await tick();
}
await done;
assert.equal(socket.sent.at(-1).type, 'activity_end');
const frames = socket.sent.slice(1, -1);
assert.equal(frames.length, COUNT + 25);
assert.ok(frames.every((f) => f.byteLength === 640));
const first = new DataView(frames[0]);
for (let i=0; i<320; i++) assert.equal(first.getInt16(i*2, true), 16384);
if (COUNT === 2) {
  const last = new Int16Array(frames[1]);
  assert.ok(last.slice(0,16).every((s) => s === 16384));
  assert.ok(last.slice(16).every((s) => s === 0));
}
assert.ok(frames.slice(COUNT).every((f) => new Uint8Array(f).every((s) => s === 0)));
assert.equal(fallbacks.length, 0);
live.close();
""".replace("RATE", str(rate)).replace("SECONDS", str(seconds)).replace("COUNT", str(count)))


@pytest.mark.parametrize("decode_ok", [True, False])
def test_operator_sample_sends_audio_or_falls_back_to_text(decode_ok):
    run_js(BROWSER + STATION + """
ctx.createLive = createLive;
const realTimer = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms) => ms === 20 ? realTimer(fn, 0) : realTimer(fn, ms);
ctx.Audio = class {
  constructor() { this.handlers = {}; }
  addEventListener(name, fn) { this.handlers[name] = fn; }
  play() { queueMicrotask(() => this.handlers.ended()); return Promise.resolve(); }
  pause() {}
};
let fetched = false;
globalThis.fetch = async () => { fetched = true; return {ok:true,arrayBuffer:async()=>new ArrayBuffer(8)}; };
Context.prototype.decodeAudioData = async () => {
  if (!DECODE_OK) throw new Error('unsupported codec');
  return {sampleRate:48000,length:960,numberOfChannels:1,getChannelData:()=>new Float32Array(960).fill(0.5)};
};
config.samples = [{label:'Sample',when:'idle',text:'Batch',audio_url:'/sample.m4a'}];
vm.runInNewContext(source, ctx);
await tick(); await tick();
get('samples').children[0].click();
// Wait for the public controls to unlock after playback, words and streaming.
for (let n=0; n<500 && get('samples').children[0].disabled; n++) await new Promise((r)=>realTimer(r,2));
assert.equal(get('samples').children[0].disabled, false);
assert.equal(fetched, true);
const socket = sockets[0];
if (DECODE_OK) {
  assert.equal(socket.sent[0].type, 'activity_start');
  assert.equal(socket.sent.filter((m)=>m instanceof ArrayBuffer).length, 26);
  assert.equal(socket.sent.at(-1).type, 'activity_end');
  assert.equal(socket.sent.filter((m)=>m.type==='text').length, 0);
} else {
  assert.equal(socket.sent.length, 1);
  assert.deepEqual(socket.sent[0], {type:'text',text:'Batch'});
}
assert.equal(get('engine-select').value, 'live');
assert.ok(get('transcript').children.some((c)=>c.textContent==='Batch'));
get('engine-select').value = 'browser'; get('engine-select').handlers.change();
""".replace("DECODE_OK", str(decode_ok).lower()))


def test_invalid_witness_is_nonfatal_and_other_errors_remain_fatal():
    run_js(BROWSER + """
await live.text('batch 1');
live.witness('photo-id');
const socket = sockets[0];
socket.onmessage({data:JSON.stringify({type:'error',error:'invalid_witness',message:'invalid'})});
assert.equal(fallbacks.length,0);
assert.equal(socket.readyState,WebSocket.OPEN);
assert.equal(messages.at(-1).error,'invalid_witness');
await live.text('batch 2');
assert.deepEqual(socket.sent.at(-1),{type:'text',text:'batch 2'});
socket.onmessage({data:JSON.stringify({type:'error',error:'other',message:'failed'})});
assert.equal(fallbacks.length,1);
assert.equal(socket.readyState,3);
""")


@pytest.mark.parametrize("ending", ["saved", "discarded", "invalid_witness", "none"])
def test_witness_is_resent_on_connection_until_cleared(ending):
    run_js(BROWSER + """
live.witness('photo-1');
await live.text('batch 1');
assert.deepEqual(sockets[0].sent[0],{type:'witness',witness_id:'photo-1'});
live.witness('photo-2');
assert.deepEqual(sockets[0].sent.at(-1),{type:'witness',witness_id:'photo-2'});
live.close();
await live.text('batch 2');
assert.deepEqual(sockets[1].sent[0],{type:'witness',witness_id:'photo-2'});
const ending = ENDING;
if (ending === 'saved') sockets[1].onmessage({data:JSON.stringify({type:'saved',row:{}})});
if (ending === 'discarded') sockets[1].onmessage({data:JSON.stringify({type:'tool',result:{status:'discarded'}})});
if (ending === 'invalid_witness') sockets[1].onmessage({data:JSON.stringify({type:'error',error:'invalid_witness'})});
live.close();
await live.text('batch 3');
assert.equal(sockets[2].sent[0].type,ending === 'none' ? 'witness' : 'text');
if (ending === 'none') assert.equal(sockets[2].sent[0].witness_id,'photo-2');
assert.equal(fallbacks.length,0);
live.close();
""".replace('ENDING', repr(ending)))


def test_operator_rejected_photo_clears_attachment_and_keeps_live():
    run_js(BROWSER + STATION + """
let resets = 0;
ctx.createWitness = () => ({reset(){resets++;},refresh(){},blocking(){return false;},fields(){return {};}});
vm.runInNewContext(source, ctx);
await tick(); await tick();
const before = resets;
callbacks.onMessage({type:'error',error:'invalid_witness'});
assert.equal(resets,before+1);
assert.equal(get('witness-message').hidden,false);
assert.equal(get('witness-message').textContent,'This photo was already used or has expired. Take a new photo.');
assert.equal(get('engine-select').value,'live');
assert.equal(get('error').hidden,true);
get('yes').click(); await tick();
assert.deepEqual(sent,['Haan']);
""")


def test_stopping_browser_speech_cancels_pending_voice_loading():
    run_js("""
import assert from 'node:assert/strict';
let voiceReady, spoken = [];
const synth = {
  getVoices: () => voiceReady ? [{lang:'hi-IN'}] : [],
  addEventListener: (_, handler) => { globalThis.onVoices = handler; },
  cancel() {}, speak: (utterance) => spoken.push(utterance),
};
globalThis.window = {speechSynthesis:synth};
globalThis.speechSynthesis = synth;
globalThis.SpeechSynthesisUtterance = class { constructor(text) {this.text=text;} };
const speech = await import('./web/station/speech.js');
const pending = speech.speak('Warning','hi-IN');
speech.stopSpeaking();
voiceReady = true;
onVoices();
assert.equal(await pending,false);
assert.equal(spoken.length,0);
""")


def test_operator_retains_photo_after_socket_drop_and_reattaches_on_live_reselection():
    run_js(BROWSER + STATION + """
ctx.createLive = createLive;
let attached = null, options;
ctx.createWitness = (value) => {
  options = value;
  return {reset(){attached=null;}, refresh(){}, blocking(){return false;}, fields(){return attached ? {witness_id:attached} : {};}};
};
vm.runInNewContext(source, ctx);
await tick(); await tick();
get('typed').value='batch';
get('typed-form').handlers.submit({preventDefault(){}});
await tick(); await tick();
attached='photo-1'; options.onUploaded({witness_id:attached});
assert.deepEqual(sockets[0].sent.at(-1),{type:'witness',witness_id:'photo-1'});
sockets[0].close();
assert.equal(get('engine-select').value,'browser');
assert.equal(attached,'photo-1');
get('engine-select').value='live'; get('engine-select').handlers.change();
assert.equal(attached,'photo-1');
get('typed').value='new draft';
get('typed-form').handlers.submit({preventDefault(){}});
await tick(); await tick();
assert.deepEqual(sockets[1].sent[0],{type:'witness',witness_id:'photo-1'});
assert.deepEqual(sockets[1].sent[1],{type:'text',text:'new draft'});
get('engine-select').value='browser'; get('engine-select').handlers.change();
""")


def test_invalid_frame_is_nonfatal():
    run_js(BROWSER + """
await live.text('batch 1');
const socket = sockets[0];
socket.onmessage({data:JSON.stringify({type:'error',error:'invalid_frame',message:'bad frame'})});
assert.equal(fallbacks.length,0);
assert.equal(socket.readyState,WebSocket.OPEN);
assert.equal(messages.at(-1).error,'invalid_frame');
""")


def test_dial_photo_is_allowed_before_speaking_in_live_but_not_in_browser_mode():
    run_js(BROWSER + STATION + """
let options;
ctx.createWitness = (value) => {
  options = value;
  return {reset(){}, refresh(){}, blocking(){return false;}, fields(){return {};}};
};
vm.runInNewContext(source, ctx);
await tick(); await tick();
assert.equal(get('engine-select').value,'live');
assert.equal(options.getContext().enabled,true);
assert.equal(options.getContext().spoken_c,undefined);
get('engine-select').value='browser'; get('engine-select').handlers.change();
assert.equal(options.getContext().enabled,false);
""")


def test_haan_waits_for_the_dial_check_in_live_mode_only():
    run_js(BROWSER + STATION + """
let waiting = true;
ctx.createWitness = () => ({reset(){}, refresh(){}, blocking(){return waiting;}, fields(){return {};}});
vm.runInNewContext(source, ctx);
await tick(); await tick();
callbacks.onMessage({type:'draft',draft_id:'d1',status:'complete',fields:{temperature_c:180},
  say:{roman:'Batch 14, 180',hi:'x',text:'x'},flags:{}});
assert.equal(get('yes').disabled,true);
assert.equal(get('no').disabled,false);
waiting = false;
callbacks.onMessage({type:'draft',draft_id:'d1',status:'complete',fields:{temperature_c:180},
  say:{roman:'Batch 14, 180',hi:'x',text:'x'},flags:{}});
assert.equal(get('yes').disabled,false);
""")


def test_saved_and_discarded_records_end_the_in_flight_dial_check():
    run_js(BROWSER + STATION + """
const ended = [];
ctx.createWitness = () => ({reset(reason){ended.push(['reset',reason]);}, endRecord(reason){ended.push(['end',reason]);},
  refresh(){}, blocking(){return false;}, fields(){return {};}});
vm.runInNewContext(source, ctx);
await tick(); await tick();
callbacks.onMessage({type:'saved',row:{batch_no:14,machine:'Oven 2',temperature_c:180,rejects:3}});
assert.deepEqual(ended.find(e=>e[0]==='end'),['end','saved']);
ended.length = 0;
callbacks.onMessage({type:'tool',name:'confirm',result:{status:'discarded'}});
assert.ok(ended.some(e=>e[0]==='reset'));
""")


def test_downtime_readback_shows_yes_no_and_a_saved_confirmation():
    run_js(BROWSER + STATION + """
ctx.createWitness = () => ({reset(){}, endRecord(){}, refresh(){}, blocking(){return false;}, fields(){return {};}});
vm.runInNewContext(source, ctx);
await tick(); await tick();
const result = {status:'complete',draft_id:'dt1',fields:{machine:'Oven 1',minutes:20,reason_code:'breakdown'},
  say:{roman:'Oven 1, 20 minute, Breakdown. Sahi hai?',hi:'ओवन 1, 20 मिनट, Breakdown। सही है?',text:'ओवन 1, 20 मिनट, Breakdown। सही है?'}};
callbacks.onMessage({type:'tool',name:'log_downtime',result});
assert.equal(get('yesno').hidden,false);
assert.equal(get('prompt').hidden,false);
// the Live reply repeating the read-back must not show beside it
callbacks.onMessage({type:'transcript_out',text:'ओवन 1, 20 मिनट, Breakdown। सही है?',finished:true});
assert.equal(get('live-reply').hidden,true);
callbacks.onMessage({type:'tool',name:'save_record',result:{id:6,machine:'Oven 1',minutes:20,reason_code:'breakdown'}});
assert.equal(get('saved').hidden,false);
assert.equal(get('yesno').hidden,true);
assert.equal(get('saved-text').textContent,'Downtime saved · Oven 1, 20 min, breakdown');
assert.equal(get('last-saved').hidden,false);
assert.ok(/^Last saved: downtime · [0-9]{2}:[0-9]{2}$/.test(get('last-saved').textContent));
""")
