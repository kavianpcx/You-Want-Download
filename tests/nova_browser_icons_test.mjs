import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, statSync} from 'node:fs';
const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
test('each recognized Windows browser has a local picker icon in both interfaces', () => {
  const adapters = read('internal/browsersetup/adapters.go');
  const css = read('frontend/dist/browser-setup.css');
  const ids = [...adapters.matchAll(/\b(?:chromium|gecko)\("([a-z0-9-]+)"|Browser:\s*Browser\{ID:\s*"([a-z0-9-]+)"/g)].map(m=>m[1]??m[2]);
  const mapping = new Map([...css.matchAll(/\[data-browser-brand="([a-z0-9-]+)"\]\{--browser-brand-image:url\("(browser-icons\/[a-z0-9.-]+)"\)\}/g)].map(([,id,asset])=>[id,asset]));
  assert.ok(ids.length >= 30);
  for (const id of ids) {
    assert.ok(mapping.has(id), 'Missing picker icon: '+id);
    assert.ok(statSync(new URL('../frontend/dist/'+mapping.get(id),import.meta.url)).size>64);
  }
  assert.match(css, /:is\(\.select-trigger,\.select-option\)\[data-browser-brand\]/);
  for (const id of ['arc','floorp','zen']) assert.equal(mapping.get(id),'browser-icons/badge-'+id+'.svg');
});
