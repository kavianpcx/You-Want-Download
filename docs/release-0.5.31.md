## You Want Download 0.5.31

- An existing link or target filename now prompts before adding another copy. Cancel by default, keep a numbered copy, choose a different filename, or review a replacement link for an eligible unfinished download. A file already on disk is never overwritten.
- HTTPS supports correctly negotiated HTTP/2 and falls back to HTTP/1.1 where appropriate; the engine no longer parses an HTTP/2 reply as HTTP/1.x.
- If the server ignores a byte-range check and sends the full file, use that same response instead of redeeming the link again. For a failed row, **Retry with one connection** sends a normal request without a Range check.
- **Open link in browser** keeps any required sign-in or cookies inside the browser. The desktop app does not import cookies or pretend to be signed in.
