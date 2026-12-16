package downloader

import (
	"errors"
	"net"
	"strings"
	"syscall"
)

// FinalFailure carries only the information needed for a user-facing notice.
// Raw network responses and signed URLs never leave the downloader here.
type FinalFailure struct {
	ID     string
	Name   string
	Reason string
}

func (e *Engine) SetOnFinalFailure(fn func(FinalFailure)) {
	e.mu.Lock()
	defer e.mu.Unlock()
	e.onFinalFailure = fn
}

// StillFailed identifies terminal items in a batch without copying history.
func (e *Engine) StillFailed(ids map[string]FinalFailure) []FinalFailure {
	e.mu.Lock()
	defer e.mu.Unlock()
	result := make([]FinalFailure, 0, len(ids))
	for _, j := range e.jobs {
		if item, ok := ids[j.ID]; ok && j.Status == "error" && !j.QueueHeld && j.QueueRetryAt == "" {
			result = append(result, item)
		}
	}
	return result
}

func classifyFinalFailure(err error) string {
	var response transferHTTPError
	if errors.As(err, &response) {
		switch response.status {
		case 401, 403:
			return "denied"
		case 404, 410:
			return "unavailable"
		case 429:
			return "rate"
		case 408, 500, 502, 503, 504:
			return "network"
		}
	}
	if errors.Is(err, errDownloadPage) {
		return "denied"
	}
	if errors.Is(err, errInvalidRange) {
		return "integrity"
	}
	if errors.Is(err, syscall.ENOSPC) {
		return "storage"
	}
	if errors.Is(err, errTransferStalled) || errors.Is(err, errQueueSingleStreamInterrupted) {
		return "network"
	}
	var network net.Error
	if errors.As(err, &network) {
		return "network"
	}
	// Some platform errors are not translated into POSIX sentinel values.
	description := strings.ToLower(err.Error())
	switch {
	case strings.Contains(description, "no space"), strings.Contains(description, "disk full"), strings.Contains(description, "not enough space"):
		return "storage"
	case strings.Contains(description, "checksum"), strings.Contains(description, "validator changed"), strings.Contains(description, "remote file changed"):
		return "integrity"
	case strings.Contains(description, "permission denied"), strings.Contains(description, "access is denied"), strings.Contains(description, "read-only file system"):
		return "write"
	}
	return "unknown"
}
