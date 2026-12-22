# Releasing

Releases use stable `X.Y.Z` versions. `wails.json` is the source of the application version; the workflow injects it into the Go app and uses it for the Windows and Linux package names.

1. Update `info.productVersion` in `wails.json` (for example, `0.4.2`).
2. Add release notes at `docs/release-X.Y.Z.md` for the same version.
3. Commit and merge those changes to the repository's default branch (`main` or `master`).
4. Create and push the matching version tag from that merged commit: `git tag vX.Y.Z` then `git push origin vX.Y.Z`.

Branch pushes and pull requests to `main` or `master` run Linux engine/UI checks and Windows downloader tests only. A matching version-tag push runs those checks first, then builds the Windows Setup and Portable executables and a Debian package for Debian 12+/Ubuntu 22.04+ amd64 in parallel. The release job verifies the assets, writes `SHA256SUMS.txt`, and publishes all packages with the matching release notes. A tag that differs from `wails.json`, uses a non-stable version, or has no matching notes file fails before packaging.

No custom repository secrets are required. The release job uses GitHub's automatically provided `GITHUB_TOKEN` with `contents: write`; all other jobs keep the repository's read-only token permission.

## Exact-build publication for v0.6.0

Do not publish the tag through the ordinary build-and-release job. The next-generation candidate workflow builds Windows and Linux packages on the development branch and runs separate, proportionate native acceptance jobs. The explicit licensed-media workflow independently verifies the supported live path. No new two-hour endurance cycle is required.

After all acceptance criteria and applicable reviews are satisfied, deliver the exact-candidate final ZIP to the owner **before** publication. Preserve its SHA-256. Merge the exact tested commit to main without substituting newly rebuilt artifacts. Dispatch **Publish a verified candidate** on main with the successful candidate run ID, its exact commit SHA, the exact successful authorized-media run ID and the delivered ZIP's SHA-256. The workflow refuses missing or skipped acceptance lanes, requires both package receipts for the same commit and run, stages a draft, compares downloaded draft bytes and verifies the public update manifest. Existing public tags and release assets are never overwritten.

A successful workflow alone cannot establish untested UX, source support, or that the owner actually received the ZIP. The operator must independently verify those release conditions before dispatch.
