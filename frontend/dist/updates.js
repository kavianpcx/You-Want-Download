'use strict';

window.createUpdateControls = ({api, preview, task, getVersion}) => {
 const byId = id => document.getElementById(id);
 const status = byId('update-status'), current = byId('update-current');
 const check = byId('check-update'), install = byId('install-update');
 const card = byId('update-notice'), title = byId('update-notice-title');
 const message = byId('update-notice-message'), live = byId('update-notice-live');
 const yes = byId('update-notice-yes'), no = byId('update-notice-no');
 const dismissKey = 'ywd-dismissed-update';
 const seen = new Set();
 let choice = null, busy = false, autoStarted = false, closing = false, restoreFocus = null;
 const eligible = info => info?.status === 'available' && info.canInstall && typeof info.version === 'string';
 const controls = () => {
  check.disabled = busy || closing;
  install.hidden = !eligible(choice);
  install.disabled = busy || closing || install.hidden;
  for (const button of [yes, no]) button.setAttribute('aria-disabled', String(busy || closing));
  yes.hidden = !eligible(choice) || closing;
 };
 const describe = info => {
  const available = info?.status === 'available';
  current.textContent = 'v' + getVersion() + (available ? ' · available ' + info.version : '');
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
  if (!eligible(info) || seen.has(info.version)) return;
  try { if (localStorage.getItem(dismissKey) === info.version) return; } catch {}
  seen.add(info.version);
  restoreFocus = document.activeElement;
  title.textContent = 'Update ' + info.version + ' is available';
  message.textContent = 'Install now? The app will restart.';
  card.hidden = false;
  live.textContent = title.textContent + '. Choose Update now or Not now.';
 };
 const checkRelease = async manual => {
  if (busy || closing || (!manual && !card.hidden)) return;
  busy = true;
  if (manual) {
   hide();
   choice = null;
   status.textContent = 'Checking for releases…';
  }
  controls();
  try {
   // Background checks are quiet on temporary network errors and never install anything.
   const info = manual ? await task('CheckUpdate') : await api.CheckUpdate();
   if (manual || info?.status === 'available' || info?.status === 'current') {
    choice = info || null;
    describe(info);
   } else {
    // The backend clears its eligible offer on a failed check; clear stale UI consent too.
    choice = null;
   }
   if (!manual) offer(info);
  } catch {
   choice = null;
  } finally { busy = false; controls(); }
 };
 const installRelease = async () => {
  if (busy || closing || !eligible(choice)) return;
  busy = true; controls();
  const setStatus = text => {
   status.textContent = text;
   if (!card.hidden) { message.textContent = text; live.textContent = text; }
  };
  setStatus('Downloading and verifying the update…');
  try {
   const info = await task('InstallUpdate');
   setStatus(info?.message || 'Could not prepare the update. Your current version was not changed.');
   if (info?.status === 'ready') {
    closing = true;
    choice = null;
    setStatus(info.message || 'Update verified. Closing the app to install.');
    await task('WindowClose');
   } else if (info?.status === 'expired') choice = null;
  } finally { busy = false; controls(); }
 };
 check.addEventListener('click', () => checkRelease(true));
 install.addEventListener('click', installRelease);
 yes.addEventListener('click', installRelease);
 no.addEventListener('click', () => {
  if (busy || closing) return;
  // Manual update controls remain available; don't prompt for this same version again.
  if (eligible(choice)) { try { localStorage.setItem(dismissKey, choice.version); } catch {} }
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
