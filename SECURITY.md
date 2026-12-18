# Security policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately through [GitHub private vulnerability reporting](https://github.com/kavianpcx/You-Want-Download/security/advisories/new) if the option is available. If it is disabled, open [a GitHub issue](https://github.com/kavianpcx/You-Want-Download/issues) asking for a private reporting channel, without including exploit details.

Please include the affected version, platform, artifact name and SHA-256, expected versus observed behavior, and sanitized reproduction steps. Do **not** post private download URLs, credentials, signing tokens, cookies, user data or exploitable details in public issues. Coordinate disclosure with the maintainer. The latest stable release is the primary target for fixes; unpublished preview builds are not stable releases.

## Verifying a download

Obtain binaries from [official GitHub releases](https://github.com/kavianpcx/You-Want-Download/releases). When published, compare the SHA-256 against the release checksum for that exact file. This checks file integrity against the stated release value; it does not identify a publisher. Consult the release's signing status and the project's code signing policy for whether a particular Windows distribution is signed. Do not bypass SmartScreen, Defender or other Windows security controls.

If Windows flags a binary, send the exact warning or named detection, Windows version, URL and SHA-256 through the appropriate reporting channel. A reputation prompt or unknown publisher is not the same as a named antivirus detection.

## Maintainer response

Triage in private. Reproduce in an isolated environment, prepare a narrow fix, rerun affected tests, and disclose only after users can obtain fixes or mitigations. Treat signing-account, token, repository and CI compromise as release blockers: stop signing and publication, revoke affected access, preserve audit evidence, notify the provider where applicable, and rotate credentials before resuming.
