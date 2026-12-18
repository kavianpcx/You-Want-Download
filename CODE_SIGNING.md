# Code signing policy

**Status:** Public Windows v0.5.37 and the functional Nova preview are unsigned. The project is preparing an application to the SignPath Foundation free open-source program. Neither sponsorship nor signing is in effect. SHA-256 checksums confirm artifact bytes, not publisher identity. Never bypass Windows trust warnings based on this page.

## Roles and controls

- Repository owner: [kavianpcx](https://github.com/kavianpcx), whose repository controls are distinct from any future SignPath account role. Exact signing approver/member roster and MFA are not yet confirmed.
- Authors: project-maintainer personnel explicitly assigned by the repository owner. Reviewers: trusted maintainers who review non-maintainer changes, including build scripts, packaging and dependency changes. Approvers: separately authorized people who review exact release-origin evidence and approve each signing request manually. Do not assign contributors signing rights by default.
- All personnel in signing roles must use MFA on GitHub and SignPath. Use a protected release ref, reviewed signing paths, project-scoped protected credentials, and provider-side build-origin restrictions. Neither a signing request nor provider acceptance authorizes publication.
- Sign only project-built executables. Verify all applicable signed binaries and installed payloads, then compute checksums and generate updater metadata from the final bytes. Do not re-sign upstream products or silently publish unsigned fallback.

[Privacy policy](PRIVACY.md) · [Security policy](SECURITY.md) · [Signing procedure](docs/signing/release-provenance.md) · [Eligibility assessment](docs/signpath-eligibility.md)

## For future signed release pages

Link this policy from the project homepage and each signed release's download notes. Add the provider attribution, actual named role assignments, exact certificate identity and artifact checksums only once accepted and verified. Do not change the existing unsigned release's trust statement.
