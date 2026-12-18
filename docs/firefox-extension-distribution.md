# Firefox extension: local distribution and verification

The Firefox package uses the shared extension code and assets, with a Firefox-specific
Manifest V3 event page and a separate, stable Firefox add-on ID:
`browser-extension@you-want-download.kavianpcx.github.io`. The existing Chromium
extension ID and package are unchanged.

## Build and check

From the repository root:

```sh
python3 scripts/build-firefox-extension.py --output /tmp/ywd-firefox
python3 tests/firefox_extension_package_test.py
```

The reproducible `You-Want-Download-<version>-Firefox-UNSIGNED.zip` is a signing
input, **not an installable release package**. Extract it into an empty development
directory to run Mozilla's `web-ext lint` and `web-ext run` with a disposable Firefox
profile. A temporary development install disappears after restart; it is not evidence
of installation, updating, or reconnection with a signed production package.

Minimum Firefox desktop target is 140. Android is not enabled. This is a compatibility floor, **not** a claim that
every Firefox release or derivative at that version has been tested. Firefox uses
an event page in Manifest V3, not Chromium's service worker. The manifest declares
website activity transmission: the extension sends links the user chooses to the
desktop application's local native messaging host. It does not declare any telemetry
collection. Firefox's built-in disclosure is available at the selected minimum.

## Zero-cost signed distribution

Submit the ZIP through a project-controlled Mozilla Add-ons account using the
**on your own / unlisted** distribution option. Mozilla must review and sign it.
Only the resulting signed XPI should be offered to end users. The official process
does not require a public listing. This branch does not submit anything, store AMO
credentials, or claim a signed package is available.

After a signed artifact is available, distribute the exact signed bytes with the
reviewed desktop package or on a project-controlled HTTPS release URL. For a local
package, use Firefox's Add-ons Manager → Install Add-on From File, or a separately
verified supported browser-mediated flow. Firefox retains its own confirmation.
Do not enable enterprise policy, change extension-signing settings, or install into
a user's profile by writing browser state. Setup cannot claim Connected until the
extension has actually contacted the native host.

For automatic updates, use Mozilla's documented `update_url` mechanism with a
project-controlled HTTPS update feed and only publish a higher, signed version with
reviewed provenance. No feed URL is configured until its owner and release workflow
are approved; a new local signed package can otherwise be installed through Firefox.
Include native compatibility testing and SHA-256 evidence for the exact published
XPI, not the unsigned ZIP. Supply `--update-url` at build time only after the actual
HTTPS feed is approved and ready; it must return Mozilla's self-hosted update manifest,
not an unsigned archive.

## Native messaging

Firefox's host manifest uses `allowed_extensions` with the exact Gecko ID above.
It must not reuse Chromium's `allowed_origins` syntax. Register only the
application-owned manifest and absolute executable path in Firefox's supported host
location. Verify the exchange by the extension action and a genuine native desktop
review through a disposable profile.

## References

- [Mozilla self-distribution](https://extensionworkshop.com/documentation/publish/self-distribution/)
- [Mozilla signing overview](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/)
- [Firefox background manifest](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/manifest.json/background)
- [Firefox native messaging](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/Native_messaging)
- [Firefox built-in data consent](https://extensionworkshop.com/documentation/develop/firefox-builtin-data-consent/)
