package downloader

import "fmt"

// Segments are retained until atomic publication succeeds. This advisory
// check avoids starting a second full copy when the destination already
// reports too little space. The writer still handles races with other writes.
func checkAssemblySpace(directory string, total int64, available func(string) (uint64, error)) error {
	if total <= 0 {
		return nil
	}
	free, err := available(directory)
	if err == nil && free < uint64(total) {
		return fmt.Errorf("not enough space to assemble the file: need %d additional bytes, %d bytes available; partial data was kept", total, free)
	}
	return nil // unknown availability must not be treated as zero.
}
