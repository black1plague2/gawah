"""Photo warning audio follows the operator's current speech engine."""
import json

import pytest

from test_live_browser import NODE, run_js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node is required for browser audio checks")


@pytest.mark.parametrize("engine", ["live", "browser"])
@pytest.mark.parametrize("status", ["mismatch", "unreadable"])
def test_witness_warning_is_visible_but_only_spoken_in_browser_mode(engine, status):
    run_js("""
import assert from 'node:assert/strict';
import {createWitness} from './web/station/witness.js';
const elements = new Map();
const get = (id) => {
  if (!elements.has(id)) elements.set(id, {
    hidden: true, style: {}, handlers: {}, files: [{}],
    addEventListener(name, handler) { this.handlers[name] = handler; },
  });
  return elements.get(id);
};
globalThis.document = {getElementById: get};
globalThis.FormData = class { append() {} };
const data = {witness_id: 'photo1', status: STATUS, unit: 'C',
  reading: STATUS === 'mismatch' ? 210 : null, legible: STATUS === 'mismatch'};
globalThis.fetch = async () => ({ok: true, json: async () => data});
const spoken = [], uploaded = [];
let upload;
const witness = createWitness({
  getContext: () => ({station_id: 'oven-line', spoken_c: 180, enabled: true, engine: ENGINE}),
  run: (fn) => {upload = fn();}, announce: (text) => spoken.push(text),
  onUploaded: (result) => uploaded.push(result),
});
get('dial-file').handlers.change();
await upload;
assert.equal(get('witness-message').hidden, false);
assert.match(get('witness-message').textContent, /Supervisor dekhega/);
assert.equal(spoken.length, ENGINE === 'live' ? 0 : 1);
if (spoken.length) assert.equal(spoken[0], get('witness-message').textContent);
assert.deepEqual(uploaded, [data]);
assert.deepEqual(witness.fields(), {witness_id: 'photo1'});
""".replace("ENGINE", json.dumps(engine)).replace("STATUS", json.dumps(status)))


@pytest.mark.parametrize("reason", ["saved", "discarded"])
def test_upload_in_flight_when_the_record_closes_is_dropped(reason):
    run_js("""
import assert from 'node:assert/strict';
import {createWitness} from './web/station/witness.js';
const elements = new Map();
const get = (id) => {
  if (!elements.has(id)) elements.set(id, {
    hidden: true, style: {}, handlers: {}, files: [{}],
    addEventListener(name, handler) { this.handlers[name] = handler; },
  });
  return elements.get(id);
};
globalThis.document = {getElementById: get};
globalThis.FormData = class { append() {} };
let release;
globalThis.fetch = () => new Promise((resolve) => {
  release = () => resolve({ok: true, json: async () => ({witness_id: 'late', status: 'match', unit: 'C', reading: 180, legible: true})});
});
const uploaded = [];
let upload;
const witness = createWitness({
  getContext: () => ({station_id: 'oven-line', spoken_c: 180, enabled: true, engine: 'live'}),
  run: (fn) => {upload = fn();}, onUploaded: (result) => uploaded.push(result),
});
get('dial-file').handlers.change();
witness.drop(REASON);   // the record was saved/discarded while the upload ran
release();
await upload;
assert.deepEqual(uploaded, []);
assert.deepEqual(witness.fields(), {});
assert.equal(get('witness-message').hidden, false);
assert.equal(get('witness-message').textContent, `Dial photo was not used: the record was already ${REASON}`);
""".replace("REASON", json.dumps(reason)))
