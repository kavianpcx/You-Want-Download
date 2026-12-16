## You Want Download 0.5.29

- On Play, a failed download can switch to a verified ordinary GET using its existing link even if a previous single-stream attempt saved partial data. The global connections preference and other jobs stay unchanged.
- The successful fallback GET is used to transfer the file without making a second full request, so single-use links are not consumed by a separate check.
- Recognizes malformed byte-range responses and selected multipart interruptions. Keeps the original segments and a saved partial prefix while a replacement transfers; incorrect responses and browser sign-in pages are never substituted for the file.
