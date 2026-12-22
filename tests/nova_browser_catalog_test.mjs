import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

test('desktop setup lists detected browsers ahead of catalog entries, without enabling unavailable setup', async () => {
  const elements = new Map(), calls = [];
  let edgeStatus={connected:true,registered:true,state:'connected'};
  const element = () => ({
    dataset:{}, value:'', textContent:'', hidden:false, children:[], events:{},
    append(node){this.children.push(node);},
    replaceChildren(){this.children=[];},
    setAttribute(){}, dispatchEvent(){},
    addEventListener(name,fn){this.events[name]=fn;},
    showModal(){this.open=true;},
    querySelector(selector){
      if(!elements.has(selector))elements.set(selector,element());
      return elements.get(selector);
    },
  });
  const events={};
  const window={addEventListener(name,fn){events[name]=fn;},go:{main:{App:{
    async BrowserSetupChoices(){return [
      {id:'arc',name:'Arc',installed:false,installMode:'detection-only'},
      {id:'chrome',name:'Google Chrome',installed:true,installMode:'guided-local'},
      {id:'edge',name:'Microsoft Edge',installed:true,preferred:true,installMode:'guided-local'},
      {id:'tor',name:'Tor Browser',installed:true,installMode:'detection-only'},
    ];},
    async BrowserSetupStatus(id){calls.push(id);if(id==='edge'){if(edgeStatus instanceof Error)throw edgeStatus;return edgeStatus;}return id==='chrome'?{state:'unsupported'}:{};},
    async SetupBrowserExtension(){assert.fail('unavailable browser started setup');},
  }}}};
  runInNewContext(readFileSync(new URL('../frontend/dist/browser-setup.js',import.meta.url),'utf8'),{
    window,document:{createElement:element,body:element()},Event,
    localStorage:{getItem(){return ''},setItem(){}},
  });
  window.openYwdBrowserSetup();
  await new Promise(resolve=>setImmediate(resolve));
  const select=elements.get('#browser-setup-browser');
  const primary=elements.get('#browser-setup-open');
  const status=elements.get('#browser-setup-status');
  assert.equal(select.value,'edge');
  assert.deepEqual(select.children.map(x=>[x.value,x.textContent]),[
    ['chrome','Google Chrome'],['edge','Microsoft Edge'],['tor','Tor Browser'],
    ['arc','Arc — Not detected'],['manual','Manual setup'],
  ]);
  assert.equal(primary.disabled,false);
  assert.equal(primary.textContent,'Done');
  edgeStatus=new Error('Disconnected');
  events.focus();
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(status.textContent,/Could not verify/);
  assert.equal(primary.textContent,'Check connection');
  assert.equal(elements.get('#browser-artifact-review').hidden,true);
  select.value='arc';
  select.events.change();
  assert.equal(primary.disabled,true);
  assert.match(status.textContent,/Installation not detected/);
  primary.events.click();
  select.value='tor';
  select.events.change();
  assert.equal(primary.disabled,true);
  assert.equal(status.textContent,'This browser is detected, but compatible extension setup is not available.');
  primary.events.click();
  assert.equal(elements.get('#browser-setup-local-steps').hidden,true);
  assert.equal(elements.get('#browser-setup-prepare-manual').hidden,true);
  select.value='chrome';
  select.events.change();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(primary.disabled,true);
  assert.equal(status.textContent,'This browser is detected, but compatible extension setup is not available.');
  primary.events.click();
  assert.deepEqual(calls,['edge','edge','tor','chrome']);
});
