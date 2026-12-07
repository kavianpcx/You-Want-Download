# Releasing

Releases use stable `X.Y.Z` versions. `wails.json` is the source of the application version; the workflow injects it into the Go app and uses it for the Windows and Linux package names.

1. Update `info.productVersion` in `wails.json` (for example, `0.4.2`).
2. Add release notes at `docs/release-X.Y.Z.md` for the same version.
3. Commit and merge those changes to the repository's default branch (`main` or `master`).
4. Create and push the matching version tag from that merged commit: `git tag vX.Y.Z` then `git push origin vX.Y.Z`.

Branch pushes and pull requests to `main` or `master` run Linux engine/UI checks and Windows downloader tests only. A matching version-tag push runs those checks first, then builds the Windows Setup and Portable executables and a Debian package for Debian 12+/Ubuntu 22.04+ amd64 in parallel. The release job verifies the assets, writes `SHA256SUMS.txt`, and publishes all packages with the matching release notes. A tag that differs from `wails.json`, uses a non-stable version, or has no matching notes file fails before packaging.

No custom repository secrets are required. The release job uses GitHub's automatically provided `GITHUB_TOKEN` with `contents: write`; all other jobs keep the repository's read-only token permission.
