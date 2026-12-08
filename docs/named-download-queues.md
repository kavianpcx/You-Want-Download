# Batch links and named queues

1. Open **Batch links**, paste one direct HTTP(S) URL per line, and choose **Review links**. The app does not open or inspect the websites to review them.
2. Check the rows you want. **Check all visible valid links** changes only the currently filtered rows; links you previously checked stay selected when hidden by the filter. Invalid and duplicate rows cannot be checked.
3. Pick one destination with **Browse** (or leave it as the default Downloads folder). Select an existing unscheduled queue or enter a name for a new one. **Save selected links** holds the downloads; it does not start them.
4. Open **Named queues**, choose a queue, and select **Start selected queue** to release only its held downloads. Files then use the regular settings for simultaneous downloads, connections, retry, and speed limits.
5. To start later, enter a future local time and select **Save schedule**. It is a one-time start for currently held downloads; clear an existing schedule before adding more links to that queue. Starting manually also clears the schedule.

The time shown is in your current system timezone. The app stores the chosen instant in UTC, so traveling or changing the system timezone changes how the time is shown, not when it runs. The app does not wake your computer or run in the background when closed. An overdue queue starts after you reopen the app or the computer wakes. For a clock change, nonexistent local times are rejected; an ambiguous clock time means its first occurrence.

Browser integrations send links into the same review with nothing preselected. Direct links can contain private tokens. Add only links you trust and remember that saved queues, like regular downloads, store their URLs locally.
