import { access, readFile } from 'node:fs/promises';
for (const file of ['dist/index.html','dist/styles.css','dist/download-list.css','dist/app.js','dist/file-icons.js','dist/queues.js','dist/queues.css','dist/paste.css','dist/paste.js','dist/browser-setup.js','dist/updates.js','dist/updates.css','dist/appearance.js','dist/appearance-controls.css','dist/appearance.css','dist/theme-tokens.css','dist/localization.js','dist/properties-companion.css','dist/properties-companion.js','dist/locale-copy.js','dist/pink-brand.svg','dist/pink-pointer.svg','dist/application-brand.css','dist/application-brand.png']) await access(file);
// The packaged Windows icon source is canonical. Don't ship a stale web copy.
const officialBrand = await readFile('../build/appicon.png');
const browserBrand = await readFile('../browser-extension/appicon.png');
const contentScript = await readFile('../browser-extension/selection-button.js', 'utf8');
if (!officialBrand.equals(browserBrand) ||
    !officialBrand.equals(await readFile('dist/application-brand.png')) ||
    !contentScript.includes('const officialBrandPNG="' + officialBrand.toString('base64') + '"')) {
  throw new Error('Packaged, desktop and browser app branding must match build/appicon.png byte-for-byte');
}
console.log('Static desktop frontend validated; no bundler or runtime dependencies.');
