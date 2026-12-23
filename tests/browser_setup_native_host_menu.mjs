// Service worker menu routing unit test. The browser's native transport is
// separately exercised by browser_setup_native_host_qa.py.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const scripts = new URL('../browser-extension/worker.js', import.meta.url);
const links = new URL('../browser-extension/links.js', import.meta.url);
const asModule = source => 'data:text/javascript;base64,' + Buffer.from(source).toString('base64');
const menus = [];
const native = [];
const badges = [];
const titles = [];
let onClick, onInstall, respond, currentBadge='';
globalThis.chrome = {
  runtime: {
    onInstalled:{addListener:fn=>{onInstall=fn}},
    onStartup:{addListener:()=>{}},
    onMessage:{addListener:()=>{}},
    sendNativeMessage:async (...args)=>{native.push(args);return respond()},
  },
  contextMenus:{
    removeAll:fn=>fn(),
    create:(item,done)=>{menus.push(item);done()},
    onClicked:{addListener:fn=>{onClick=fn}},
  },
  storage:{local:{get:async()=>({}),set:async()=>{}}},
  action:{
    onClicked:{addListener:()=>{}},
    getBadgeText:async()=>currentBadge,
    setBadgeText:async info=>{badges.push(info)},
    setTitle:async info=>{titles.push(info)},
  },
  tabs:{onUpdated:{addListener:()=>{}},onRemoved:{addListener:()=>{}}},
};
await import(asModule((await readFile(scripts,'utf8')).replace('./links.js',asModule(await readFile(links,'utf8')))));
await onInstall();
assert.equal(menus.find(m=>m.id==='test-ywd-native-host').title, 'Test desktop connection');
const test = {menuItemId:'test-ywd-native-host'};
respond=()=>({ok:true,check:'native-host-v1'});
await onClick(test,{id:5,url:'https://example.test/never-send-this'});
assert.deepEqual(native.at(-1),['com.you_want_download.browser',{check:'native-host-v1'}]);
assert.deepEqual(badges.at(-1),{tabId:5,text:'OK'});
assert.match(titles.at(-1).title,/host responded/);
respond=()=>({ok:true}); // A generic old-helper acknowledgement is not proof.
await onClick(test,{id:5});
assert.equal(badges.at(-1).text,'!');
respond=()=>{throw new Error('native host unavailable')};
await onClick(test,{id:5});
assert.equal(badges.at(-1).text,'!');
assert.match(titles.at(-1).title,/test failed/);
currentBadge='ON';
const before=badges.length;
await onClick(test,{id:5});
assert.equal(badges.length,before,'connection check must not replace the per-tab review badge');
console.log('PASS: native test menu sends only a no-op check; requires the matching reply');
