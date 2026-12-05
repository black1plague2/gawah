"""Exercise Ask Gawah with browser fakes and no model or network."""
import pytest

from test_live_browser import NODE, run_js


pytestmark = pytest.mark.skipif(NODE is None, reason="Node is required for dashboard checks")


BROWSER = """
import assert from 'node:assert/strict';
class Element {
  constructor() { this.value = ''; this.textContent = ''; this.hidden = false; this.disabled = false; this.children = []; this.handlers = {}; }
  addEventListener(name, fn) { this.handlers[name] = fn; }
  setAttribute(name, value) { this[name] = value; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  focus() { this.focused = true; }
}
const elements = new Map();
const get = id => { if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id); };
const examples = [new Element(), new Element(), new Element()];
examples.forEach((e, i) => { e.textContent = ['Why did scrap go up this week?', 'Which machine lost the most time this week?', 'Which records need review today?'][i]; });
globalThis.document = {getElementById: get, querySelectorAll: () => examples, createElement: () => new Element()};
globalThis.location = {href: 'https://gawah.test/dashboard?station=moulding-line'};
const windowHandlers = {};
globalThis.window = {addEventListener: (name, fn) => { windowHandlers[name] = fn; }};
const requests = [];
let respond;
globalThis.fetch = (url, options) => { requests.push({url, options}); return new Promise(resolve => {respond = resolve;}); };
await import('./web/dashboard/analyst.js');
const tick = () => new Promise(resolve => setImmediate(resolve));
const submit = () => get('analyst-form').handlers.submit({preventDefault() {}});
"""


def test_question_renders_answer_and_figures_as_text_and_scopes_station():
    run_js(BROWSER + """
get('analyst-question').value = '  Which machine lost time?  ';
const done = submit();
assert.equal(get('analyst-submit').disabled, true);
assert.equal(requests.length, 1);
assert.equal(requests[0].url, '/api/analyst');
assert.deepEqual(JSON.parse(requests[0].options.body), {question: 'Which machine lost time?', station_id: 'moulding-line'});
assert.match(get('analyst-status').textContent, /Asking Gawah/);
respond({ok: true, json: async () => ({answer: '<script>unsafe</script>', figures: [{label: 'Machine 1 downtime', value: 25, period: '2026-12-04 to 2026-12-04 (IST)'}], tools_used: ['downtime_by']})});
await done;
assert.equal(get('analyst-answer').textContent, '<script>unsafe</script>');
assert.equal(get('analyst-result').hidden, false);
assert.equal(get('analyst-figures').children[0].textContent, 'Machine 1 downtime: 25 · 2026-12-04 to 2026-12-04 (IST)');
assert.equal(get('analyst-submit').disabled, false);
assert.equal(get('analyst-form')['aria-busy'], 'false');
""")


def test_examples_fill_question_and_invalid_or_duplicate_requests_are_blocked():
    run_js(BROWSER + """
examples[0].handlers.click();
assert.equal(get('analyst-question').value, examples[0].textContent);
assert.equal(get('analyst-question').focused, true);
get('analyst-question').value = '   ';
await submit();
assert.equal(requests.length, 0);
assert.match(get('analyst-status').textContent, /Enter/);
get('analyst-question').value = 'x'.repeat(301);
await submit();
assert.equal(requests.length, 0);
assert.match(get('analyst-status').textContent, /300/);
get('analyst-question').value = 'Rejects today?';
const done = submit();
await submit();
assert.equal(requests.length, 1);
respond({ok: true, json: async () => ({answer: "I don't have that data", figures: [], tools_used: []})});
await done;
assert.equal(get('analyst-figures-section').hidden, true);
""")


def test_unavailable_answer_is_plain_and_old_figures_are_cleared():
    run_js(BROWSER + """
get('analyst-question').value = 'Rejects today?';
get('analyst-figures').append(new Element());
const done = submit();
assert.equal(get('analyst-result').hidden, true);
assert.equal(get('analyst-figures').children.length, 0);
respond({ok: false, status: 503, json: async () => ({error: 'analyst_unavailable', message: 'Ask Gawah is unavailable. Try again later.'})});
await done;
assert.equal(get('analyst-status').textContent, 'Ask Gawah is unavailable. Try again later.');
assert.equal(get('analyst-result').hidden, true);
assert.equal(get('analyst-submit').disabled, false);
""")


def test_station_change_discards_inflight_reply_and_restores_controls():
    run_js(BROWSER + """
get('analyst-question').value = 'Rejects today?';
const done = submit();
location.href = 'https://gawah.test/dashboard?station=oven-line';
windowHandlers.popstate();
assert.equal(requests[0].options.signal.aborted, true);
assert.equal(get('analyst-submit').disabled, false);
respond({ok: true, json: async () => ({answer: 'Old station answer', figures: [], tools_used: []})});
await done;
assert.equal(get('analyst-result').hidden, true);
assert.notEqual(get('analyst-answer').textContent, 'Old station answer');
""")


def test_network_and_malformed_replies_leave_retryable_plain_messages():
    run_js(BROWSER + """
get('analyst-question').value = 'Rejects today?';
let done = submit();
respond(Promise.reject(new TypeError('fetch failed')));
await done;
assert.equal(get('analyst-status').textContent, 'Could not reach Gawah. Check your connection and try again.');
assert.equal(get('analyst-submit').disabled, false);
done = submit();
respond({ok: false, status: 502, json: async () => { throw new SyntaxError('Unexpected token <'); }});
await done;
assert.equal(get('analyst-status').textContent, 'Could not read the answer. Try again.');
assert.equal(get('analyst-result').hidden, true);
assert.equal(get('analyst-submit').disabled, false);
""")


HANDOVER = """
import assert from 'node:assert/strict';
class Element {
  constructor() { this.textContent = ''; this.hidden = false; this.disabled = false; this.children = []; this.handlers = {}; this.dataset = {}; this.attrs = {}; }
  addEventListener(name, fn) { this.handlers[name] = fn; }
  setAttribute(name, value) { this.attrs[name] = value; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
}
const elements = new Map();
const get = id => { if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id); };
const buttons = [new Element(), new Element()];
buttons[0].dataset.handoverLang = 'en'; buttons[1].dataset.handoverLang = 'hi';
globalThis.document = {getElementById: get, querySelectorAll: () => buttons, createElement: () => new Element()};
globalThis.location = {href: 'https://gawah.test/dashboard?station=moulding-line'};
globalThis.window = {addEventListener() {}};
let written = null;
Object.defineProperty(globalThis, 'navigator', {value: {clipboard: {writeText: async text => { written = text; }}}, configurable: true});
const requests = [];
globalThis.fetch = (url, options) => { requests.push({url, options}); return Promise.resolve({ok: true, json: async () => ({
  lines: ['Records logged: 3.', 'Out-of-limit records: 1.', 'Needs review: 1.', 'No downtime.', 'Check the dial.'], source: 'template'})}); };
await import('./web/dashboard/handover.js');
"""


def test_handover_button_posts_language_and_station_then_shows_and_copies_lines():
    run_js(HANDOVER + """
buttons[1].handlers.click();
assert.equal(buttons[1].attrs['aria-pressed'], 'true');
assert.equal(buttons[0].attrs['aria-pressed'], 'false');
const done = get('handover-write').handlers.click();
assert.equal(get('handover-write').disabled, true);
await done;
assert.equal(requests[0].url, '/api/analyst/handover');
assert.deepEqual(JSON.parse(requests[0].options.body), {lang: 'hi', station_id: 'moulding-line'});
assert.equal(get('handover-lines').children.length, 5);
assert.equal(get('handover-lines').children[0].textContent, 'Records logged: 3.');
assert.equal(get('handover-result').hidden, false);
assert.equal(get('handover-write').disabled, false);
await get('handover-copy').handlers.click();
assert.equal(written, ['Records logged: 3.', 'Out-of-limit records: 1.', 'Needs review: 1.', 'No downtime.', 'Check the dial.'].join(String.fromCharCode(10)));
assert.equal(get('handover-status').textContent, 'Copied.');
""")
