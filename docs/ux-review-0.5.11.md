# You Want Download 0.5.11 UI review

The desktop UI was exercised in Chromium using the shipped HTML, CSS and JavaScript with isolated sample download data and a mock native bridge. Windows packaging and native behaviors are checked separately in GitHub Actions. This is a focused usability review, not a claim of full IDM parity or a complete accessibility certification.

| Surface | Checked | Change or outcome |
| --- | --- | --- |
| Sidebar, downloads, file filters and search | All, active, complete and failed views; checkbox selection; narrow and wide layouts | Separate count badges with reserved space; tabular figures; aligned columns; filename space prioritized on narrow windows. |
| Row actions and Properties | Keyboard access, pause/resume, right-click, bulk selection, edit/save/restore | Keep validation failures visible beside the editor. An explicit Verify and resume action checks a replacement link before continuing. Plain Save and edits to held queue jobs do not start transfers. |
| Add URLs and browser review | Single URL, batch selection, pasted links, folder defaults, review versus actual start | Browser handoff always requires confirmation; no silent download. The browser remains opt-in per tab. |
| Queues, schedule and import | Empty state, user-created queues, calendar, permissions, order, retry, search and bulk import | Compact right-hand queue chooser; no large centered overlay for simple assignment; recognizable action icons. |
| Settings | General, Connection, Save To, Downloads, Proxy/SOCKS; successful and failed saves | One page heading; Windows startup offer doesn't cover the transfer list. Save failures stay inline. |
| Updates and notifications | Manual and automatic checks, install consent, progress, keyboard dismissal | One page heading; short status-only toasts expire at 2.8 seconds and never intercept a click. Offers that require a decision and inline errors do not auto-expire. |

References used for the design decisions: [Microsoft WinUI Gallery](https://github.com/microsoft/WinUI-Gallery), [Fluent navigation](https://fluent2.microsoft.design/components/web/react/core/nav/usage), [Fluent toast](https://fluent2.microsoft.design/components/web/react/core/toast/usage), [Carbon data tables](https://www.carbondesignsystem.com/building-blocks/core/components/data-table/accessibility), and [Carbon forms](https://www.carbondesignsystem.com/building-blocks/core/components/form/guidelines).
