package downloader

import "golang.org/x/sys/unix"

func assemblyAvailableBytes(dir string) (uint64, error) {
	var s unix.Statfs_t
	if err := unix.Statfs(dir, &s); err != nil {
		return 0, err
	}
	// Bavail counts fundamental blocks, which can differ from Bsize
	// (the preferred transfer block size).
	size := s.Frsize
	if size <= 0 {
		size = s.Bsize
	}
	blocks, blockSize := uint64(s.Bavail), uint64(size)
	if blockSize > 0 && blocks > ^uint64(0)/blockSize {
		return ^uint64(0), nil
	}
	return blocks * blockSize, nil
}
