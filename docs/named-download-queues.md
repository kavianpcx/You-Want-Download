# Download queues

1. Open **Queues → New queue**. Enter a name, then select **Create**. The first queue opens the editor with the queue list at the left. Use the pencil or trash icon to rename or delete the selected queue. Deleting a queue removes its schedule, but leaves its jobs and partial files in Downloads. Pause any active members first.
2. In **Downloads**, pause the items you want to move. Select one or more, right-click, choose **Add to queue**, then pick an existing queue. If there are no queues, choose **Create queue**, enter a name, and the selected items are added to the new queue.
3. In **Files in the queue**, use **Add existing downloads** to choose items already in the app. Move items up or down to change what starts next, or remove them from the queue without deleting them. Change the simultaneous downloads limit separately; the app-wide limit still applies.
4. **Start selected queue** releases downloads. **Stop queue** holds them, keeps their partial files, and clears that queue’s schedule.
5. Under **Schedule**, enable **Start downloads at** or **Stop downloads at** (or both). Choose **Once** and select a calendar date, or choose **Repeat on selected days** and tick the weekdays. Pick hours and minutes from the app’s clock controls; no date or time typing is required. Finish with **Save schedule**. If the end time is earlier than the start, the queue stops the following day.

A one-time start with no end can run when the app next opens. When both times are set and the app misses the entire window, the downloads stay held. Weekly starts only run during the scheduled minute in the configured time zone. A scheduled end pauses this queue without deleting bytes or cancelling future weekly runs. The app cannot wake the device or transfer files while closed. **Clear schedule** removes pending starts and stops.

Enable **Retry temporary failures automatically** per queue to retry a file 1–10 times. Retries wait between attempts and honor valid Retry-After headers. Permanent failures such as HTTP 404 and integrity mismatches are not retried. Retry settings are separate from the schedule.

**Add URL** or **Ctrl+V** opens the normal link review, separate from queues. The extension setup lives under **Settings → General**. Browser handoffs open review and never start downloading without your approval.
