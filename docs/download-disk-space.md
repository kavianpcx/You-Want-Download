# Temporary disk requirements

Downloads keep their verified ranges on the selected destination volume so
interrupted jobs can resume. Finalization streams those ranges into a sibling
temporary file, verifies its size and any requested checksum, publishes it
without overwriting another file, and then cleans up the range files. Before
assembly the downloader asks the destination filesystem for enough **additional**
space for one copy, not two: the existing range files already count against
free space. If the origin did not report a size, the completed range files are
measured before that query.

The peak **logical** payload footprint can approach twice the file size, as
both copies briefly coexist. Physical allocation depends on the filesystem.
This conservative architecture retains recovery data if assembly fails or the
app stops before publication. Direct writes to a staged final file would change
range ownership and recovery semantics; this release does not claim that change
or a peak-footprint reduction. Free-space checks are advisory: another writer,
filesystem metadata, allocation granularity, or quotas can still make assembly
fail. If the query is unavailable, real write errors still apply.
