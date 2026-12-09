import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { deepEqual, equal, match } from 'node:assert/strict';
import { collectLinks, MAX_LINKS, MAX_SELECTION } from '../browser-extension/links.js';

deepEqual(collectLinks('https://example.test/a\n http://127.0.0.1:8765/item https://example.test/a'), {
  links: ['https://example.test/a', 'http://127.0.0.1:8765/item'], limited: false
});
equal(collectLinks('file:///tmp/a chrome://flags data:text/plain,a javascript:1 https://bad:pass@example.test/ http:// https://example.test/\\x').links.length, 0);
const many = collectLinks(Array.from({ length: MAX_LINKS + 2 }, (_, i) => `http://example.test/${i}`).join(' '));
equal(many.links.length, MAX_LINKS);
equal(many.limited, true);
deepEqual(collectLinks('x'.repeat(MAX_SELECTION + 1)), { links: [], limited: true });
const manifest = JSON.parse(await readFile(new URL('../browser-extension/manifest.json', import.meta.url), 'utf8'));
deepEqual(manifest.permissions, ['contextMenus', 'storage', 'nativeMessaging', 'activeTab', 'scripting']);
equal(manifest.host_permissions, undefined);
equal(manifest.content_scripts, undefined);
const id = createHash('sha256').update(Buffer.from(manifest.key, 'base64')).digest('hex').slice(0, 32)
  .replace(/[0-9a-f]/g, hex => String.fromCharCode(97 + parseInt(hex, 16)));
const host = await readFile(new URL('../cmd/ywd-browser-host/main.go', import.meta.url), 'utf8');
match(host, new RegExp(`chrome-extension://${id}/`));
console.log('Browser extension validation passed');

// Exercise the registered handler with a disposable browser API fixture.
let install, click, mode = 'ready';
const menus = [], payloads = [], opened = [], stages = [], injected = [];
globalThis.chrome = {
  runtime: {
    onInstalled: { addListener(fn) { install = fn; } },
    getURL: name => 'chrome-extension://test/' + name,
    async sendNativeMessage(hostName, message) {
      payloads.push([hostName, message]);
      if (mode === 'throw') throw new Error('Host unavailable');
      return { ok: mode === 'ready' };
    }
  },
  contextMenus: {
    removeAll(done) { menus.length = 0; done(); },
    create(definition) { menus.push(definition); },
    onClicked: { addListener(fn) { click = fn; } }
  },
  storage: { session: { async set(x) { stages.push(x.ywdReview); } } },
  tabs: { async create(x) { opened.push(x.url); } },
  scripting: { async executeScript(x) {
    injected.push(x);
    return [{ result: ['https://example.test/anchor.zip'] }];
  } }
};
await import('../browser-extension/worker.js');
install(); install();
equal(menus.length, 2);
const direct = menus.find(m => m.contexts.includes('link'));
const multi = menus.find(m => m.contexts.includes('selection'));
deepEqual(direct.targetUrlPatterns, ['http://*/*', 'https://*/*']);
const exact = 'https://example.test/signed.zip?signature=do-not-trim!';
await click({ menuItemId: direct.id, linkUrl: exact, selectionText: 'https://example.test/ignore.zip' }, { id: 8 });
deepEqual(payloads, [['com.you_want_download.browser', { links: [exact] }]]);
equal(opened.length, 0);
equal(injected.length, 0);
await click({ menuItemId: direct.id, linkUrl: 'file:///one.zip' }, { id: 8 });
await click({ menuItemId: direct.id, linkUrl: 'https://user:pass@example.test/private.zip' }, { id: 8 });
await click({ menuItemId: 'native-browser-download', linkUrl: exact }, { id: 8 });
equal(payloads.length, 1);
equal(opened.length, 0);
mode = 'throw';
await click({ menuItemId: direct.id, linkUrl: exact }, { id: 8 });
equal(opened.length, 1);
equal(stages[0].directFallback, true);
deepEqual(stages[0].links, [exact]);
mode = 'rejected';
await click({ menuItemId: direct.id, linkUrl: exact }, { id: 8 });
equal(stages[1].directFallback, true);
await click({ menuItemId: multi.id, selectionText: 'https://example.test/picked.zip' }, { id: 8 });
equal(injected.length, 1);
equal(payloads.length, 3);
equal(stages[2].directFallback, false);
deepEqual(stages[2].links, ['https://example.test/anchor.zip', 'https://example.test/picked.zip']);
console.log('Direct handoff, invalid/unrelated actions, fallback and multi-link selection passed');
