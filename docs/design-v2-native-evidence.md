# Final V2 Windows review evidence

This is a disposable QA executable from the normal Wails/WebView2 assets, not an installer or a release. Reviewer instrumentation is loaded only by the QA workflow. Local fixture files and range HTTP traffic are used for visual consistency; controlled update-response states are labelled and do not install anything.

- **Functional evidence:** the Native Windows run checks Original → V2 → Original while a range-capable transfer is active, paused history preservation, exact SHA-256, native fallback, loopback queue start/stop, retry, and grouped browser selection. Pure/Chromium regression coverage remains separate.
- **Visual evidence:** inspect the PNGs and `computed-layout.json` from the exact Windows run. The latter records visible geometry, CSS font family/size/weight/line-height, padding, colors, row/sidebar/control widths, text overflow, CSS zoom, device-pixel ratio, and a sampled solid-color contrast ratio. The CSS stack is not a glyph-level font-resolution report; gradients and shadow effects are not part of the contrast calculation.
- **Limits:** only the measured hosted DPI was exercised; not 125/150/200% Windows scaling, multi-monitor movement, restore geometry across monitors, or the Snap Layout flyout. UI Automation and computed contrast are samples, not a full screen-reader or accessibility certification. Any absent or failed requested capture is not verified.

- **Additional fixture limits:** updater cases do not fetch or launch an installer. Invalid URLs are rejected before native browser review and are shown in Add URL instead. Downloads package parents expand, but are not independent selected transfers; evidence covers a member and native group checkbox. Proxy captures verify real settings persistence and reset with a loopback-only value, not connectivity.

## Premium visual follow-up

Native QA records hover, context actions, a long multilingual filename and error details, disabled Quick Add actions, empty library and unmatched search, plus actual primary-screen frames and layout JSON at available runner sizes. GIFs sample the native Wails/WebView window; they are silent, roughly seven frames per second, and cannot establish animation cadence. If the hosted account permits changing Windows client-area animations, QA reads WebView's live media query, then restores the previous OS preference. A platform or media-query refusal is reported as an unverified limit, not a pass. No general accessibility, multi-monitor, or DPI claims are made.
