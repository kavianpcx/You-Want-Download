import { collectLinks } from './links.js';

const list = document.querySelector('#links');
const status = document.querySelector('#status');
const send = document.querySelector('#send');
const selected = new Set();
const id = location.hash.slice(1);

async function show() {
  const { ywdReview } = await chrome.storage.session.get('ywdReview');
  if (!id || ywdReview?.id !== id) {
    status.textContent = 'This request is no longer available. Select a link and use the browser menu again.';
    return;
  }

  const { links } = collectLinks(ywdReview.links.join('\n'));
  const limited = ywdReview.limited;
  status.textContent = !links.length
    ? 'No supported links found. Select plain HTTP(S) links or right-click a link.'
    : ywdReview.directFallback ? 'Could not reach desktop review. Try sending again or copy the link for desktop.'
    : limited ? 'Only the first 20 supported links are shown.' : 'Ready to send for review or copy.';
  send.disabled = !links.length;
  for (const link of links) {
    const entry = document.createElement('li');
    const label = document.createElement('label');
    const check = document.createElement('input');
    const address = document.createElement('span');
    check.type = 'checkbox';
    check.checked = true;
    address.textContent = link;
    address.dir = 'ltr';
    selected.add(link);
    check.addEventListener('change', () => {
      if (check.checked) selected.add(link);
      else selected.delete(link);
      send.disabled = !selected.size;
    });
    label.append(check, address);
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Copy link for desktop';
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(link);
        status.textContent = 'Copied. Open You Want Download and review the link in Add.';
      } catch {
        status.textContent = 'Clipboard access failed. Select and copy the displayed link manually.';
      }
    });
    const actions = document.createElement('div');
    actions.className = 'link-actions';
    actions.append(button);
    if (ywdReview.directFallback) {
      const open = document.createElement('a');
      open.href = link;
      open.target = '_blank';
      open.rel = 'noopener noreferrer';
      open.textContent = 'Open in browser';
      actions.append(open);
    }
    entry.append(label, actions);
    list.append(entry);
  }
}
send.addEventListener('click', async () => {
  const links = [...selected];
  if (!links.length) return;
  send.disabled = true;
  try {
    const response = await chrome.runtime.sendNativeMessage('com.you_want_download.browser', { links });
    if (!response?.ok) throw new Error('Inbox rejected the links');
    status.textContent = 'Sent for review. Switch to You Want Download, or open it within 15 minutes. No download has started.';
  } catch {
    status.textContent = 'Could not reach the optional desktop helper. Use Copy link for desktop, or check the native helper setup.';
  } finally {
    send.disabled = !selected.size;
  }
});
show().catch(() => { status.textContent = 'Could not load this request. Retry from the browser menu.'; });
