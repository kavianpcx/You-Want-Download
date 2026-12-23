package downloader

import "errors"

var errJobSpeedLimit = errors.New("per-download limit must be 0 (inherit) or 64–1048576 KiB/s")

func validJobSpeedLimit(v int) bool {
	return v == 0 || (v >= 64 && v <= 1048576)
}

// SetDownloadSpeedLimit applies one requested per-file cap durably to the
// explicit selection. Zero removes the local cap, not global/profile caps.
// In-flight attempts retain the policy captured when they began.
func (e *Engine) SetDownloadSpeedLimit(ids []string, speedLimitKiB int) error {
	if !validJobSpeedLimit(speedLimitKiB) {
		return errJobSpeedLimit
	}
	if len(ids) == 0 || len(ids) > 10000 {
		return errors.New("select 1–10,000 downloads")
	}
	changed := false
	err := e.queueChange(func() error {
		selected := make(map[string]bool, len(ids))
		for _, id := range ids {
			selected[id] = true
		}
		originals := make(map[*Job]int, len(selected))
		for _, j := range e.jobs {
			if !selected[j.ID] {
				continue
			}
			if j.Status == "completed" {
				return errors.New("speed limit is not applicable to completed downloads")
			}
			if speedLimitKiB > 0 && j.BrowserPin != nil && j.BrowserPin.Prefix != (browserOwnedPrefix{}) {
				return errors.New("this protected browser continuation does not support a per-download cap")
			}
			originals[j] = j.SpeedLimitKiB
		}
		if len(originals) != len(selected) {
			return errors.New("one or more selected downloads no longer exist")
		}
		for j, old := range originals {
			if old != speedLimitKiB {
				j.SpeedLimitKiB = speedLimitKiB
				changed = true
			}
		}
		if !changed {
			return nil
		}
		if err := e.saveLocked(); err != nil {
			for j, old := range originals {
				j.SpeedLimitKiB = old
			}
			return err
		}
		return nil
	})
	if err == nil && changed {
		e.broadcast()
		e.kick()
	}
	return err
}
