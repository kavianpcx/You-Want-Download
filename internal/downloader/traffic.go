package downloader

import (
	"errors"
	"fmt"
	"sort"
	"time"
)

const (
	TrafficBalanced    = "balanced"
	TrafficMaximum     = "maximum"
	TrafficBackground  = "background"
	TrafficCustom      = "custom"
	legacyTrafficBoost = "boost"

	PriorityHigh   = "high"
	PriorityNormal = "normal"
	PriorityLow    = "low"

	backgroundConnections = 2
	backgroundSpeedKiB    = 512
)

func validTrafficMode(mode string) bool {
	switch mode {
	case TrafficBalanced, TrafficMaximum, TrafficBackground, TrafficCustom:
		return true
	}
	return false
}

func storedTrafficMode(mode string) string {
	if mode == legacyTrafficBoost {
		return TrafficCustom
	}
	if !validTrafficMode(mode) {
		return TrafficBalanced
	}
	return mode
}

// Profile values are additional admission/connection/per-file limits, never
// permission to exceed the user's global configured ceilings or server limits.
type TrafficProfile struct {
	Concurrency   int  `json:"concurrency"`
	Connections   int  `json:"connections"`
	SpeedLimitKiB int  `json:"speedLimitKiB"`
	Adaptive      bool `json:"adaptive"`
}

type TrafficProfiles struct {
	Background TrafficProfile `json:"background"`
	Custom     TrafficProfile `json:"custom"`
}

func validTrafficProfile(p TrafficProfile) bool {
	return p.Concurrency >= 1 && p.Concurrency <= 8 && p.Connections >= 1 && p.Connections <= MaxConnections &&
		(p.SpeedLimitKiB == 0 || p.SpeedLimitKiB >= 64 && p.SpeedLimitKiB <= 1048576)
}

func configuredProfile(s Settings) TrafficProfile {
	return TrafficProfile{Concurrency: s.Concurrency, Connections: s.Segments, SpeedLimitKiB: s.SpeedLimitKiB, Adaptive: s.SegmentsAuto}
}

// Invalid or absent profile values in older state files are treated as safe
// defaults. Old development-only "boost" retained one-file focus through a
// Custom profile instead of silently increasing its previous admission cap.
func storedTrafficProfiles(p TrafficProfiles, s Settings, legacyMode string) TrafficProfiles {
	if !validTrafficProfile(p.Background) {
		p.Background = TrafficProfile{Concurrency: 1, Connections: backgroundConnections, SpeedLimitKiB: backgroundSpeedKiB}
	}
	if !validTrafficProfile(p.Custom) {
		p.Custom = configuredProfile(s)
		if legacyMode == legacyTrafficBoost {
			p.Custom.Concurrency = 1
		}
	}
	return p
}

func stricterSpeed(a, b int) int {
	if a == 0 {
		return b
	}
	if b == 0 {
		return a
	}
	return min(a, b)
}

// Traffic modes never overwrite manual settings, restart an active transfer,
// change network routes, or release a held queue. A profile is adopted when
// the next transfer begins (or resumes after its current attempt ends).
// The speed budget uses the existing per-file limiter, not an OS-wide limiter.
// An owned browser-prefix continuation still follows its special pinned path.
func trafficSettings(s Settings, mode string, p TrafficProfiles) Settings {
	p = storedTrafficProfiles(p, s, mode)
	switch storedTrafficMode(mode) {
	case TrafficMaximum:
		// Attempt the configured connection ceiling without Auto's cautious
		// ramp-up; range/identity checks and size-based safe adaptation in the
		// existing engine still decide the actual worker count.
		s.SegmentsAuto = false
	case TrafficBackground, TrafficCustom:
		v := p.Background
		if storedTrafficMode(mode) == TrafficCustom {
			v = p.Custom
		}
		s.Concurrency = min(s.Concurrency, v.Concurrency)
		s.Segments = min(s.Segments, v.Connections)
		s.SpeedLimitKiB = stricterSpeed(s.SpeedLimitKiB, v.SpeedLimitKiB)
		s.SegmentsAuto = v.Adaptive
	}
	return s
}

type TrafficState struct {
	Schedule                   TrafficSchedule `json:"schedule"`
	ScheduledSpeedLimitKiB     int             `json:"scheduledSpeedLimitKiB"`
	Mode                       string          `json:"mode"`
	Profiles                   TrafficProfiles `json:"profiles"`
	ConfiguredConcurrency      int             `json:"configuredConcurrency"`
	EffectiveConcurrency       int             `json:"effectiveConcurrency"`
	ConfiguredConnections      int             `json:"configuredConnections"`
	EffectiveConnections       int             `json:"effectiveConnections"`
	ConfiguredSpeedLimitKiB    int             `json:"configuredSpeedLimitKiB"`
	EffectiveSpeedLimitKiB     int             `json:"effectiveSpeedLimitKiB"`
	EffectiveSpeedLimitSources []string        `json:"effectiveSpeedLimitSources"`
	ConfiguredAdaptive         bool            `json:"configuredAdaptive"`
	EffectiveAdaptive          bool            `json:"effectiveAdaptive"`
	ActiveCount                int             `json:"activeCount"`
}

func (e *Engine) TrafficState() TrafficState {
	e.mu.Lock()
	defer e.mu.Unlock()
	cfg := e.settings
	profiles := storedTrafficProfiles(e.trafficProfiles, cfg, e.trafficMode)
	effective := trafficSettings(cfg, e.trafficMode, profiles)
	scheduled := e.trafficSchedule.speedAt(time.Now())
	effective.SpeedLimitKiB = stricterSpeed(effective.SpeedLimitKiB, scheduled)
	// Explain the minimum already applied above. Zero is unlimited and never
	// wins over a real ceiling. Include tied sources, rather than claiming the
	// schedule further restricts an equal or stricter configured ceiling.
	sources := make([]string, 0, 3)
	if cap := effective.SpeedLimitKiB; cap > 0 {
		if cfg.SpeedLimitKiB == cap {
			sources = append(sources, "manual")
		}
		switch storedTrafficMode(e.trafficMode) {
		case TrafficBackground:
			if profiles.Background.SpeedLimitKiB == cap {
				sources = append(sources, TrafficBackground)
			}
		case TrafficCustom:
			if profiles.Custom.SpeedLimitKiB == cap {
				sources = append(sources, TrafficCustom)
			}
		}
		if scheduled == cap {
			sources = append(sources, "timed")
		}
	}
	return TrafficState{
		Schedule: e.trafficSchedule.clone(), ScheduledSpeedLimitKiB: scheduled,
		Mode: storedTrafficMode(e.trafficMode), Profiles: profiles,
		ConfiguredConcurrency: cfg.Concurrency, EffectiveConcurrency: effective.Concurrency,
		ConfiguredConnections: cfg.Segments, EffectiveConnections: effective.Segments,
		ConfiguredSpeedLimitKiB: cfg.SpeedLimitKiB, EffectiveSpeedLimitKiB: effective.SpeedLimitKiB,
		EffectiveSpeedLimitSources: sources,
		ConfiguredAdaptive:         cfg.SegmentsAuto, EffectiveAdaptive: effective.SegmentsAuto,
		ActiveCount: len(e.active),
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

func (e *Engine) SetTrafficProfiles(profiles TrafficProfiles) error {
	if !validTrafficProfile(profiles.Background) || !validTrafficProfile(profiles.Custom) {
		return errors.New("traffic profiles require 1–8 files, 1–64 connections and 0 (unlimited) or 64–1048576 KiB/s")
	}
	changed := false
	err := e.queueChange(func() error {
		if storedTrafficProfiles(e.trafficProfiles, e.settings, e.trafficMode) == profiles {
			return nil
		}
		old := e.trafficProfiles
		e.trafficProfiles = profiles
		if err := e.saveLocked(); err != nil {
			e.trafficProfiles = old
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

// A repeating weighted admission order gives High twice Normal's share and
// Low at least one of seven eligible dispatch opportunities. Empty or blocked
// classes never reserve a slot. The cursor survives ordinary history saves.
var priorityCycle = [...]int{2, 2, 2, 2, 1, 1, 0}

type priorityBuckets [3][]*Job
type fairWaiting struct {
	levels   priorityBuckets
	groups   map[string]priorityBuckets
	explicit []*Job
	selected map[*Job]bool
}

func newFairWaiting(ready []*Job, grouped map[string][]*Job) *fairWaiting {
	w := &fairWaiting{groups: make(map[string]priorityBuckets, len(grouped)), selected: make(map[*Job]bool)}
	for _, j := range ready {
		if j.FirstRequested {
			w.explicit = append(w.explicit, j)
		}
	}
	rankWaitingJobs(ready, grouped)
	for _, j := range ready {
		r := priorityRank(j.Priority)
		w.levels[r] = append(w.levels[r], j)
	}
	for id, items := range grouped {
		var buckets priorityBuckets
		for _, j := range items {
			r := priorityRank(j.Priority)
			buckets[r] = append(buckets[r], j)
		}
		w.groups[id] = buckets
	}
	return w
}

func availableQueue(j *Job, limits, active map[string]int) bool {
	return j.QueueID == "" || limits[j.QueueID] == 0 || active[j.QueueID] < limits[j.QueueID]
}

func (w *fairWaiting) popLevel(rank int, limits, active map[string]int) *Job {
	for len(w.levels[rank]) > 0 {
		slot := w.levels[rank][0]
		w.levels[rank] = w.levels[rank][1:]
		if !availableQueue(slot, limits, active) {
			continue
		}
		if slot.QueueID == "" {
			if w.selected[slot] {
				continue
			}
			w.selected[slot] = true
			return slot
		}
		buckets := w.groups[slot.QueueID]
		for len(buckets[rank]) > 0 {
			j := buckets[rank][0]
			buckets[rank] = buckets[rank][1:]
			w.groups[slot.QueueID] = buckets
			if w.selected[j] {
				continue
			}
			w.selected[j] = true
			return j
		}
	}
	return nil
}

func (w *fairWaiting) next(cursor *int, firstLast *bool, limits, active map[string]int) *Job {
	// An explicit one-shot request can take the next free permitted slot,
	// but repeated requests cannot erase ordinary fair admission.
	if !*firstLast {
		for len(w.explicit) > 0 {
			j := w.explicit[0]
			w.explicit = w.explicit[1:]
			if w.selected[j] || !availableQueue(j, limits, active) {
				continue
			}
			w.selected[j] = true
			*firstLast = true
			return j
		}
	}
	for i := 0; i < len(priorityCycle); i++ {
		p := (*cursor + i) % len(priorityCycle)
		if j := w.popLevel(priorityCycle[p], limits, active); j != nil {
			*cursor = (p + 1) % len(priorityCycle)
			*firstLast = false
			return j
		}
	}
	return nil
}

var errScheduledFirst = errors.New("YWD_SCHEDULE_CONFIRM: confirm overriding this download's future schedule")

// StartDownloadFirst is an explicit admission request, not a bypass of queue,
// global, or routing limits. A future standalone schedule needs confirmation;
// named queue holds and server backoff cannot be overridden by this method.
func (e *Engine) StartDownloadFirst(id string, confirmScheduledOverride bool) error {
	err := e.queueChange(func() error {
		j, err := e.findLocked(id)
		if err != nil {
			return err
		}
		if e.active[id] != nil || j.Status == "downloading" {
			return errors.New("this download is already active or still pausing")
		}
		if j.Status == "completed" {
			return errors.New("completed downloads cannot be started again")
		}
		if j.DeferredMedia != nil {
			return errors.New("media source must be inspected again before starting")
		}
		standaloneHold := j.QueueHeld && j.Status == "held" && j.QueueID == ""
		if (j.QueueHeld || j.Status == "held") && !standaloneHold {
			return errors.New("start the named queue before requesting a file first")
		}
		if !standaloneHold && j.Status != "queued" && j.Status != "paused" && j.Status != "error" {
			return errors.New("download cannot be started in this state")
		}
		now := time.Now()
		if at, err := time.Parse(time.RFC3339Nano, j.QueueRetryAt); err == nil && at.After(now) {
			return errors.New("wait for the server retry delay before starting this download")
		}
		if q := e.queueIndexLocked(j.QueueID); q >= 0 {
			queue := e.queues[q]
			if dueAt(queue.StopAt, now) || (queue.WeeklySchedule != nil && queue.WeeklySchedule.LocalTime == "" && dueAt(queue.WeeklySchedule.NextAt, now)) {
				return errors.New("the named queue is outside its permitted window")
			}
		}
		if at, err := time.Parse(time.RFC3339, j.ScheduledAt); err == nil && at.After(now) {
			if j.QueueID != "" {
				return errors.New("change this schedule in its named queue")
			}
			if !confirmScheduledOverride {
				return errScheduledFirst
			}
		}
		old := *j
		j.manualRetry = j.Status == "error" || j.Status == "paused" || j.manualRetry
		j.preferPlain = false
		j.Status, j.Error, j.ScheduledAt = "queued", "", ""
		if standaloneHold {
			j.QueueHeld = false
		}
		j.QueueRetryAt, j.QueueRetryCount = "", 0
		j.FirstRequested = true
		if err := e.saveLocked(); err != nil {
			*j = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return err
}
