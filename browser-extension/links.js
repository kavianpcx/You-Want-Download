export const MAX_LINKS = 20;
export const MAX_SELECTION = 65536;
const MAX_URL = 2048;

export function collectLinks(source) {
  if (typeof source !== 'string' || source.length > MAX_SELECTION) return { links: [], limited: true };
  const links = new Set();
  for (const token of source.trim().split(/\s+/u)) {
    if (token.length > MAX_URL || !/^https?:\/\//i.test(token) || /[\u0000-\u0020\u007f\\]/u.test(token)) continue;
    try {
      const url = new URL(token);
      if (!url.hostname || url.username || url.password || url.href.length > MAX_URL) continue;
      if (links.has(url.href)) continue;
      if (links.size === MAX_LINKS) return { links: [...links], limited: true };
      links.add(url.href);
    } catch { /* Ignore malformed entries. */ }
  }
  return { links: [...links], limited: false };
}

// The inline page feature is restricted to public-looking HTTP(S) hosts.
// These are syntactic checks only: the extension resolves or contacts no host.
export function isInlineLink(value) {
  if (typeof value !== 'string' || value.length > MAX_URL || !/^https?:\/\//i.test(value)
      || /[\u0000-\u0020\u007f\\]/u.test(value)) return false;
  try {
    const url = new URL(value);
    const host = url.hostname.toLowerCase().replace(/\.$/, '');
    if (url.username || url.password || !host.includes('.') || /^\d+(?:\.\d+){3}$/.test(host)
        || host.startsWith('[') || /\.(?:localhost|local|internal|lan|home|localdomain|test|invalid|onion)$/.test(host)
        || host.endsWith('.home.arpa')) return false;
    return /\.[a-z][a-z0-9-]*$/i.test(host) && url.pathname.length > 1;
  } catch { return false; }
}

// No response inspection or interception of already-created downloads.
const FILE_PATH = /\.(?:7z|apk|avi|avif|bin|bmp|bz2|deb|dmg|doc|docx|epub|exe|flac|gif|gz|heic|ico|iso|jpe?g|m4a|m4v|mkv|mov|mp3|mp4|msi|msix|odp|ods|odt|ogg|pdf|png|ppt|pptx|rar|rpm|srt|tar|tgz|tiff?|vtt|wav|webm|webp|xls|xlsx|xz|zip|zst)$/i;

export function isInlineDirectFile(url, hasDownloadAttribute = false) {
  return isInlineLink(url) && (hasDownloadAttribute === true || FILE_PATH.test(new URL(url).pathname));
}
