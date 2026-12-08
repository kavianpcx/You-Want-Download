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
