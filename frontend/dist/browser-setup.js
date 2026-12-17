(() => {
 'use strict';
 const api=window.go?.main?.App, d=document.createElement('dialog');
 d.className='queue-dialog';
 d.setAttribute('aria-labelledby','browser-setup-heading');
 d.innerHTML=`
  <div class="dialog-content">
   <div class="dialog-head"><div><h2 id="browser-setup-heading">Browser integration</h2><p>Review browser links in the app before downloading.</p></div><button type="button" class="icon-btn" data-browser-close aria-label="Close browser setup"><svg aria-hidden="true"><use href="#i-close"/></svg></button></div>
   <label>Browser<select id="browser-setup-browser" aria-label="Browser"></select></label>
   <p class="queue-note">Prepare the bundled extension, then install it in your browser.</p>
   <section id="browser-setup-instructions" hidden aria-labelledby="browser-setup-ready">
    <strong id="browser-setup-ready"></strong>
    <p id="browser-setup-next"></p>
    <ol>
     <li>In <strong>Extensions</strong>, switch on <strong>Developer mode</strong>.</li>
     <li>Choose <strong>Load unpacked</strong> and select the prepared folder. If already installed, choose <strong>Reload</strong>.</li>
     <li>Right-click the extension icon and choose <strong>Test desktop connection</strong>.</li>
    </ol>
    <div class="queue-actions" style="display:flex;gap:7px;flex-wrap:wrap">
     <button type="button" class="primary-btn" id="browser-setup-reopen">Open Extensions page</button>
     <button type="button" class="secondary-btn" id="browser-setup-reveal">Show prepared folder</button>
    </div>
    <details id="browser-setup-address-help">
     <summary>Browser opened the wrong page?</summary>
     <label>Extensions address<input id="browser-setup-address" dir="ltr" readonly></label>
     <button type="button" class="secondary-btn" id="browser-setup-address-copy">Copy address</button>
     <p class="queue-note">Paste the address into your browser’s address bar and press Enter.</p>
    </details>
    <details>
     <summary>Prepared folder path</summary>
     <label>Prepared extension folder<input id="browser-setup-directory" readonly></label>
     <button type="button" class="secondary-btn" id="browser-setup-copy">Copy folder path</button>
     <p class="queue-note">Paste the path into the Load unpacked picker.</p>
    </details>
    <p class="queue-note">The extension opens a review. It does not start downloading until you confirm in the app.</p>
   </section>
   <p id="browser-setup-status" class="queue-feedback" role="status" aria-live="polite"></p>
   <div class="dialog-buttons"><button type="button" class="secondary-btn" id="browser-setup-guide">Manual setup help</button><button type="button" class="primary-btn" id="browser-setup-open">Prepare extension folder</button></div>
  </div>`;
 document.body.append(d);
 const find=s=>d.querySelector(s), browser=find('#browser-setup-browser'), button=find('#browser-setup-open');
 const status=find('#browser-setup-status'), instructions=find('#browser-setup-instructions');
 const directory=find('#browser-setup-directory'), ready=find('#browser-setup-ready'), next=find('#browser-setup-next');
 const copy=find('#browser-setup-copy'), reveal=find('#browser-setup-reveal'), reopen=find('#browser-setup-reopen');
 const addressHelp=find('#browser-setup-address-help'), address=find('#browser-setup-address'), copyAddress=find('#browser-setup-address-copy');
 const prepared=new Map();
 let busy=false, choices=[], selection='';
 const errorText=e=>e?.message||String(e);
 function toggleControls(){
  const item=prepared.get(browser.value);
  const manual=browser.value==='manual';
  button.disabled=busy||!choices.length||!api?.PrepareBrowserExtension;
  button.hidden=!!item;
  button.style.display=button.hidden?'none':'';
  browser.disabled=busy||!choices.length;
  browser.dispatchEvent(new Event('ywd:select-refresh'));
  copy.disabled=busy||!item||!api?.CopyBrowserSetupPath;
  reveal.disabled=busy||!item||!api?.RevealBrowserExtensionFolder;
  reopen.hidden=manual||!api?.OpenBrowserExtensionsPage;
  reopen.style.display=reopen.hidden?'none':'';
  reopen.disabled=busy||!item;
  instructions.hidden=!item;
  addressHelp.hidden=!item?.page;
  address.value=item?.page||'';
  copyAddress.disabled=busy||!item?.page;
  if(!item)return;
  directory.value=item.directory;
  ready.textContent=item.version?'Extension package v'+item.version+' is ready':'Extension package is ready';
  next.textContent=item.nativeHandoff?'Native host registered. Browser connection not yet verified here.':(item.page?'Native host not registered. See manual setup help.':'Open the Extensions page from your browser menu. Direct handoff requires manual setup.');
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
   else if(choices.some(c=>c.id==='chrome'))browser.value='chrome';
   status.textContent=choices.length?'':'No supported browser was found. See manual setup help.';
  }catch(e){status.textContent='Could not check installed browsers: '+errorText(e)}
  finally{busy=false;toggleControls()}
 }
 window.openYwdBrowserSetup=()=>{
  if(d.open)return;
  d.showModal();
  void refresh();
 };
 browser.addEventListener('change',()=>{selection=browser.value;status.textContent='';addressHelp.open=false;toggleControls()});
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
   status.textContent='Extension files are ready. Browser approval is still required.';
  },e=>'Could not prepare browser integration: '+errorText(e)).then(()=>{
   if(prepared.has(id)&&d.open)(reopen.hidden?reveal:reopen).focus();
  });
 });
 copy.addEventListener('click',()=>act('Copying folder path…',async()=>{
  await api.CopyBrowserSetupPath(directory.value);
  status.textContent='Folder path copied. In the Load unpacked picker, paste it into the address bar, then choose Select Folder.';
 },()=>{directory.focus();directory.select();return 'Select and copy the folder path manually.'}));
 reveal.addEventListener('click',()=>act('Opening folder…',async()=>{
  await api.RevealBrowserExtensionFolder();status.textContent='Prepared folder opened. Select this same folder in the browser’s Load unpacked picker.';
 },e=>errorText(e)+'. Try copying the folder path.'));
 copyAddress.addEventListener('click',()=>act('Copying Extensions address…',async()=>{
  if(api?.CopyBrowserExtensionsAddress)await api.CopyBrowserExtensionsAddress(browser.value);
  else if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(address.value);
  else throw new Error('clipboard unavailable');
  status.textContent='Extensions address copied. Paste it into the browser address bar.';
 },()=>{address.focus();address.select();return 'Copy the selected Extensions address manually.'}));
 reopen.addEventListener('click',()=>act('Opening browser extensions…',async()=>{
  addressHelp.open=true;
  await api.OpenBrowserExtensionsPage(browser.value);
  status.textContent='Browser launch requested. If Extensions did not open, use Copy address.';
 },()=> 'Could not open the browser. Use Copy address or open Extensions from its menu.'));
 find('[data-browser-close]').onclick=()=>{if(!busy)d.close()};
 find('#browser-setup-guide').onclick=()=>api?.OpenBrowserExtensionGuide?.();
 d.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 toggleControls();
})();
