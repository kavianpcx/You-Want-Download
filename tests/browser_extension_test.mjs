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
