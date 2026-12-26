(() => {
 'use strict';
 const api=window.go?.main?.App, d=document.createElement('dialog');
 d.className='queue-dialog browser-setup-dialog';
 d.id='browser-setup-dialog';
 d.setAttribute('aria-labelledby','browser-setup-heading');
 d.innerHTML=`
  <div class="dialog-content browser-setup-content">
   <div class="dialog-head browser-setup-head">
    <div><h2 id="browser-setup-heading">Browser integration</h2><p>Connect your browser to You Want Download.</p></div>
    <button type="button" class="icon-btn" data-browser-close aria-label="Close browser setup"><svg aria-hidden="true"><use href="#i-close"/></svg></button>
   </div>
   <div class="browser-setup-body">
   <div class="browser-setup-picker-row">
    <label class="browser-setup-picker">Browser<select id="browser-setup-browser" aria-label="Browser"></select></label>
    <button type="button" class="secondary-btn" id="browser-setup-refresh" title="Refresh browser detection and connection status" aria-label="Refresh browser status"><svg aria-hidden="true"><use href="#i-refresh"/></svg></button>
   </div>
   <p id="browser-setup-status" class="browser-setup-status" role="status" aria-live="polite"></p>
   <details class="browser-setup-stage-details">
    <summary>Details</summary>
    <dl class="browser-setup-stage-list" aria-label="Browser integration stages">
     <dt>Recognition</dt><dd id="browser-stage-recognition"></dd>
     <dt>Installation</dt><dd id="browser-stage-installation"></dd>
     <dt>Extension</dt><dd id="browser-stage-extension"></dd>
     <dt>Connection</dt><dd id="browser-stage-connection"></dd>
     <dt>Profile scope</dt><dd id="browser-stage-profile"></dd>
     <dt>Download handoff</dt><dd>Not tested in this dialog</dd>
    </dl>
   </details>
   <p id="browser-setup-feedback" role="status" aria-live="polite"></p>
   <section id="browser-setup-instructions" hidden aria-labelledby="browser-setup-ready">
    <h3 id="browser-setup-ready" class="browser-setup-sr-only">Manual setup</h3>
    <p id="browser-setup-next"></p>
    <ol id="browser-setup-local-steps" class="browser-setup-steps">
     <li><span>Open your browser’s Extensions page and turn on Developer mode.</span>
      <div class="browser-setup-row" id="browser-setup-address-help" hidden>
       <label>Extensions address<input id="browser-setup-address" dir="ltr" readonly></label>
       <button type="button" class="secondary-btn" id="browser-setup-address-copy">Copy address</button>
      </div>
     </li>
     <li><span>Choose Load unpacked and select the prepared folder. Reload only an already installed extension that needs repair.</span>
      <div class="browser-setup-row" id="browser-setup-directory-help" hidden>
       <label>Prepared extension folder<input id="browser-setup-directory" dir="ltr" readonly></label>
       <button type="button" class="secondary-btn" id="browser-setup-copy">Copy folder path</button>
      </div>
     </li>
     <li>From the extension’s icon menu, choose Test desktop connection. Then use Check connection below.</li>
    </ol>
    <details id="browser-setup-recovery">
     <summary>Troubleshooting</summary>
     <div class="browser-setup-row browser-setup-manual-actions">
      <button type="button" class="secondary-btn" id="browser-setup-reopen">Reopen browser</button>
      <button type="button" class="secondary-btn" id="browser-setup-reveal">Show prepared folder</button>
      <button type="button" class="secondary-btn" id="browser-setup-prepare-manual">Prepare folder</button>
      <button type="button" class="secondary-btn" id="browser-setup-portable">Identify portable browser</button>
      <button type="button" class="secondary-btn" id="browser-setup-help">Setup guide</button>
     </div>
    </details>
    <details id="browser-artifact-review" hidden>
     <summary>Review a published file</summary>
     <p>Start the review from the browser extension menu. Use the checksum and byte size supplied by a publisher you trust, not a value from the page address. The browser continues to own the download.</p>
     <div class="browser-setup-row">
      <label>Browser review code<input id="browser-artifact-code" dir="ltr" spellcheck="false" maxlength="64"></label>
      <label>Publisher SHA-256<input id="browser-artifact-sha" dir="ltr" spellcheck="false" maxlength="64"></label>
      <label>Published byte size<input id="browser-artifact-size" dir="ltr" inputmode="numeric" maxlength="19"></label>
     </div>
     <div class="browser-setup-row">
      <button type="button" class="secondary-btn" id="browser-artifact-approve">Review exact artifact…</button>
     </div>
     <p id="browser-artifact-status" class="browser-setup-status" role="status" aria-live="polite"></p>
     <div class="browser-setup-row" id="browser-artifact-reply-row" hidden>
      <label>Desktop review response<input id="browser-artifact-reply" dir="ltr" readonly></label>
      <button type="button" class="secondary-btn" id="browser-artifact-copy">Copy review response</button>
      <button type="button" class="secondary-btn" id="browser-artifact-prepare">Check protected replay</button>
     </div>
    </details>
   </section>
   </div>
   <div class="dialog-buttons browser-setup-footer">
    <button type="button" class="secondary-btn" id="browser-setup-guide" aria-expanded="false" aria-controls="browser-setup-instructions">Manual setup</button>
    <button type="button" class="primary-btn" id="browser-setup-open">Set up extension</button>
   </div>
  </div>`;
 document.body.append(d);
 const find=s=>d.querySelector(s), browser=find('#browser-setup-browser'), button=find('#browser-setup-open');
 const refreshButton=find('#browser-setup-refresh');
 const stageDetails=find('.browser-setup-stage-details');
 const status=find('#browser-setup-status'), instructions=find('#browser-setup-instructions'), manualButton=find('#browser-setup-guide');
 const directory=find('#browser-setup-directory'), next=find('#browser-setup-next');
 const copy=find('#browser-setup-copy'), reveal=find('#browser-setup-reveal'), reopen=find('#browser-setup-reopen');
 const addressHelp=find('#browser-setup-address-help'), address=find('#browser-setup-address'), copyAddress=find('#browser-setup-address-copy');
 const directoryHelp=find('#browser-setup-directory-help'), help=find('#browser-setup-help');
 const localSteps=find('#browser-setup-local-steps'), recovery=find('#browser-setup-recovery'), portable=find('#browser-setup-portable'), prepareManual=find('#browser-setup-prepare-manual');
 const artifact=find('#browser-artifact-review'), artifactCode=find('#browser-artifact-code');
 const artifactHash=find('#browser-artifact-sha'), artifactSize=find('#browser-artifact-size');
 const artifactApprove=find('#browser-artifact-approve'), artifactReply=find('#browser-artifact-reply');
 const artifactReplyRow=find('#browser-artifact-reply-row'), artifactCopy=find('#browser-artifact-copy');
 const artifactPrepare=find('#browser-artifact-prepare'), artifactStatus=find('#browser-artifact-status');
 let artifactPrepared=false;

 function clearArtifact(){
  artifactPrepared=false;
  setArtifactStatus('');
  artifact.open=false;
  artifactCode.value=artifactHash.value=artifactSize.value=artifactReply.value='';
  artifactReplyRow.hidden=true;
 }
 const prepared=new Map(), statuses=new Map(), setupStates=new Map();
 const storageKey='ywd.browser-setup.browser';
 let busy=false, loading=false, showManual=false, choices=[], selection='', revision=0, focusFrom=null, checking=null;
 try { selection=localStorage.getItem(storageKey)||''; } catch {}
 const active=()=>choices.find(c=>c.id===browser.value);
 const unavailable=c=>c?.id!=='manual'&&c?.installed===false;
 const cannotSetUp=(choice,record)=>unavailable(choice)||record?.state==='unsupported'||
  ['detection-only','signed-xpi-unavailable'].includes(choice?.installMode);
 const unsupportedMessage=choice=>choice?.installMode==='signed-xpi-unavailable'?
  'A signed Firefox extension is not available. The Chromium package cannot be used with Firefox.':
  'This browser is detected, but compatible extension setup is not available.';

 const errorText=e=>e?.message||String(e);
 function showStatus(target,message,state){
  target.textContent=message;
  target.dataset.setupTone=state;
 }
 const currentRegistration=(record,item)=>record ? record.registered===true : item?.nativeHandoff===true;
 function updateStages(choice, record, item){
  const manual=choice?.id==='manual';
  const unavailablePlatform=choice?.detectionUnavailable===true;
  const recognized=choice&&!manual;
  find('#browser-stage-recognition').textContent=loading?'Checking…':manual?'Manual route':recognized?'Recognized':'Unknown';
  find('#browser-stage-installation').textContent=loading?'Checking…':manual?'Not checked':unavailablePlatform?'Detection unavailable':choice?.installed===true?'Detected':choice?.installed===false?'Not detected':'Not verified';
  find('#browser-stage-extension').textContent=record?.connected===true?'Observed active':!choice?'Not checked':
   manual?'Manual preparation':record?.state==='unsupported'||choice.installMode==='detection-only'?'Setup unavailable':choice.installMode==='signed-xpi-unavailable'?'Signed package unavailable':
   currentRegistration(record,item)?'Browser approval must be verified':item?.directory?'Prepared; not verified':choice.installMode==='guided-local'?'Guided setup available':'Not verified';
  find('#browser-stage-profile').textContent=record?.connected===true?'Recent browser session only':'Not verified';
  find('#browser-stage-connection').textContent=record?.verificationFailed?'Check failed':record?.connected===true?'Recently verified':record?.state==='repair-required'?'Repair required':
   currentRegistration(record,item)?'Connector registered; unverified':'Not verified';
 }
 const setStatus=(message,state='neutral')=>showStatus(status,message,state);
 const setFeedback=(message,state='neutral')=>showStatus(find('#browser-setup-feedback'),message,state);
 const setArtifactStatus=(message,state='neutral')=>showStatus(artifactStatus,message,state);
 function statusForSelection(){
  const choice=active(), record=statuses.get(browser.value), item=prepared.get(browser.value);
  const phase=setupStates.get(browser.value);
  if(!choice)return setStatus('No supported browser was found. You can still prepare the extension manually.');
  if(choice.detectionUnavailable===true)return setStatus('Automatic detection is unavailable on this platform. Choose the manual setup route.');
  if(unavailable(choice))return setStatus('Installation not detected. Install this browser before setting up its extension.');
  if(cannotSetUp(choice,record))return setStatus(unsupportedMessage(choice));
  if(record?.verificationFailed)return setStatus('Could not verify the browser connection. Check connection again.','warning');
  if(record?.connected===true)return setStatus('Browser connection verified.','success');
  if(record?.state==='repair-required')return setStatus('The desktop connector needs repair. Run setup again.','warning');
  if(phase==='awaiting-browser')return setStatus('Finish installing in your browser, then test the desktop connection.');
  if(currentRegistration(record,item))return setStatus('Desktop connector ready. Browser connection not yet verified.');
  if(item?.directory)return setStatus('Extension files are ready. Browser approval is still required.');
  if(choice.id==='manual')return setStatus('Prepare the extension for a manual installation.');
  return setStatus('Setup required.');
 }
 function toggleControls(){
  const choice=active(), item=prepared.get(browser.value), record=statuses.get(browser.value);
  if(d.dataset.browserChoice!==String(choice?.id||'')){stageDetails.open=false;recovery.open=false}
  const phase=setupStates.get(browser.value), hasSetup=!!(api?.SetupBrowserExtension||api?.PrepareBrowserExtension);
  const unsupported=cannotSetUp(choice,record);
  const page=unsupported?'':item?.page||choice?.setupURL||choice?.page||'';
  d.dataset.browserChoice=choice?.id||'';
  browser.disabled=loading||busy||!choices.length;
  refreshButton.disabled=loading||busy||!api?.BrowserSetupChoices;
  updateStages(choice,record,item);
  browser.dispatchEvent(new Event('ywd:select-refresh'));
  button.disabled=loading||busy||!choice||!hasSetup||unsupported;
  button.textContent=record?.connected===true?'Done':
   api?.BrowserSetupStatus&&record?.state!=='repair-required'&&(phase==='awaiting-browser'&&(!record||record.registered)||currentRegistration(record,item)||record?.verificationFailed)?'Check connection':
   choice?.id==='manual'?'Prepare extension folder':'Set up extension';
  manualButton.disabled=loading||busy;
  manualButton.setAttribute('aria-expanded',String(showManual));
  if(showManual && d.dataset.manualVisible!=='true'){stageDetails.open=false;recovery.open=false;}
  d.dataset.manualVisible=String(showManual);
  instructions.hidden=!showManual;
  copy.disabled=unsupported||busy||!item?.directory||!api?.CopyBrowserSetupPath;
  reveal.hidden=unsupported||!item?.directory||!api?.RevealBrowserExtensionFolder;
  reveal.disabled=busy;
  reopen.hidden=!page||!api?.OpenBrowserForExtensionSetup;
  reopen.disabled=busy;
  addressHelp.hidden=!page;
  address.value=page;address.title=page;
  copyAddress.disabled=busy||!page;
  directoryHelp.hidden=unsupported||!item?.directory;
  directory.value=item?.directory||'';directory.title=directory.value;
  localSteps.hidden=unsupported||!item?.directory||record?.connected===true;
  next.hidden=!localSteps.hidden&&record?.connected!==true;
  recovery.hidden=!api?.OpenBrowserExtensionGuide&&!api?.RevealBrowserExtensionFolder&&!api?.OpenBrowserForExtensionSetup&&!api?.InspectPortableBrowser;
  portable.hidden=!api?.InspectPortableBrowser||(choice?.id!=='manual'&&choice?.id!=='other');
  portable.disabled=busy;
  prepareManual.hidden=true; // The main setup action already prepares the supported extension.
  prepareManual.disabled=busy;
  next.textContent=choice?.detectionUnavailable===true?'Automatic detection is unavailable here. Choose the manual route.':unavailable(choice)?'Installation not detected in a recognized location.':
    unsupported?unsupportedMessage(choice):
    item?.directory?(record?.connected===true?'Connection verified. Use these details only if setup needs repair.':choice?.name+' — finish the browser’s local extension setup.'):
    currentRegistration(record,item)?'The connector is registered. Check the browser connection before repairing setup.':
    choice?.id==='manual'?'Choose Prepare extension folder first.':'Choose Set up extension first to prepare the bundled extension.';
  help.hidden=!api?.OpenBrowserExtensionGuide;
  artifact.hidden=record?.artifactReview!==true||!api?.ReviewBrowserArtifactOffer;
  artifactApprove.disabled=busy;
  artifactCopy.disabled=busy;
  artifactPrepare.hidden=!api?.PrepareReviewedBrowserArtifact;
  artifactPrepare.disabled=busy||artifactPrepared||!artifactReply.value;


 }
 function saveChoice(){
  if(!browser.value)return;
  selection=browser.value;
  try { localStorage.setItem(storageKey,selection); } catch {}
 }
 async function verify({report=false}={}){
  const id=browser.value, version=revision;
  if(!id||id==='manual'||unavailable(active())||!d.open||!api?.BrowserSetupStatus)return;
  if(checking?.id===id&&checking?.version===version)return checking.promise;
  const promise=(async()=>{
   try {
    const current=await api.BrowserSetupStatus(id);
    if(!d.open||browser.value!==id||revision!==version)return;
    if(!current)throw new Error('No current connection status returned');
    if(current){
     let available=false;
     try {available=!!(current.connected===true&&await api?.BrowserArtifactReviewAvailable?.(id));}catch{}
     if(!d.open||browser.value!==id||revision!==version)return;
     current.artifactReview=available;
     const previouslyConnected=statuses.get(id)?.connected===true;
     statuses.set(id,current);
     if(current.connected===true&&!previouslyConnected)showManual=false;
     if(current.state==='setup-required'||current.state==='repair-required'||current.connected===true)setupStates.delete(id);
    }
    if(report||current?.connected===true||!busy)statusForSelection();
    toggleControls();
   } catch(e) {
    if(d.open&&browser.value===id&&revision===version){
     // A failed refresh cannot establish a live connection. Retain only the
     // registration fact, never a previously successful connection receipt.
     const previous=statuses.get(id);
     statuses.set(id,{registered:previous?.registered===true,verificationFailed:true});
     clearArtifact();
     setStatus('Could not verify the browser connection: '+errorText(e),'warning');
     toggleControls();
    }
   }
  })();
  checking={id,version,promise};
  try { await promise; } finally { if(checking?.promise===promise)checking=null; }
 }
 function manualChoice(){
  return {id:'manual',name:'Manual setup'};
 }
 async function refresh(){
  const version=++revision;
  loading=true;
  choices=[];
  statuses.clear();
  setupStates.clear();
  clearArtifact();
  browser.replaceChildren();
  setStatus('Checking for browsers…');
  toggleControls();
  try{
   const detected=(await api?.BrowserSetupChoices?.()||[]).filter(c=>c?.id&&c?.name);
   if(version!==revision||!d.open)return;
   choices=[...detected.filter(c=>c.id!=='manual'&&!unavailable(c)),
    ...detected.filter(unavailable), detected.find(c=>c.id==='manual')||manualChoice()];
   for(const choice of choices){
    const option=document.createElement('option');
    option.textContent=choice.detectionUnavailable===true?choice.name+' — Detection unavailable':unavailable(choice)?choice.name+' — Not detected':choice.name;
    option.value=choice.id;
    browser.append(option);
   }
   if(choices.some(c=>c.id===selection))browser.value=selection;
   else browser.value=choices.find(c=>c.preferred===true&&!unavailable(c))?.id||choices.find(c=>c.id!=='manual'&&!unavailable(c))?.id||'manual';
   statusForSelection();
  }catch(e){if(version===revision)setStatus('Could not check installed browsers: '+errorText(e),'warning')}
  finally{if(version===revision){loading=false;toggleControls();void verify()}}
 }
 window.openYwdBrowserSetup=()=>{
  if(d.open)return;
  focusFrom=document.activeElement;
  showManual=false;
  stageDetails.open=false;
  recovery.open=false;
  find('.browser-setup-body').scrollTop=0;
  setFeedback('');
  d.showModal();
  void refresh();
 };
 browser.addEventListener('change',()=>{
  revision++;
  clearArtifact();
  setFeedback('');
  showManual=false;
  find('.browser-setup-body').scrollTop=0;
  saveChoice();
  statusForSelection();
  toggleControls();
  void verify();
 });
 async function act(working, fn, fallback, report=setStatus){
  if(busy||loading)return;
  busy=true;report(working);toggleControls();
  try{await fn()}catch(e){report(fallback(e),'warning')}
  finally{busy=false;toggleControls()}
 }
 button.addEventListener('click',()=>{
  const choice=active(), id=choice?.id;
  const record=statuses.get(id), item=prepared.get(id);
  if(!id||cannotSetUp(choice,record))return;
  if(record?.connected===true){d.close();return;}
  if(api?.BrowserSetupStatus&&record?.state!=='repair-required'&&(setupStates.get(id)==='awaiting-browser'&&(!record||record.registered)||currentRegistration(record,item)||record?.verificationFailed)){
   void act('Checking the browser connection…',()=>verify({report:true}),e=>errorText(e));
   return;
  }
  void act('Preparing browser integration…',async()=>{
   const result=api?.SetupBrowserExtension&&id!=='manual'?
    await api.SetupBrowserExtension(id):await api?.PrepareBrowserExtension?.(id);
   if(!result)throw new Error('the browser did not return setup details');
   if(result.directory)prepared.set(id,result);
   if(result.state)setupStates.set(id,result.state);
   if(result.state==='awaiting-browser'){
    setStatus('Finish installing in your browser, then test the desktop connection.');
   }else if(result.state==='native-ready'&&result.opened){
    setupStates.set(id,'awaiting-browser');
    showManual=true;
    statusForSelection();
    setFeedback('Address copied. Paste it into the browser address bar and press Enter.');
   }else if(result.state==='manual-required'||result.directory){
    showManual=true;
    setStatus(result.nativeHandoff?'Desktop connector ready. Browser connection not yet verified.':'Extension files are ready. Browser approval is still required.');
   }else{
    setStatus('Browser setup started. Browser connection not yet verified.');
   }
   if(result.state==='repair-required')setStatus('The desktop connector needs repair. Run setup again.','warning');
   saveChoice();
   void verify();
  },e=>'Could not set up browser integration: '+errorText(e));
 });
 copy.addEventListener('click',()=>act('Copying folder path…',async()=>{
  await api.CopyBrowserSetupPath(directory.value);
  setFeedback('Folder path copied.');
 },()=>{directory.focus();directory.select();return 'Select and copy the folder path manually.'},setFeedback));
 reveal.addEventListener('click',()=>act('Opening folder…',async()=>{
  await api.RevealBrowserExtensionFolder();setFeedback('Prepared folder opened.');
 },e=>errorText(e)+'. Try copying the folder path.',setFeedback));
 copyAddress.addEventListener('click',()=>act('Copying Extensions address…',async()=>{
  if(api?.CopyBrowserExtensionsAddress)await api.CopyBrowserExtensionsAddress(browser.value);
  else if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(address.value);
  else throw new Error('clipboard unavailable');
  setFeedback('Extensions address copied. Paste it into the browser address bar.');
 },()=>{address.focus();address.select();return 'Copy the selected Extensions address manually.'},setFeedback));
 reopen.addEventListener('click',()=>act('Copying address and opening browser…',async()=>{
  await api.OpenBrowserForExtensionSetup(browser.value);
  setFeedback('Address copied. Paste it into the browser address bar and press Enter.');
 },()=> 'Open the selected browser manually, then copy and paste the Extensions address.',setFeedback));
 prepareManual.onclick=()=>act('Preparing browser integration…',async()=>{
  const id=browser.value, result=await api.PrepareBrowserExtension(id);
  if(!result?.directory)throw new Error('the prepared folder was not returned');
  prepared.set(id,result);
  statusForSelection();
 },e=>'Could not set up browser integration: '+errorText(e));
 portable.onclick=()=>act('Checking portable browser…',async()=>{
  const result=await api.InspectPortableBrowser();
  if(!result?.name)return statusForSelection();
  setStatus(result.name+': '+(result.installMode==='signed-xpi-unavailable'?
    'A signed Firefox extension is not available.':'Open the portable browser manually to continue.'));
 },e=>'Could not identify the portable browser: '+errorText(e));
 artifactApprove.onclick=()=>act('Reviewing the exact browser artifact…',async()=>{
  artifactReply.value='';artifactReplyRow.hidden=true;artifactPrepared=false;
  const receipt=await api.ReviewBrowserArtifactOffer(browser.value,artifactCode.value,artifactHash.value,artifactSize.value);
  if(!receipt){setArtifactStatus('Review cancelled. Your browser download was not changed.');return}
  artifactReply.value=receipt;
  artifactReplyRow.hidden=false;
  setArtifactStatus('Desktop review approved. Copy the response into the same browser profile.','success');
  // The dialog may still be scrolled to the approval button after Win32 returns.
  // The response is the next user action; bring it into view without exposing it.
  artifactReply.focus();
 },e=>errorText(e),setArtifactStatus);
 artifactPrepare.onclick=()=>act('Checking one protected metadata response…',async()=>{
  await api.PrepareReviewedBrowserArtifact(browser.value,artifactCode.value,artifactReply.value);
  artifactPrepared=true;
  setArtifactStatus('Prepared. Browser still owns the download.','success');
 },e=>errorText(e),setArtifactStatus);
 artifactCopy.onclick=()=>act('Copying desktop review response…',async()=>{
  await navigator.clipboard.writeText(artifactReply.value);
  setArtifactStatus('Review response copied. Paste it into the browser review tab.');
 },()=>{artifactReply.focus();artifactReply.select();return 'Copy the selected review response manually.'},setArtifactStatus);
 refreshButton.onclick=()=>{if(!busy&&!loading){setFeedback('');void refresh()}};
 manualButton.onclick=()=>{showManual=!showManual;toggleControls()};
 help.onclick=()=>api?.OpenBrowserExtensionGuide?.();
 find('[data-browser-close]').onclick=()=>{if(!busy)d.close()};
 d.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 d.addEventListener('close',()=>{revision++;loading=false;clearArtifact();if(focusFrom?.isConnected)focusFrom.focus()});
 window.addEventListener('focus',()=>{if(d.open&&!loading&&!busy)void verify()});
 toggleControls();
})();
