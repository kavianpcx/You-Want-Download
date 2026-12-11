(() => {
 'use strict';
 const api=window.go?.main?.App, d=document.createElement('dialog');
 d.className='queue-dialog';
 d.setAttribute('aria-labelledby','browser-setup-heading');
 d.innerHTML=`
  <div class="dialog-content">
   <div class="dialog-head"><div><h2 id="browser-setup-heading">Browser integration</h2><p>Review browser links in the app before downloading.</p></div><button type="button" class="icon-btn" data-browser-close aria-label="Close browser setup"><svg aria-hidden="true"><use href="#i-close"/></svg></button></div>
   <label>Browser<select id="browser-setup-browser" aria-label="Browser"></select></label>
   <p class="queue-note">The extension comes with the app. No separate ZIP or store download. You approve the extension in your browser.</p>
   <section id="browser-setup-instructions" hidden aria-labelledby="browser-setup-ready">
    <strong id="browser-setup-ready"></strong>
    <p id="browser-setup-next"></p>
    <ol><li>On your browser's <strong>Extensions</strong> page, turn on <strong>Developer mode</strong>.</li><li>Choose <strong>Load unpacked</strong> and select the folder below. If the extension is already on the page, choose <strong>Reload</strong> instead.</li><li>Keep the app open. Right-click a link and choose <strong>Download with You Want Download…</strong> to check that the desktop review opens.</li></ol>
    <label>Extension folder<input id="browser-setup-directory" readonly></label>
    <div class="queue-actions" style="display:flex;gap:7px;flex-wrap:wrap">
     <button type="button" class="secondary-btn" id="browser-setup-copy">Copy folder path</button>
     <button type="button" class="secondary-btn" id="browser-setup-reveal">Show folder</button>
     <button type="button" class="secondary-btn" id="browser-setup-reopen">Open Extensions page</button>
    </div>
    <p class="queue-note">For one-click file review, pin the extension, then click its icon on that page until the badge says <strong>ON</strong>. It turns off when you leave the site or click the icon again.</p>
   </section>
   <p id="browser-setup-status" class="queue-feedback" role="status" aria-live="polite"></p>
   <div class="dialog-buttons"><button type="button" class="secondary-btn" id="browser-setup-guide">Manual setup help</button><button type="button" class="primary-btn" id="browser-setup-open">Prepare and open browser</button></div>
  </div>`;
 document.body.append(d);
 const find=s=>d.querySelector(s), browser=find('#browser-setup-browser'), button=find('#browser-setup-open');
 const status=find('#browser-setup-status'), instructions=find('#browser-setup-instructions');
 const directory=find('#browser-setup-directory'), ready=find('#browser-setup-ready'), next=find('#browser-setup-next');
 const copy=find('#browser-setup-copy'), reveal=find('#browser-setup-reveal'), reopen=find('#browser-setup-reopen');
 const prepared=new Map();
 let busy=false, choices=[], selection='';
 const errorText=e=>e?.message||String(e);
 function toggleControls(){
  const item=prepared.get(browser.value);
  const manual=browser.value==='manual';
  button.disabled=busy||!choices.length||!api?.PrepareBrowserExtension;
  button.textContent=item?'Prepare again':manual?'Prepare extension folder':'Prepare and open browser';
  browser.disabled=busy||!choices.length;
  browser.dispatchEvent(new Event('ywd:select-refresh'));
  copy.disabled=busy||!item||!api?.CopyBrowserSetupPath;
  reveal.disabled=busy||!item||!api?.RevealBrowserExtensionFolder;
  reopen.hidden=manual||!api?.OpenBrowserExtensionsPage;
  reopen.style.display=reopen.hidden?'none':'';
  reopen.disabled=busy||!item;
  instructions.hidden=!item;
  if(!item)return;
  directory.value=item.directory;
  ready.textContent=item.version?'Extension package v'+item.version+' is ready':'Extension package is ready';
  next.textContent=(item.opened?'Complete installation in your browser.':item.page?'Open '+item.page+' in your browser to continue.':'Open the Extensions page from your browser menu to continue.')
   +(item.nativeHandoff?' The desktop bridge is registered. Browser installation still needs your approval.':' Direct handoff is not configured. See manual setup help, or paste links into Add URLs.');
 }
 async function refresh(){
  busy=true;
  choices=[];
  browser.replaceChildren();
  status.textContent='Checking for browsers…';
  toggleControls();
  try{
   choices=await api?.BrowserSetupChoices?.()||[];
   for(const choice of choices){
    const option=document.createElement('option');
    option.textContent=choice.name;
    option.value=choice.id;
    browser.append(option);
   }
   if(choices.some(c=>c.id===selection))browser.value=selection;
   status.textContent=choices.length?'':'No supported browser was found. See manual setup help.';
  }catch(e){status.textContent='Could not check installed browsers: '+errorText(e)}
  finally{busy=false;toggleControls()}
 }
 window.openYwdBrowserSetup=()=>{
  if(d.open)return;
  d.showModal();
  void refresh();
 };
 browser.addEventListener('change',()=>{selection=browser.value;status.textContent='';toggleControls()});
 async function act(working, fn, fallback){
  if(busy)return;
  busy=true;status.textContent=working;toggleControls();
  try{await fn()}catch(e){status.textContent=fallback(e)}
  finally{busy=false;toggleControls()}
 }
 button.addEventListener('click',()=>{
  const id=browser.value;
  if(!choices.some(c=>c.id===id)||!api?.PrepareBrowserExtension)return;
  void act('Preparing the bundled extension…',async()=>{
   const result=await api.PrepareBrowserExtension(id);
   if(!result?.directory)throw new Error('the prepared folder was not returned');
   prepared.clear(); // All browsers share the same bundled directory.
   prepared.set(id,result);
   selection=id;
   status.textContent=result.opened?'Complete the steps in your browser.':'Extension folder prepared.';
  },e=>'Could not prepare browser integration: '+errorText(e));
 });
 copy.addEventListener('click',()=>act('Copying folder path…',async()=>{
  await api.CopyBrowserSetupPath(directory.value);
  status.textContent='Folder path copied.';
 },()=>{directory.focus();directory.select();return 'Select and copy the folder path manually.'}));
 reveal.addEventListener('click',()=>act('Opening folder…',async()=>{
  await api.RevealBrowserExtensionFolder();status.textContent='Extension folder opened.';
 },e=>errorText(e)+'. Try copying the folder path.'));
 reopen.addEventListener('click',()=>act('Opening browser extensions…',async()=>{
  await api.OpenBrowserExtensionsPage(browser.value);
  status.textContent='Complete the steps in your browser.';
 },e=>errorText(e)+'. Open Extensions from your browser menu.'));
 find('[data-browser-close]').onclick=()=>{if(!busy)d.close()};
 find('#browser-setup-guide').onclick=()=>api?.OpenBrowserExtensionGuide?.();
 d.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 toggleControls();
})();
