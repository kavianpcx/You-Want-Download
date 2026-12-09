# Batch links and named queues

1. Open **Batch links**, paste one direct HTTP(S) URL per line, and choose **Review links**. The app does not open or inspect the websites to review them.
2. Check the rows you want. **Check all visible valid links** changes only the currently filtered rows; links you previously checked stay selected when hidden by the filter. Invalid and duplicate rows cannot be checked.
3. Pick one destination with **Browse** (or leave it as the default Downloads folder). Select an existing unscheduled queue or enter a name for a new one. **Save selected links** holds the downloads; it does not start them.
4. Open **Queues** and choose a queue from the list on the left. To make an empty queue, select **New queue**.
5. In **Files in the queue**, add existing downloads or new links, reorder them, and set how many run at a time. This limit still sits within the app-wide limit. **Start selected queue** releases its held downloads. **Stop queue** holds that queue without deleting downloaded bytes, and clears its saved schedule.
6. In **Schedule**, select **Once** and enter a local date and time, or choose **Repeat on selected days**, pick weekdays and enter a time. Select **Save schedule**. Date and time use the app’s controls; you can type the date or use the calendar. No schedule is applied before saving.

**Once** stores a fixed instant. Missed one-time starts run when the app is next open and awake. Clear the schedule before adding to that queue; manually starting the queue also clears the one-time schedule.

**Repeat** uses the named time zone captured when saving. It follows that zone’s clock changes, skips nonexistent times, and runs ambiguous times only once. If the app misses the scheduled minute, it waits until the next matching day. You can add files to a repeating queue and start it manually without removing the repeating schedule. **Clear schedule** removes the saved start. You Want Download does not wake your computer or run downloads while closed.

You can opt in to **Retry temporary failures automatically** per queue, with 1–10 whole-file retry attempts. It starts disabled. Attempts wait between failures, respect the server’s Retry-After header when supplied, and preserve partial data subject to existing resume checks. Permanent HTTP errors and integrity failures are not queued for automatic retry. **Stop queue** stops pending retries too.

Browser integrations send links into review without starting transfers. Direct links can contain private tokens. Add only links you trust; queued URLs are saved locally.
