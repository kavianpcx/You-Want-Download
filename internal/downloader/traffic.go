package downloader

import (
	"errors"
	"fmt"
	"sort"
)

const (
	TrafficBalanced   = "balanced"
	TrafficBackground = "background"
	TrafficBoost      = "boost"

	PriorityHigh   = "high"
	PriorityNormal = "normal"
	PriorityLow    = "low"

	backgroundConnections = 2
	backgroundSpeedKiB    = 512
)

func validTrafficMode(mode string) bool {
	switch mode {
	case TrafficBalanced, TrafficBackground, TrafficBoost:
		return true
	}
	return false
}

func storedTrafficMode(mode string) string {
	if !validTrafficMode(mode) {
		return TrafficBalanced
	}
	return mode
}

// Traffic modes never overwrite manual settings, restart an active transfer,
// change network routes, or release a held queue. A profile is adopted when
// the next transfer begins (or resumes after its current attempt ends).
// The speed budget uses the existing per-file limiter, not an OS-wide limiter.
// An owned browser-prefix continuation still follows its special pinned path.
func trafficSettings(s Settings, mode string) Settings {
	switch storedTrafficMode(mode) {
	case TrafficBackground:
		s.Concurrency = min(s.Concurrency, 1)
		s.Segments = min(s.Segments, backgroundConnections)
		if s.SpeedLimitKiB == 0 || s.SpeedLimitKiB > backgroundSpeedKiB {
			s.SpeedLimitKiB = backgroundSpeedKiB
		}
	case TrafficBoost:
		// Focus available bandwidth on one eligible file, honoring the
		// user's existing connection and speed ceilings. This is not a
		// guarantee of greater throughput for a particular origin.
		s.Concurrency = min(s.Concurrency, 1)
	}
	return s
}

type TrafficState struct {
	Mode                    string `json:"mode"`
	ConfiguredConcurrency   int    `json:"configuredConcurrency"`
	EffectiveConcurrency    int    `json:"effectiveConcurrency"`
	ConfiguredConnections   int    `json:"configuredConnections"`
	EffectiveConnections    int    `json:"effectiveConnections"`
	ConfiguredSpeedLimitKiB int    `json:"configuredSpeedLimitKiB"`
	EffectiveSpeedLimitKiB  int    `json:"effectiveSpeedLimitKiB"`
	ActiveCount             int    `json:"activeCount"`
}

func (e *Engine) TrafficState() TrafficState {
	e.mu.Lock()
	defer e.mu.Unlock()
	cfg := e.settings
	effective := trafficSettings(cfg, e.trafficMode)
	return TrafficState{
		Mode:                    storedTrafficMode(e.trafficMode),
		ConfiguredConcurrency:   cfg.Concurrency,
		EffectiveConcurrency:    effective.Concurrency,
		ConfiguredConnections:   cfg.Segments,
		EffectiveConnections:    effective.Segments,
		ConfiguredSpeedLimitKiB: cfg.SpeedLimitKiB,
		EffectiveSpeedLimitKiB:  effective.SpeedLimitKiB,
		ActiveCount:             len(e.active),
	}
}

func (e *Engine) SetTrafficMode(mode string) error {
	if !validTrafficMode(mode) {
		return errors.New("unknown traffic mode")
	}
	changed := false
	err := e.queueChange(func() error {
		if storedTrafficMode(e.trafficMode) == mode {
			return nil
		}
		old := e.trafficMode
		e.trafficMode = mode
		if err := e.saveLocked(); err != nil {
			e.trafficMode = old
			return err
		}
		changed = true
		return nil
	})
	if err == nil && changed {
		e.broadcast()
		e.kick()
	}
	return err
}

func validPriority(priority string) bool {
	return priority == PriorityHigh || priority == PriorityNormal || priority == PriorityLow
}

// Default Normal is omitted so old histories still have their original shape.
func storedPriority(priority string) string {
	if priority == PriorityHigh || priority == PriorityLow {
		return priority
	}
	return ""
}

func priorityRank(priority string) int {
	switch priority {
	case PriorityHigh:
		return 2
	case PriorityLow:
		return 0
	default:
		return 1
	}
}

// Sets priority for explicit IDs as one durable change. Rejecting a missing or
// completed member must not partly update selection. No status is changed.
func (e *Engine) SetDownloadPriority(ids []string, priority string) error {
	if !validPriority(priority) {
		return errors.New("unknown download priority")
	}
	if len(ids) == 0 || len(ids) > 10000 {
		return errors.New("select 1–10,000 downloads")
	}
	value := storedPriority(priority)
	changed := false
	err := e.queueChange(func() error {
		selected := make(map[string]bool, len(ids))
		for _, id := range ids {
			selected[id] = true
		}
		originals := make(map[*Job]string, len(selected))
		for _, job := range e.jobs {
			if !selected[job.ID] {
				continue
			}
			if job.Status == "completed" {
				return errors.New("priority is not applicable to completed downloads")
			}
			originals[job] = job.Priority
		}
		if len(originals) != len(selected) {
			return fmt.Errorf("one or more selected downloads no longer exist")
		}
		for job, old := range originals {
			if old != value {
				job.Priority = value
				changed = true
			}
		}
		if !changed {
			return nil
		}
		if err := e.saveLocked(); err != nil {
			for job, old := range originals {
				job.Priority = old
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

// Only the scheduler's transient ready slices are reordered: never the actual
// history or user-defined queue positions. Ranking ties preserve FIFO or queue
// ordering. The common all-Normal case is unchanged.
func rankWaitingJobs(ready []*Job, grouped map[string][]*Job) {
	// Avoid sorting the (potentially large) global ready list unnecessarily.
	nonDefault := false
	for _, j := range ready {
		if priorityRank(j.Priority) != 1 {
			nonDefault = true
			break
		}
	}
	if nonDefault {
		sort.SliceStable(ready, func(i, j int) bool {
			return priorityRank(ready[i].Priority) > priorityRank(ready[j].Priority)
		})
	}
	for _, candidates := range grouped {
		sortQueueJobs(candidates)
		if nonDefault {
			sort.SliceStable(candidates, func(i, j int) bool {
				return priorityRank(candidates[i].Priority) > priorityRank(candidates[j].Priority)
			})
		}
	}
}
