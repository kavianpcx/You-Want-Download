# Focused typography and interface selector review

Review only. This branch is not a new release and does not change the pinned v0.5.34 RC 1 assets.

- **Downloads:** established a clearer distinction between file names, domain/part metadata, transfer figures, and status text. Matched tabular numbers to progress metrics and improved textual error legibility. Maintained fixed list row heights and the existing archive, action, and rendering behavior.
- **Queues:** made schedule labels, time markers, file rows, summaries, and helper text easier to read; aligned the time/limit controls and made focus visible. The scheduler and its validation are unchanged.
- **Appearance:** rebuilt only the interface selector, with separate miniature layouts, descriptive labels, visible default/active states, and a clear restart confirmation. Original is still the default. The existing switch, confirmation, and persistence calls are unchanged.
- **Shared text:** adjusted settings heading and description hierarchy and aligned footer numbers without changing shell geometry.

Native captures use an isolated QA history, a real packaged Windows application, and actual UI Automation. Browser checks are supplemental and do not establish native high-DPI behavior.
