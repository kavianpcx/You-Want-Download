# You Want Download trust and compatibility preflight

This is a functional QA workstream, not a released v0.5.38 or a signature claim. Source baseline: public v0.5.37, production commit `76548ec592fe1343a4bc9615857b1393ba8690ce` (tag `271adee`, matching main tree `be6ce77`). Public binaries were not changed.

## What was observed

The exact public Setup and Portable assets matched the previously recorded public release checksums. Parsing each PE optional header showed an empty certificate-table directory (zero file offset and size). Neither binary contains an embedded Authenticode signature or trusted timestamp. This is not a Windows malware scan, a catalog-signature test, or a recording of the reported warning.

| Public asset | Bytes | SHA-256 |
| --- | ---: | --- |
| `You-Want-Download-0.5.37-x64-Setup.exe` | 6,792,061 | `43bbf4d0fe765c04aa5fe04fac0c8e90c213d80afa7096a90a5339ad584b52a6` |
| `You-Want-Download-0.5.37-Portable.exe` | 18,017,792 | `610702c7306083123240ef9019fbe646bd3cc3e0b37845633a9c27eba7e23941` |

An unsigned download is consistent with the reported blue unknown-application warning, but color alone does not distinguish [SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation), Smart App Control, or an endpoint antivirus alert. The owner supplied no exact warning text or detection name for this workstream. No Defender detection was confirmed, no file was submitted, and no Windows trust or security policy was changed. If an actual Defender detection is recorded, pair the exact file hash, engine/signature version, and detection name with [Microsoft's submission portal](https://www.microsoft.com/en-us/wdsi/filesubmission). Authenticode and reputation are distinct; a valid signature doesn't guarantee elimination of the warning. A checksum proves bytes match a reference, not publisher identity.

## SignPath application preparation (not submitted)

- Project: You Want Download, a public MIT-licensed desktop download manager, maintained at [kavianpcx/You-Want-Download](https://github.com/kavianpcx/You-Want-Download). Windows x64 setup and portable binaries already have a [public release](https://github.com/kavianpcx/You-Want-Download/releases/tag/v0.5.37) with user-facing documentation and uninstall support.
- Traceable baseline: [release workflow](https://github.com/kavianpcx/You-Want-Download/blob/76548ec592fe1343a4bc9615857b1393ba8690ce/.github/workflows/release.yml), [production run](https://github.com/kavianpcx/You-Want-Download/actions/runs/50082352233), and [postpublication public-asset updater test](https://github.com/kavianpcx/You-Want-Download/actions/runs/50086960675). Exact source and matching binary hashes are available. This is source-to-artifact traceability, not a claim of independent deterministic builds.
- Preliminary eligibility: plausible, not granted. The public MIT source, maintained releases, normal installer/uninstaller and documentation cover several public [SignPath conditions](https://signpath.org/terms). Before application, inventory Go modules, frontend and extension assets, NSIS payload, embedded upstream WebView2 bootstrapper and any DLLs. Verify third-party notices/system-library treatment with SignPath; do not make a blanket “all executable components can be signed by us” claim. Review the telemetry/privacy policy for actual update checks and user-selected network requests.
- Owner-controlled next steps: authentic maintainer/project verification, owner consent for applying, GitHub/SignPath MFA, explicit committer/reviewer/approver roles, and provider approval. Keep the application draft private until authorized; no account was created, identity supplied, certificate purchased, or provider acceptance claimed.
- Integration only if approved: restricted source/build policies and signing roles, pinned trusted workflow, reviewed metadata, SHA-256 Authenticode + timestamp. Sign owned inner binaries before packaging, then sign final Setup and any eligible delivered publisher-owned components according to provider and NSIS constraints. Make sure the generated uninstaller itself, not only Setup, is verifiable before claiming it was signed. Validate with Windows `Get-AuthenticodeSignature` and `signtool verify /pa /v` before rebuilding the final signed checksums and private updater test metadata. Final public checksums must be generated from the signed bytes. No production signing integration is enabled.

## Compatibility

The selected source declares Go 1.23.0 and Wails 2.10.1; Windows CI builds with Go 1.24 and WebView2. [Go 1.20 was the final major branch for the legacy desktop targets](https://go.dev/doc/go1.20#windows); [WebView2 109 was the final legacy runtime](https://blogs.windows.com/msedgedev/2022/12/09/microsoft-edge-and-webview2-ending-support-for-windows-7-and-windows-8-8-1/), no longer supported for security fixes. These are independent constraints. Installer launch alone is not support. Maintain modern TLS/trust requirements and do not bundle legacy WebView2. Windows APIs for icon/resource loading, UI, native registration, and updater need actual tests per support target.

| Desktop OS | QA installer opens | Installs | Main app | Downloads | Browser host |
| --- | --- | --- | --- | --- | --- |
| Windows 7 SP1 x64 | Untested | Unsupported with modern payload | Unsupported | Unsupported | Unsupported |
| Windows 8 / 8.1 x64 | Untested | Unsupported with modern payload | Unsupported | Unsupported | Unsupported |
| Windows 10 x64 | Untested in this workstream | Untested | Untested with target WebView2 | Untested | Untested |
| Windows 11 x64 | Untested in this workstream | Untested | Untested with target WebView2 | Untested | Untested |

If a future Legacy edition is authorized, prototype a maintained native renderer and compatible toolchain, confirm TLS/certificates, scope x64 separately from x86, and budget a separate compatibility/release/security matrix. A downgrade of the modern application is not proposed. Size, maintenance staffing, and genuine support are unverified until there is such a prototype. An unsupported-OS message for the new installer awaits Stage A approval and native proof that its standalone stub can display it.
