## What's new

- Combine up to 16 active IPv4 network adapters for supported HTTP/HTTPS downloads on Windows. Faster routes pick up more chunks, and failed chunks can retry through a compatible route. Download details show the bytes received over each adapter.
- Set a speed limit per file and see the estimated time remaining and transfer errors in the details pane.
- Supply the publisher's SHA-256 in Add URL → Advanced options to verify a file before it reaches its final destination.
- Improved validation for incomplete downloads and collision-safe publishing of completed files.

To use ten links, enable **Settings → Connection → Combine adapters** and set the connection count to **10** or higher. Use independent uplinks and a large file from a server with compatible HTTP byte-range responses. Downloads with an explicit proxy use **System default**. Throughput depends on the links and server. Multiple physical ISPs were not available in automated tests.

Install the Windows x64 Setup or use the Portable executable. Both require Microsoft WebView2. The executables are unsigned. Use `SHA256SUMS.txt` to verify the binaries. History and settings carry over from older releases. Partial files without a verifiable HTTP validator restart from the beginning.
