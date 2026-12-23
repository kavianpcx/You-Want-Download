'use strict';

window.createUpdateControls = ({api, preview, task, getVersion}) => {
 const byId = id => document.getElementById(id);
 const status = byId('update-status'), current = byId('update-current');
 const updateScreen=byId('updates-screen');
 const visualState = state => {if(updateScreen)updateScreen.dataset.updateState=state};
 visualState('idle');
 const check = byId('check-update'), install = byId('install-update');
 // Reserve the localized install button's layout before offering an update.
 // A background response must not put Install under a pointer on Check or
 // Open releases. The sizing element is never visible, focusable or clickable.
 const installSlot = document.createElement('span');
 installSlot.className = 'update-install-slot';
 const installReserve = document.createElement('span');
 installReserve.className = 'primary-btn update-install-reserve';
 installReserve.setAttribute('aria-hidden', 'true');
 for (const child of install.children) installReserve.append(child.cloneNode(true));
 installReserve.querySelector('span').textContent = 'Download and install';
 // Original keeps Open releases in this row. Put the empty install slot
 // last so it never separates two currently actionable buttons.
 install.parentElement.append(installSlot);
 installSlot.append(installReserve, install);
 const card = byId('update-notice'), title = byId('update-notice-title');
 const message = byId('update-notice-message'), live = byId('update-notice-live');
 const yes = byId('update-notice-yes'), no = byId('update-notice-no');
 const meters = ['update-progress', 'update-notice-progress'].map(id => ({
  root: byId(id), bar: byId(id+'-bar'), label: byId(id+'-label')
 }));
 const seen = new Set();
 let choice = null, busy = false, autoStarted = false, closing = false, installing = false, restoreFocus = null;
 const availableVersion = info => info?.status === 'available' && typeof info.version === 'string';
 const eligible = info => availableVersion(info) && info.canInstall;
 const controls = () => {
  check.disabled = busy || closing;
  install.hidden = !eligible(choice);
  install.disabled = busy || closing || install.hidden;
  // Original keeps the same check action but installs have clear priority.
  // V2's existing visual state observer provides its own presentation.
  if (document.documentElement.dataset.interfaceDesign !== 'v2') {
   check.classList.toggle('primary-btn', install.hidden);
   check.classList.toggle('secondary-btn', !install.hidden);
  }
  for (const button of [yes, no]) button.setAttribute('aria-disabled', String(busy || closing));
  yes.hidden = !availableVersion(choice) || closing;
  yes.textContent = eligible(choice) ? 'Update now' : 'Open releases';
 };
 const describe = info => {
  const available = info?.status === 'available';
  visualState(available ? (info.canInstall ? 'available' : 'unsupported') : info?.status === 'current' ? 'current' : info?.status === 'newer' ? 'newer' : 'unreachable');
  if(updateScreen){
   if(available)updateScreen.dataset.availableVersion=info.version;
   else delete updateScreen.dataset.availableVersion;
  }
  current.textContent = 'v' + getVersion() + (available && document.documentElement.dataset.interfaceDesign!=='v2' ? ' · available ' + info.version : '');
  // A published release record is not a verified executable or signing receipt.
  if(available&&info.canInstall){status.textContent='Package integrity will be checked before installation. This does not establish a trusted publisher signature.';return;}
  status.textContent = info?.message || 'Could not check for updates. Try again.';
  if (available && !info.canInstall) status.textContent += (info.message ? ' ' : '') + 'Use Open releases for this installation.';
 };
 const hide = () => {
  const focused = card.contains(document.activeElement);
  card.hidden = true;
  live.textContent = '';
  if (focused && restoreFocus?.isConnected && restoreFocus !== document.body) restoreFocus.focus();
  restoreFocus = null;
 };
 const offer = info => {
  if (!availableVersion(info) || seen.has(info.version)) return;
  seen.add(info.version);
  restoreFocus = document.activeElement;
  title.textContent = 'Update ' + info.version + ' is available';
  message.textContent = eligible(info) ? 'Finish or pause active downloads before updating. The app will restart.' : 'Download it from the official release page.';
  card.hidden = false;
  // This is a best-effort native mirror for a hidden/minimized window. The
  // card remains the sole place to give install consent and see progress.
  Promise.resolve().then(() => api.NotifyBackgroundUpdate?.()).catch(() => {});
  live.textContent = title.textContent + '. Choose ' + (eligible(info) ? 'Update now' : 'Open releases') + ' or Not now.';
 };
 const checkRelease = async manual => {
  if (busy || closing || (!manual && !card.hidden)) return;
  busy = true;
  if (manual) {
   visualState('checking');
   hide();
   choice = null;
   status.textContent = 'Checking for releases…';
  }
  controls();
  try {
   // Background checks are quiet on temporary network errors and never install anything.
   const info = manual ? await task('CheckUpdate') : await api.CheckUpdate();
   choice = info || null;
   describe(info);
   if (!manual) offer(info);
  } catch {
   choice = null;
   describe(null);
  } finally { busy = false; controls(); }
 };
 const showProgress = ({phase,downloaded,total}={}) => {
  const hasTotal = Number.isSafeInteger(total) && total > 0;
  const bytes = hasTotal && Number.isSafeInteger(downloaded) ? Math.min(total, Math.max(0, downloaded)) : 0;
  const percent = hasTotal ? Math.floor(bytes / total * 100) : null;
  visualState(phase === 'verifying' ? 'verifying' : 'downloading');
  const text = phase === 'verifying' ? 'Download complete. Verifying package…'
   : percent == null ? 'Starting update download…' : 'Downloading update · ' + percent + '%';
  for (const {root, bar, label} of meters) {
   root.hidden = false;
   label.textContent = text;
   if (hasTotal) { bar.max = total; bar.value = bytes; }
   else { bar.removeAttribute('value'); }
  }
 };
 if (!preview) window.runtime?.EventsOn?.('update:progress', progress => {
   if (installing && (progress?.phase === 'downloading' || progress?.phase === 'verifying')) showProgress(progress);
 });
 const installRelease = async () => {
  if (busy || closing || !eligible(choice)) return;
  busy = true;
  installing = true;
  showProgress();
  controls();
  const setStatus = text => {
   status.textContent = text;
   if (!card.hidden) { message.textContent = text; live.textContent = text; }
  };
  setStatus('Downloading and verifying the update…');
  try {
   const info = await task('InstallUpdate');
   setStatus(info?.message || 'Could not prepare the update. Your current version was not changed.');
   if (info?.status === 'ready') {
    visualState('ready');
    closing = true;
    choice = null;
    setStatus(info.message || 'Update verified. Closing the app to install.');
    await task('WindowClose');
   } else {
    visualState('failure');
    if (info?.status === 'expired') choice = null;
   }
  } finally {
   installing = false;
   for (const {root} of meters) root.hidden = true;
   busy = false; controls();
  }
 };
 check.addEventListener('click', () => checkRelease(true));
 install.addEventListener('click', installRelease);
 yes.addEventListener('click', async () => {
  if (busy || closing || !availableVersion(choice)) return;
  if (eligible(choice)) await installRelease();
  else if (await task('OpenReleases') !== undefined) hide();
 });
 no.addEventListener('click', () => {
  if (busy || closing) return;
  // Do not repeat this offer in the same running session. A fresh launch checks again.
  hide();
 });
 card.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !busy && !closing) {
   event.preventDefault();
   event.stopPropagation();
   no.click();
  }
 });
 byId('visit-release').addEventListener('click', () => task('OpenReleases'));
 return {
  startAuto(enabled) {
   if (!enabled || preview || autoStarted || typeof api?.CheckUpdate !== 'function') return;
   autoStarted = true;
   setTimeout(() => checkRelease(false), 1800);
   setInterval(() => checkRelease(false), 60 * 60 * 1000);
  }
 };
};
