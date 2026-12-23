package collections

import "time"

// Bounded waiting covers normal concurrent durable writes even on a busy
// desktop. There is no forced unlock or stale-lock-file deletion.
const collectionLockWait = 5 * time.Second

func sleepLockRetry(deadline time.Time) bool {
	left := time.Until(deadline)
	if left <= 0 {
		return false
	}
	time.Sleep(min(left, 25*time.Millisecond))
	return true
}
