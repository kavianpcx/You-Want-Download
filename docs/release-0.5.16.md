## You Want Download 0.5.16

- Settings content scrolls independently from the footer. The save button no longer overlaps fields at compact sizes.
- Settings now have an explicit Save action, including theme, language, and Windows startup preferences. Leaving with edits offers Save and leave, Leave without saving, or Keep editing. Theme and language preview immediately without being saved. Windows' first-run startup prompt still applies the choice only when you confirm it there.
- Pink has dark rose surfaces and strong pink controls. Key actions use icon-only buttons with accessible names and tooltips, and the original in-app download logo keeps its download symbol under a line-art sleeping cat with two dangling paws. Library counters now align without badges, and Pink has consistent control sizing and typography. Pure Black is a separate neutral theme; Matrix uses terminal-green accents and command-line icons.
- Cinema keeps its red-and-black colors and uses a lighter download mark and a broader set of simple line icons.
- Browser-download review uses the same Windows-associated file icons as the main list when available. Selection checkboxes are styled and show mixed selection.
- Browser handoff no longer opens a fallback tab. On failure it gives retry/setup help in the current page or extension badge. Hide HTML, folder links, and images from desktop review without downloading them.
- Chrome setup first prepares the bundled extension locally, then offers the browser approval page and prepared folder. No separate archive download or link copying is required.
- On Windows, browser-link review opens an independent desktop window while the main download manager stays open. The review comes to the front briefly without staying pinned. It preserves explicit selection and download/queue confirmation, with optional HTML, navigation, and image filters.
- A one-time queue schedule can use only a start or stop time. With no date selected, it uses the next occurrence on the system clock; choosing a date overrides that behavior.
- On Windows, Queues opens the full Scheduler in its own desktop window without hiding the main download list. Add to queue still opens only the selection menu.

- Update checks read a small release file, not the GitHub API. The app compares versions locally, checks the package size and SHA-256, retries a transient download failure once, and explains when to use the official manual installer.

- In-app notices and update prompts follow the active theme, avoid overlapping, and keep update consent and short-lived status messages separate. Browser review and import controls use the same saved-theme palette.
