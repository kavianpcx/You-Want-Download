## What's fixed
- A failed download no longer restarts from zero automatically when its server cannot safely resume. The downloaded bytes stay on disk, including after you close and reopen the app.
- If the server can prove it's the same file and supports byte ranges, **Resume** continues from the saved offset. If it can't, the app leaves the partial file in place instead of overwriting it.
- The queue designs and browser extension are unchanged from 0.5.22.
