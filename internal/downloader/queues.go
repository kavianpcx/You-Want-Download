package downloader

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

const maxBatchLinks = 200

type DownloadQueue struct {
	ID             string               `json:"id"`
	Name           string               `json:"name"`
	ScheduledAt    string               `json:"scheduledAt,omitempty"`
	StopAt         string               `json:"stopAt,omitempty"`
	Concurrency    int                  `json:"concurrency,omitempty"`
	WeeklySchedule *WeeklyQueueSchedule `json:"weeklySchedule,omitempty"`
	RetryLimit     int                  `json:"retryLimit,omitempty"`
}

type BatchReviewRow struct {
	URL   string `json:"url"`
	Error string `json:"error,omitempty"`
}

type BatchRequest struct {
	DuplicateAction string   `json:"duplicateAction,omitempty"`
	URLs            []string `json:"urls"`
	Directory       string   `json:"directory"`
	QueueID         string   `json:"queueId"`
	QueueName       string   `json:"queueName"`
	ManualOnly      bool     `json:"manualOnly,omitempty"`
}

func ReviewBatch(links []string) ([]BatchReviewRow, error) {
	if len(links) == 0 || len(links) > maxBatchLinks {
		return nil, fmt.Errorf("enter 1–%d links per batch", maxBatchLinks)
	}
	rows := make([]BatchReviewRow, 0, len(links))
	seen := make(map[string]bool, len(links))
	for _, raw := range links {
		row := BatchReviewRow{URL: strings.TrimSpace(raw)}
		if len(row.URL) > 8192 {
			row.URL = ""
			row.Error = "URL exceeds 8,192 bytes"
		} else if link, err := validateURL(row.URL); err != nil {
			row.Error = "Enter a direct HTTP(S) URL without credentials"
		} else {
			row.URL = link
			key := batchURLKey(link)
			if key == "" {
				row.Error = "Enter a direct HTTP(S) URL with a hostname"
			} else if seen[key] {
				row.Error = "Duplicate link"
			}
			seen[key] = true
		}
		rows = append(rows, row)
	}
	return rows, nil
}

func batchURLKey(link string) string {
	u, err := url.Parse(link)
	if err != nil || u.Hostname() == "" {
		return ""
	}
	u.Fragment, u.RawFragment = "", ""
	u.Scheme = strings.ToLower(u.Scheme)
	u.Host = strings.ToLower(u.Host)
	if (u.Scheme == "http" && u.Port() == "80") || (u.Scheme == "https" && u.Port() == "443") {
		u.Host = strings.TrimSuffix(u.Host, ":"+u.Port())
	}
	if u.Path == "" {
		u.Path = "/"
	}
	return u.String()
}

func (e *Engine) queueChange(mutate func() error) error {
	// This is the same lock order as save(). The scheduler cannot observe a
	// newly released queue until persistence succeeds.
	e.saveMu.Lock()
	defer e.saveMu.Unlock()
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.closed {
		return errors.New("download manager is shutting down")
	}
	if e.freezingForUpdate {
		return errors.New("the app is restarting to install an update")
	}
	return mutate()
}

func (e *Engine) SaveBatch(arg BatchRequest) (string, error) {
	if arg.DuplicateAction != "" && arg.DuplicateAction != "keep" {
		return "", errors.New("invalid batch duplicate decision")
	}
	rows, err := ReviewBatch(arg.URLs)
	if err != nil {
		return "", err
	}
	for i, row := range rows {
		if row.Error != "" {
			return "", fmt.Errorf("link %d: %s", i+1, row.Error)
		}
	}
	name := strings.TrimSpace(arg.QueueName)
	if arg.QueueID == "" && (name == "" || utf8.RuneCountInString(name) > 80 || strings.ContainsFunc(name, unicode.IsControl)) {
		return "", errors.New("enter a queue name of 1–80 characters")
	}
	queueID := arg.QueueID
	err = e.queueChange(func() error {
		oldQueues, oldJobs := e.queues, e.jobs
		rollback := func() { e.queues, e.jobs = oldQueues, oldJobs }
		dir := arg.Directory
		if dir == "" {
			dir = e.settings.DownloadDirectory
		}
		if !filepath.IsAbs(dir) {
			return errors.New("choose an absolute download folder")
		}
		dir = filepath.Clean(dir)
		if arg.QueueID == "" {
			for _, q := range e.queues {
				if strings.EqualFold(q.Name, name) {
					return errors.New("a queue with that name already exists")
				}
			}
			queueID = newID()
			e.queues = append(append([]DownloadQueue(nil), oldQueues...), DownloadQueue{ID: queueID, Name: name, Concurrency: 1})
		} else {
			i := e.queueIndexLocked(queueID)
			if i < 0 {
				return errors.New("queue not found")
			}
			if q := e.queues[i]; q.ScheduledAt != "" || (arg.ManualOnly && (q.WeeklySchedule != nil || q.StopAt != "")) {
				return errors.New("clear the queue schedule before adding more links")
			}
		}
		if err := os.MkdirAll(dir, 0755); err != nil {
			rollback()
			return err
		}
		now := time.Now().UTC().Format(time.RFC3339)
		position := e.queueLastPositionLocked(queueID)
		for _, row := range rows {
			position++
			destination := dir
			if arg.ManualOnly && arg.Directory == "" && e.settings.SeparatePrograms && e.settings.ProgramsDirectory != "" && isInstaller("", row.URL) {
				destination = filepath.Clean(e.settings.ProgramsDirectory)
				if !filepath.IsAbs(destination) {
					rollback()
					return errors.New("choose an absolute installer folder")
				}
				if err := os.MkdirAll(destination, 0755); err != nil {
					rollback()
					return err
				}
			}
			target, err := e.targetForAddLocked(destination, nameFromURL(row.URL), row.URL, arg.DuplicateAction)
			if err != nil {
				rollback()
				return err
			}
			j := &Job{ID: newID(), URL: row.URL, FileName: filepath.Base(target), Directory: destination, Target: target, Status: "held", CreatedAt: now, QueueID: queueID, QueuePosition: position, QueueHeld: true}
			e.jobs = append([]*Job{j}, e.jobs...)
		}
		if err := e.saveLocked(); err != nil {
			rollback()
			return err
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	e.broadcast()
	return queueID, nil
}

// QueueAssignment reuses the jobs and files already on disk; it never duplicates downloads.
type QueueAssignment struct {
	IDs         []string `json:"ids"`
	QueueID     string   `json:"queueId"`
	QueueName   string   `json:"queueName"`
	Concurrency int      `json:"concurrency"`
	PauseActive bool     `json:"pauseActive"`
}

func validQueueLimit(n int) bool { return n >= 1 && n <= 8 }

// CreateQueue creates an empty named queue without adding or starting any downloads.
func (e *Engine) CreateQueue(name string, concurrency int) (string, error) {
	name = strings.TrimSpace(name)
	if name == "" || utf8.RuneCountInString(name) > 80 || strings.ContainsFunc(name, unicode.IsControl) {
		return "", errors.New("enter a queue name of 1–80 characters")
	}
	if !validQueueLimit(concurrency) {
		return "", errors.New("select 1–8 simultaneous downloads")
	}
	id := newID()
	err := e.queueChange(func() error {
		for _, q := range e.queues {
			if strings.EqualFold(q.Name, name) {
				return errors.New("a queue with that name already exists")
			}
		}
		old := e.queues
		e.queues = append(e.queues, DownloadQueue{ID: id, Name: name, Concurrency: concurrency})
		if err := e.saveLocked(); err != nil {
			e.queues = old
			return err
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	e.broadcast()
	return id, nil
}

func (e *Engine) AssignQueue(arg QueueAssignment) (string, error) {
	if len(arg.IDs) < 1 || len(arg.IDs) > maxBatchLinks {
		return "", fmt.Errorf("select 1–%d downloads", maxBatchLinks)
	}
	name := strings.TrimSpace(arg.QueueName)
	if arg.QueueID == "" && (name == "" || utf8.RuneCountInString(name) > 80 || strings.ContainsFunc(name, unicode.IsControl)) {
		return "", errors.New("enter a queue name of 1–80 characters")
	}
	if arg.QueueID == "" && !validQueueLimit(arg.Concurrency) {
		return "", errors.New("select 1–8 simultaneous downloads")
	}
	queueID := arg.QueueID
	err := e.queueChange(func() error {
		if queueID != "" {
			i := e.queueIndexLocked(queueID)
			if i < 0 {
				return errors.New("queue not found")
			}
			if e.queues[i].ScheduledAt != "" {
				return errors.New("clear the destination queue schedule before adding downloads")
			}
		} else {
			for _, q := range e.queues {
				if strings.EqualFold(q.Name, name) {
					return errors.New("a queue with that name already exists")
				}
			}
		}
		selected := make([]*Job, 0, len(arg.IDs))
		seen := make(map[string]bool, len(arg.IDs))
		for _, id := range arg.IDs {
			if seen[id] {
				continue
			}
			seen[id] = true
			j, err := e.findLocked(id)
			if err != nil {
				return err
			}
			if j.PublicMedia {
				return errors.New("resolved media URLs may expire; deferred media jobs must be resolved again when ready to start")
			}
			if j.QueueID == queueID && queueID != "" {
				continue
			}
			if _, active := e.active[id]; (active || j.Status == "downloading") && !arg.PauseActive {
				return fmt.Errorf("pause %q and wait for it to stop before adding it to a queue", j.FileName)
			}
			if j.Status == "completed" {
				return errors.New("completed downloads cannot be added to a queue")
			}
			if i := e.queueIndexLocked(j.QueueID); i >= 0 && e.queues[i].ScheduledAt != "" {
				return errors.New("clear the source queue schedule before moving its downloads")
			}
			selected = append(selected, j)
		}
		if len(selected) == 0 {
			return errors.New("the selected downloads are already in this queue")
		}
		oldQueues := e.queues
		if queueID == "" {
			queueID = newID()
			e.queues = append(append([]DownloadQueue(nil), e.queues...), DownloadQueue{ID: queueID, Name: name, Concurrency: arg.Concurrency})
		}
		type placement struct {
			queueID, status, scheduledAt, retryAt string
			held                                  bool
			position, retryCount                  int
			speed                                 int64
		}
		old := make([]placement, 0, len(selected))
		position := e.queueLastPositionLocked(queueID)
		for _, j := range selected {
			position++
			old = append(old, placement{j.QueueID, j.Status, j.ScheduledAt, j.QueueRetryAt, j.QueueHeld, j.QueuePosition, j.QueueRetryCount, j.Speed})
			j.QueuePosition = position
			j.QueueID, j.Status, j.ScheduledAt, j.QueueHeld = queueID, "held", "", true
			j.QueueRetryAt, j.QueueRetryCount, j.Speed = "", 0, 0
		}
		if err := e.saveLocked(); err != nil {
			e.queues = oldQueues
			for i, j := range selected {
				p := old[i]
				j.QueueID, j.Status, j.ScheduledAt, j.QueueHeld = p.queueID, p.status, p.scheduledAt, p.held
				j.QueuePosition, j.QueueRetryAt, j.QueueRetryCount, j.Speed = p.position, p.retryAt, p.retryCount, p.speed
			}
			return err
		}
		// Workers can only finalize under e.mu, and skip publishing if their
		// job is held. Cancel only once the held state has been persisted.
		for _, j := range selected {
			if cancel := e.active[j.ID]; cancel != nil {
				cancel()
			}
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	e.broadcast()
	return queueID, nil
}

func (e *Engine) SetQueueConcurrency(id string, n int) error {
	if !validQueueLimit(n) {
		return errors.New("select 1–8 simultaneous downloads")
	}
	err := e.queueChange(func() error {
		i := e.queueIndexLocked(id)
		if i < 0 {
			return errors.New("queue not found")
		}
		old := e.queues[i].Concurrency
		e.queues[i].Concurrency = n
		if err := e.saveLocked(); err != nil {
			e.queues[i].Concurrency = old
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

func (e *Engine) queueIndexLocked(id string) int {
	for i, queue := range e.queues {
		if queue.ID == id {
			return i
		}
	}
	return -1
}

func (e *Engine) ScheduleQueue(id, at string) error {
	return e.ScheduleQueueWindow(id, at, "")
}

func (e *Engine) ScheduleQueueWindow(id, startISO, endISO string) error {
	return e.scheduleQueueWindowAt(id, startISO, endISO, time.Now())
}

func (e *Engine) scheduleQueueWindowAt(id, at, end string, now time.Time) error {
	parse := func(raw, label string) (time.Time, error) {
		if raw == "" {
			return time.Time{}, nil
		}
		t, err := time.Parse(time.RFC3339, raw)
		if err != nil || !t.After(now) {
			return time.Time{}, fmt.Errorf("choose a future %s time", label)
		}
		return t, nil
	}
	start, err := parse(at, "start")
	if err != nil {
		return err
	}
	stop, err := parse(end, "end")
	if err != nil {
		return err
	}
	if !start.IsZero() && !stop.IsZero() && !stop.After(start) {
		return errors.New("the end time must follow the start time")
	}
	if at != "" {
		at = start.UTC().Format(time.RFC3339Nano)
	}
	if end != "" {
		end = stop.UTC().Format(time.RFC3339Nano)
	}
	err = e.queueChange(func() error {
		i := e.queueIndexLocked(id)
		if i < 0 {
			return errors.New("queue not found")
		}
		if at != "" {
			found := false
			for _, j := range e.jobs {
				if j.QueueID == id && j.QueueHeld {
					found = true
					break
				}
			}
			if !found {
				return errors.New("this queue has no downloads waiting to start")
			}
		}
		old := e.queues[i]
		e.queues[i].ScheduledAt = at
		e.queues[i].StopAt = end
		e.queues[i].WeeklySchedule = nil
		if err := e.saveLocked(); err != nil {
			e.queues[i] = old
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

func (e *Engine) StartQueue(id string) (int, error) {
	count := 0
	err := e.queueChange(func() error {
		i := e.queueIndexLocked(id)
		if i < 0 {
			return errors.New("queue not found")
		}
		var err error
		count, err = e.releaseQueueLocked(i, true)
		return err
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return count, err
}

func (e *Engine) releaseQueueLocked(i int, resume bool) (int, error) {
	next := e.queues[i]
	next.ScheduledAt = ""
	return e.commitQueueReleaseLocked(i, next, true, resume)
}

// Store queue schedule updates and any job releases together. A failed
// persistence attempt must not consume an occurrence or start transfers.
func (e *Engine) commitQueueReleaseLocked(i int, next DownloadQueue, release, resume bool) (int, error) {
	type previous struct {
		job         *Job
		status, err string
		retryAt     string
		retries     int
		held        bool
	}
	var released []previous
	old := e.queues[i]
	if release {
		for _, j := range e.jobs {
			if j.QueueID == old.ID && (j.QueueHeld || resume && (j.Status == "paused" || j.Status == "error")) {
				released = append(released, previous{j, j.Status, j.Error, j.QueueRetryAt, j.QueueRetryCount, j.QueueHeld})
				j.QueueHeld = false
				j.Status = "queued"
				j.Error = ""
				j.QueueRetryAt, j.QueueRetryCount = "", 0
			}
		}
	}
	if old == next && len(released) == 0 {
		return 0, nil
	}
	e.queues[i] = next
	if err := e.saveLocked(); err != nil {
		e.queues[i] = old
		for _, p := range released {
			p.job.QueueHeld, p.job.Status, p.job.Error = p.held, p.status, p.err
			p.job.QueueRetryAt, p.job.QueueRetryCount = p.retryAt, p.retries
		}
		return 0, err
	}
	return len(released), nil
}

func (e *Engine) runDueQueues(now time.Time) {
	// Fast path avoids holding the persistence lock on every engine tick.
	e.mu.Lock()
	pending := false
	for _, q := range e.queues {
		if q.ScheduledAt != "" || q.StopAt != "" || q.WeeklySchedule != nil {
			pending = true
			break
		}
	}
	e.mu.Unlock()
	if !pending {
		return
	}
	changed := false
	_ = e.queueChange(func() error {
		for i, q := range e.queues {
			if dueAt(q.StopAt, now) {
				q.StopAt = ""
				// If we missed both boundaries of a one-time window, do not
				// restart it just because the machine opened after the cutoff.
				q.ScheduledAt = ""
				if _, err := e.commitQueueStopLocked(i, q); err != nil {
					continue
				}
				changed = true
			}
			if q.WeeklySchedule != nil {
				if e.advanceWeeklyQueueLocked(i, q, now) {
					changed = true
				}
				continue
			}
			at, err := time.Parse(time.RFC3339Nano, q.ScheduledAt)
			if err == nil && !now.Before(at) {
				if _, err := e.releaseQueueLocked(i, false); err == nil {
					changed = true
				}
			}
		}
		return nil
	})
	if changed {
		e.broadcast()
	}
}

// Legacy jobs without positions remain ahead of explicitly appended jobs in their original FIFO order.
func sortQueueJobs(jobs []*Job) {
	sort.SliceStable(jobs, func(i, j int) bool { return jobs[i].QueuePosition < jobs[j].QueuePosition })
}

func (e *Engine) queueLastPositionLocked(id string) int {
	last := 0
	for _, j := range e.jobs {
		if j.QueueID == id && j.QueuePosition > last {
			last = j.QueuePosition
		}
	}
	return last
}

// MoveQueueJob moves a member one place in its current queue. Running
// transfers aren't interrupted; the persisted order affects subsequent starts.
func (e *Engine) MoveQueueJob(queueID, jobID string, delta int) error {
	if delta != -1 && delta != 1 {
		return errors.New("move a download up or down one place")
	}
	err := e.queueChange(func() error {
		if e.queueIndexLocked(queueID) < 0 {
			return errors.New("queue not found")
		}
		var members []*Job
		for i := len(e.jobs) - 1; i >= 0; i-- {
			if e.jobs[i].QueueID == queueID {
				members = append(members, e.jobs[i])
			}
		}
		sortQueueJobs(members)
		index := -1
		for i, j := range members {
			if j.ID == jobID {
				index = i
				break
			}
		}
		if index < 0 {
			return errors.New("download not found in this queue")
		}
		dest := index + delta
		if dest < 0 || dest >= len(members) {
			return errors.New("download is already at that end of the queue")
		}
		members[index], members[dest] = members[dest], members[index]
		old := make([]int, len(members))
		for i, j := range members {
			old[i] = j.QueuePosition
			j.QueuePosition = i + 1
		}
		if err := e.saveLocked(); err != nil {
			for i, j := range members {
				j.QueuePosition = old[i]
			}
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

// StopQueue holds this queue's unfinished transfers without deleting files or
// pausing unrelated work. A pending one-time or weekly schedule is cleared.
func (e *Engine) StopQueue(id string) (int, error) {
	count := 0
	err := e.queueChange(func() error {
		index := e.queueIndexLocked(id)
		if index < 0 {
			return errors.New("queue not found")
		}
		next := e.queues[index]
		next.ScheduledAt, next.StopAt, next.WeeklySchedule = "", "", nil
		var err error
		count, err = e.commitQueueStopLocked(index, next)
		return err
	})
	if err != nil {
		return 0, err
	}
	e.broadcast()
	e.kick()
	return count, nil
}

func (e *Engine) commitQueueStopLocked(index int, next DownloadQueue) (int, error) {
	type previous struct {
		job                       *Job
		status, schedule, retryAt string
		speed                     int64
	}
	var changed []previous
	oldQueue := e.queues[index]
	for _, j := range e.jobs {
		if j.QueueID != oldQueue.ID || j.QueueHeld || (j.Status != "downloading" && j.Status != "queued") {
			continue
		}
		changed = append(changed, previous{j, j.Status, j.ScheduledAt, j.QueueRetryAt, j.Speed})
		j.QueueHeld, j.Status, j.Speed, j.ScheduledAt = true, "held", 0, ""
		j.QueueRetryAt = ""
	}
	if len(changed) == 0 && oldQueue == next {
		return 0, nil
	}
	e.queues[index] = next
	if err := e.saveLocked(); err != nil {
		e.queues[index] = oldQueue
		for _, change := range changed {
			change.job.QueueHeld, change.job.Status, change.job.Speed, change.job.ScheduledAt = false, change.status, change.speed, change.schedule
			change.job.QueueRetryAt = change.retryAt
		}
		return 0, err
	}
	for _, change := range changed {
		if cancel := e.active[change.job.ID]; cancel != nil {
			cancel()
		}
	}
	return len(changed), nil
}

func dueAt(raw string, now time.Time) bool {
	at, err := time.Parse(time.RFC3339Nano, raw)
	return err == nil && !now.Before(at)
}

// RemoveFromQueue detaches downloads without deleting files, throwing away
// partial bytes, or starting anything. The full selection is atomic.
func (e *Engine) RemoveFromQueue(ids []string) error {
	if len(ids) == 0 || len(ids) > maxBatchLinks {
		return fmt.Errorf("select 1–%d downloads", maxBatchLinks)
	}
	err := e.queueChange(func() error {
		type oldMembership struct {
			job                            *Job
			id, status, scheduled, retryAt string
			position, retryCount           int
			held                           bool
		}
		var old []oldMembership
		seen := make(map[string]bool, len(ids))
		for _, id := range ids {
			if seen[id] {
				continue
			}
			seen[id] = true
			j, err := e.findLocked(id)
			if err != nil {
				return err
			}
			if j.QueueID == "" {
				return errors.New("every selected download must belong to a queue")
			}
			if _, running := e.active[id]; running || j.Status == "downloading" {
				return errors.New("pause the active downloads and wait for them to stop first")
			}
			old = append(old, oldMembership{j, j.QueueID, j.Status, j.ScheduledAt, j.QueueRetryAt, j.QueuePosition, j.QueueRetryCount, j.QueueHeld})
		}
		for _, item := range old {
			item.job.QueueID, item.job.QueuePosition, item.job.QueueHeld, item.job.ScheduledAt = "", 0, false, ""
			item.job.QueueRetryAt, item.job.QueueRetryCount = "", 0
			if item.job.Status == "held" || item.job.Status == "queued" {
				item.job.Status = "paused"
			}
		}
		if err := e.saveLocked(); err != nil {
			for _, item := range old {
				item.job.QueueID, item.job.QueuePosition, item.job.QueueHeld, item.job.Status, item.job.ScheduledAt = item.id, item.position, item.held, item.status, item.scheduled
				item.job.QueueRetryAt, item.job.QueueRetryCount = item.retryAt, item.retryCount
			}
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
	}
	return err
}
