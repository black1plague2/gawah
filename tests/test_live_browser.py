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


def test_operator_displays_exact_live_readback_and_sends_confirmation_taps():
    run_js(r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const elements = new Map();
class Element {
  constructor(tag = 'div') { this.tagName = tag; this.hidden = false; this.disabled = false; this.dataset = {}; this.children = []; this.handlers = {}; this.classList = {toggle(){}}; }
  set id(value) { this._id = value; elements.set(value, this); } get id() { return this._id; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(name, handler) { this.handlers[name] = handler; }
  setAttribute() {} remove() {} scrollIntoView() {} focus() {}
  querySelector() { return null; } querySelectorAll() { return []; }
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
  createWitness:()=>new Proxy({}, {get:()=>noop}),
  sketchBox:noop, sketchCircle:noop, sketchLoop:()=>({remove:noop}), sketchSwash:()=>({remove:noop}),
  sketchStrike:()=>({remove:noop}), sketchTick:noop, sketchArrow:noop,
  drawOn:()=>Promise.resolve(), icon:()=>new Element('svg'), reducedMotion:()=>true,
};
let source = fs.readFileSync('web/station/station.js','utf8').replace(/import\s+[\s\S]*?\s+from\s+['"][^'"]+['"];\s*/g, '');
vm.runInNewContext(source, ctx);
await new Promise(setImmediate); await new Promise(setImmediate);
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
