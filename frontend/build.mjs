import { createHash } from 'node:crypto';
import { access, readFile } from 'node:fs/promises';
for (const file of ['dist/index.html','dist/styles.css','dist/download-list.css','dist/app.js','dist/file-icons.js','dist/queues.js','dist/queues.css','dist/paste.css','dist/paste.js','dist/next-batch-review.css','dist/browser-setup.js','dist/browser-setup.css','dist/updates.js','dist/updates.css','dist/appearance.js','dist/appearance-controls.css','dist/appearance.css','dist/theme-tokens.css','dist/localization.js','dist/properties-companion.css','dist/properties-companion.js','dist/locale-copy.js','dist/pink-brand.svg','dist/pink-pointer.svg','dist/application-brand.css','dist/application-brand.png']) await access(file);
// Desktop uses the approved square app icon. Browser surfaces intentionally
// use the approved flat mark, not a byte-identical square tile.
// The v0.6.2 follow-up appends a 20px native ICO resource; every prior
// encoded image frame is byte-identical to the reviewed P4 resources.
const approved = Object.freeze({
  '../build/appicon.png': '12b15eac2ccf4755cc01b2582fd93b5e071bc6fa36b965aae2ad58e1152e241a',
  '../build/windows/icon.ico': 'a5a0bff15709f2332c64f75f744a05ed573d1cfd3424fb2f4576aeab46dbb87f',
  '../build/windows/yd-installer.ico': '18af54284aa5788f299b377f46154a4325b05cdc29d75b6bf771cc5484d96632',
  '../build/windows/yd-uninstaller.ico': '35584b85d13f3f77250c9d20914d0d94f3751cc9705ed8525e340094598d02ff',
  '../browser-extension/appicon.png': '03dbaeb41cd0302fd9ec949c377cacd9135a77059a8958700b974bcfd706c66d',
  '../browser-extension/appicon-16.png': 'e5f167fe9d5778d77a8b5913548fd1b1b402a684fd04378060f2bb5077db4cfd',
  '../browser-extension/appicon-32.png': '4f94321822618ae6692a39edff391d42d30f10f27bece52bc4e3e53012a94cbf',
  '../browser-extension/appicon-48.png': 'e7c45a74a1865873ad17a206cf47268262b568ecb66aeff9b969f82d3acfb838',
  '../browser-extension/appicon-128.png': '3a7f378ccdf69df431525cd4b5de2661f4302997f85aad71520851d5ffe7e5ec',
});
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
for (const [file, hash] of Object.entries(approved)) {
  if (sha256(await readFile(file)) !== hash) throw new Error(`Approved Nova artwork changed: ${file}`);
}
const appBrand = await readFile('../build/appicon.png');
if (!appBrand.equals(await readFile('dist/application-brand.png'))) {
  throw new Error('Desktop view must use the exact approved application icon');
}
const contentScript = await readFile('../browser-extension/selection-button.js', 'utf8');
const floatingBrand = contentScript.match(/const officialBrandPNG="([A-Za-z0-9+\/=]+)"/)?.[1];
if (!floatingBrand || sha256(Buffer.from(floatingBrand, 'base64')) !== '3a7f378ccdf69df431525cd4b5de2661f4302997f85aad71520851d5ffe7e5ec') {
  throw new Error('Floating browser toolbar must use the exact approved flat mark');
}
console.log('Static desktop frontend and approved Nova artwork validated.');
