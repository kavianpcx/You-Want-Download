export const MAX_LINKS = 200;
export const MAX_SELECTION = 524288;
const MAX_URL = 2048;

export function collectLinks(source) {
  const tokens = typeof source === 'string'
    ? (source.length <= MAX_SELECTION ? source.trim().split(/\s+/u) : null)
    : (Array.isArray(source) ? source : null);
  if (!tokens) return { links: [], limited: true };
  const links = new Map();
  for (const token of tokens) {
    if (typeof token !== 'string' || token.length > MAX_URL || !/^https?:\/\//i.test(token)
        || /[\u0000-\u0020\u007f\\]/u.test(token)) continue;
    try {
      const url = new URL(token);
      if (!url.hostname || url.username || url.password || url.href.length > MAX_URL) continue;
      if (links.has(url.href)) continue;
      if (links.size === MAX_LINKS) return { links: [...links.values()], limited: true };
      links.set(url.href, token); // Deduplicate equivalent URLs, but preserve the exact first address.
    } catch { /* Ignore malformed entries. */ }
  }
  return { links: [...links.values()], limited: false };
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

// Tab-opt-in click capture is deliberately narrower than explicit link review.
// Signed/one-time query strings, fragments, and opaque endpoints stay in the
// browser. This is a conservative syntax filter, not proof of public access.
const SPLIT_ARCHIVE = /\.(?:7z|zip|rar)\.\d{3}$/i;
export function isInterceptableDirectClick(value) {
  if (!isInlineLink(value) || /[?#]/.test(value)) return false;
  const url = new URL(value);
  return !url.port && (FILE_PATH.test(url.pathname) || SPLIT_ARCHIVE.test(url.pathname));
}

// Automatic capture is intentionally narrower than selected-link review: the
// source must be the same authorized site, no signed/opaque query or fragment,
// unusual port, private-looking host, or cross-origin navigation.
export function isCaptureCandidate(value, pageURL) {
 if(!isInlineLink(value)||/[?#]/.test(value))return false;
 try{
  const url=new URL(value), page=new URL(pageURL);
  return !url.port&&url.origin===page.origin&&url.pathname!=='/'&&!page.username&&!page.password;
 }catch{return false;}
}
