import { access } from 'node:fs/promises';
for (const file of ['dist/index.html','dist/styles.css','dist/download-list.css','dist/app.js','dist/queues.js','dist/queues.css','dist/paste.css','dist/paste.js','dist/browser-setup.js','dist/updates.js','dist/updates.css','dist/appearance.js','dist/appearance-controls.css','dist/appearance.css','dist/theme-tokens.css','dist/localization.js','dist/locale-copy.js','dist/pink-brand.svg','dist/pink-pointer.svg']) await access(file);
console.log('Static desktop frontend validated; no bundler or runtime dependencies.');
