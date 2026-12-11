(() => {
 'use strict';
 const api=window.go?.main?.App;
 const d=document.createElement('dialog');
 d.className='queue-dialog';
 d.setAttribute('aria-labelledby','browser-setup-heading');
 d.innerHTML=`
   <div class="dialog-content">
    <div class="dialog-head"><div><h2 id="browser-setup-heading">Browser integration</h2><p>Send links you choose in your browser to desktop review. Nothing starts downloading automatically.</p></div><button type="button" class="icon-btn" data-browser-close aria-label="Close browser setup"><svg aria-hidden="true"><use href="#i-close"/></svg></button></div>
    <label id="browser-setup-choice">Browser<select id="browser-setup-browser" aria-label="Browser"></select></label>
    <p id="browser-setup-note">The app prepares its bundled extension and connects the selected browser to this app. Your browser still asks you to enable the extension. No separate ZIP is needed.</p>
    <div id="browser-setup-instructions" hidden>
      <ol><li>On the browser's Extensions page, enable <strong>Developer mode</strong>.</li><li>Choose <strong>Load unpacked</strong> and select this folder. If it is already installed, choose <strong>Reload</strong> on its extension card:</li></ol>
      <label>Extension folder<input id="browser-setup-directory" readonly></label>
      <button type="button" class="secondary-btn" id="browser-setup-copy">Copy folder path</button>
      <p>Right-click a file link and choose <strong>Download with You Want Download…</strong>. For several links, highlight them and choose <strong>Review selected links in You Want Download</strong>.</p>
      <p>For one-click file review and the small button next to a selection, pin the extension, then click its icon on the page you want to use. The badge shows <strong>ON</strong> for that tab, including reloads and other pages on the same site. Leaving the site or clicking the icon again turns it off.</p>
    </div>
    <p id="browser-setup-status" class="queue-feedback" role="status" aria-live="polite"></p>
    <div class="dialog-buttons"><button type="button" class="secondary-btn" id="browser-setup-guide">Manual setup help</button><button type="button" class="primary-btn" id="browser-setup-open">Prepare and open browser</button></div>
   </div>`;
 document.body.append(d);
 const find=(s)=>d.querySelector(s);
 const browser=find('#browser-setup-browser'), button=find('#browser-setup-open');
 const status=find('#browser-setup-status'), instructions=find('#browser-setup-instructions');
 const directory=find('#browser-setup-directory');
 const copy=find('#browser-setup-copy');
 let busy=false;
 let choices=[];
 const errorText=e=>e?.message||String(e);
 function toggleControls(){
  button.disabled=busy||!choices.length;
  button.textContent=browser.value==='manual'?'Prepare extension folder':'Prepare and open browser';
  browser.disabled=busy||!choices.length;
  browser.dispatchEvent(new Event('ywd:select-refresh'));
  copy.disabled=busy;
 }
 async function refresh(){
  busy=true;
  choices=[];
  instructions.hidden=true;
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
   status.textContent=choices.length?'':'No supported browser was found. Use manual setup help for other systems or portable browsers.';
  }catch(e){status.textContent='Could not check installed browsers: '+errorText(e)}
  finally{busy=false;toggleControls()}
 }
 window.openYwdBrowserSetup=()=>{
  if(d.open)return;
  d.showModal();
  void refresh();
 };
 browser.addEventListener('change',toggleControls);
 button.addEventListener('click',async()=>{
  if(busy||!choices.some(c=>c.id===browser.value)||!api?.PrepareBrowserExtension)return;
  busy=true;
  toggleControls();
  status.textContent='Preparing the bundled extension…';
  instructions.hidden=true;
  try{
   const result=await api.PrepareBrowserExtension(browser.value);
   directory.value=result.directory;
   instructions.hidden=false;
   status.textContent=(result.opened?'Complete the steps in your browser.':result.page?'Open '+result.page+' in your browser, then complete the steps.':'Open Extensions from your browser menu, then complete the steps.')
    +(result.nativeHandoff?' Direct handoff is ready after installation.':' Direct handoff could not be configured. You can still copy links from the extension.');
  }catch(e){status.textContent='Could not prepare browser integration: '+errorText(e)}
  finally{busy=false;toggleControls()}
 });
 copy.addEventListener('click',async()=>{
  try{
   await api.CopyBrowserSetupPath(directory.value);
   status.textContent='Folder path copied.';
  }catch(e){directory.select();status.textContent='Select and copy the folder path manually.'}
 });
 find('[data-browser-close]').onclick=()=>{if(!busy)d.close()};
 find('#browser-setup-guide').onclick=()=>api?.OpenBrowserExtensionGuide?.();
 d.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 toggleControls();
})();
