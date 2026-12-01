# Releasing

Releases use stable `X.Y.Z` versions. `wails.json` is the source of the application version; the Windows installer and portable filename use that value.

1. Update `info.productVersion` in `wails.json` (for example, `0.4.2`).
2. Add release notes at `docs/release-X.Y.Z.md` for the same version.
3. Commit and merge those changes to `main`.
4. Create and push the matching version tag from that commit: `git tag vX.Y.Z` then `git push origin vX.Y.Z`.

The tag run first passes the Linux and Windows checks. It then builds the Windows Setup and Portable executables, generates `SHA256SUMS.txt`, and publishes those files with the matching release notes on GitHub Releases. A tag that differs from `wails.json`, uses a non-stable version, or has no matching notes file fails before packaging. The installer also fails if it is built without the version supplied by the workflow.

No custom repository secrets are required. The release job uses GitHub's automatically provided `GITHUB_TOKEN` with `contents: write`; all other jobs keep the repository's read-only token permission.
