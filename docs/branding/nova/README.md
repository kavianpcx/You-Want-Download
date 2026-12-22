# Approved You Want Download branding

Concept B is the approved YD mark for You Want Download. The nine source SVGs here are from the approved design package, with no geometry changes. The logo, project name, app identifier, download data location and existing extension key are independent; branding does not change installation or extension identity.

- Square app tile: `build/appicon.png` (also Linux desktop artwork), `build/windows/icon.ico`, and the matching `frontend/dist/application-brand.png` for Original, V2, Updates and native browser import. Windows shortcuts, installed-app listing, and Alt+Tab inherit the packaged executable icon.
- Browser: separate approved flat PNGs, with crisp action icons and an inline 128 px canvas source for the floating toolbar. No new browser permission, web-accessible resource or network request is needed.
- Setup / uninstall: separate exact approved ICOs in `build/windows/`. The installer bitmap is a 160 px rendition of the app icon composited onto the approved deep navy background, never stretched.
- System tray: 16/32/64 px approved light and dark tray PNGs converted pixel-for-pixel into the Win32 icon bitmap layout. Windows shell contrast determines the rendition; the full-color app icon is the fallback and is also retained for update notifications.

Build validation checks the approved SHA-256 hashes for the desktop and browser art and all three ICOs. Native tests exercise Windows HICON creation separately, including transparent monochrome resources. Artwork source and visual mockups are not native QA evidence; full-size Stage A PNGs stay out of the application bundle.

### Internal theme identities

The Windows executable, installer and external distribution retain the approved
master artwork. The title bar, sidebar and browser review window use six offline
SVG variants from `frontend/dist/application-brand-*.svg`. The same responsive
vector supplies compact and regular internal sizes without changing their layout.
The original raster remains the markup fallback. Pink (`cute`) and Pure Black
(`black`) retain their existing preference identifiers. External browser,
Windows file-type and third-party logos do not use these tokens.

Regenerate or validate the internal SVGs from the approved editable master with
`python3 scripts/generate_nova_internal_brand.py [--check]`. The generator keeps
both approved silhouette paths; surfaces, palette and selective details vary.
These six first-pass internal variants do not imply a complete replacement
internal glyph family or native small-size visual acceptance.
