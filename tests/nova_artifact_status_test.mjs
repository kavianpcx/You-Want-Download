import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

test('modal refusal and approval remain visible independently of browser connection refresh', async () => {
  const elements = new Map(), events = new Map();
  const element = () => ({
    dataset: {}, value: '', textContent: '', hidden: false,
    focus() { this.focused = true; },
    setAttribute() {}, replaceChildren() {}, append() {}, dispatchEvent() {},
    addEventListener() {}, showModal() { this.open = true; },
    querySelector(selector) {
      if (!elements.has(selector)) elements.set(selector, element());
      return elements.get(selector);
    },
  });
  const result = () => new Promise(resolve => { completeReview = resolve; });
  let completeReview;
  const document = {createElement: element, body: element()};
  const window = {
    addEventListener(name, fn) { events.set(name, fn); },
    go: {main: {App: {
      async BrowserSetupChoices() { return [{id:'chrome', name:'Chrome'}]; },
      async BrowserSetupStatus() { return {connected:true}; },
      async BrowserArtifactReviewAvailable() { return true; },
      ReviewBrowserArtifactOffer: result,
    }}},
  };
  const drain = () => new Promise(resolve => setImmediate(resolve));
  runInNewContext(readFileSync(new URL('../frontend/dist/browser-setup.js', import.meta.url), 'utf8'),
    {window, document, Event, localStorage: {getItem: () => 'chrome'}});
  window.openYwdBrowserSetup();
  await drain();
  const approve = elements.get('#browser-artifact-approve');
  const status = elements.get('#browser-artifact-status');
  const connection = elements.get('#browser-setup-status');
  const reply = elements.get('#browser-artifact-reply-row');
  assert.equal(connection.textContent, 'Browser connection verified.');
  assert.equal(elements.get('#browser-artifact-review').hidden, false);
  for (const [response, expected] of [['', /^Review cancelled\./], ['opaque-response', /^Desktop review approved\./]]) {
    const running = approve.onclick();
    assert.match(status.textContent, /^Reviewing/);
    completeReview(response);
    await running;
    events.get('focus')();
    await drain();
    assert.match(status.textContent, expected);
    assert.equal(reply.hidden, !response);
    assert.equal(Boolean(elements.get('#browser-artifact-reply').focused), Boolean(response));
    assert.equal(connection.textContent, 'Browser connection verified.');
  }
});
