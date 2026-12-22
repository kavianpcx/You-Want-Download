import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

test('six palettes replace only owned SVG symbols and skip unchanged preference', () => {
  const owned = ['i-download-library','i-queue','i-download','i-active','i-update','i-check','i-alert','i-nova-empty','i-settings','i-network','i-clock','i-folder'];
  const symbols = Object.fromEntries(owned.map(id=>[id,{replaceChildren(path){this.d=path.d}}]));
  const external = {d:'untouched'};
  const addUses = [{href:'#i-plus'},{href:'#i-plus'}];
  for(const use of addUses)use.setAttribute=(name,value)=>use[name]=value;
  const root = {dataset:{}};
  let change, touched=0;
  vm.runInNewContext(readFileSync(new URL('../frontend/dist/theme-glyphs.js',import.meta.url),'utf8'),{
    document:{documentElement:root,getElementById:id=>symbols[id]??(id==='i-windows'?external:null),
      querySelectorAll: selector => {assert.match(selector,/#new-download/);return addUses},
      createElementNS:()=>({setAttribute(_,d){this.d=d;touched++}})},
    MutationObserver:class {
      constructor(fn){change=fn}
      observe(node,opts){assert.equal(node,root);assert.equal(opts.attributeFilter[0],'data-theme')}
    }
  });
  const expected=Object.fromEntries(owned.map(id=>[id,new Set()]));
  for (const theme of ['classic','cinema','light','cute','matrix','black']) {
    root.dataset.theme=theme;change();
    for(const id of owned)expected[id].add(symbols[id].d);
  }
  for(const id of owned)assert.equal(expected[id].size,6,id);
  const before=touched;change();assert.equal(touched,before);
  assert.equal(external.d,'untouched');
  assert.deepEqual(addUses.map(u=>u.href),['#i-link','#i-link']);
});
