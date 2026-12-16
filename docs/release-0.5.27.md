## You Want Download 0.5.27

- Set the connection limit in Settings once. All downloads, including jobs created in older versions, read it when starting or resuming. Removed per-download connection settings and the Connections column.
- If the server rejects parallel requests and a regular file response is verified, retry automatically with one connection without changing the global setting. Existing saved segments are kept until the replacement finishes. Downloads with validated progress keep their original byte boundaries on resume.
