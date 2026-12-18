package downloader

import "golang.org/x/sys/unix"

func assemblyAvailableBytes(dir string) (uint64, error) {
	var s unix.Statfs_t
	if err := unix.Statfs(dir, &s); err != nil {
		return 0, err
	}
	blocks, size := uint64(s.Bavail), uint64(s.Bsize)
	if size > 0 && blocks > ^uint64(0)/size {
		return ^uint64(0), nil
	}
	return blocks * size, nil
}
