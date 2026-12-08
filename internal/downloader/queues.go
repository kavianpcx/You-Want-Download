package downloader

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

const maxBatchLinks = 200

type DownloadQueue struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	ScheduledAt string `json:"scheduledAt,omitempty"`
}

type BatchReviewRow struct {
	URL   string `json:"url"`
	Error string `json:"error,omitempty"`
}

type BatchRequest struct {
	URLs      []string `json:"urls"`
	Directory string   `json:"directory"`
	QueueID   string   `json:"queueId"`
	QueueName string   `json:"queueName"`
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
			e.queues = append(append([]DownloadQueue(nil), oldQueues...), DownloadQueue{ID: queueID, Name: name})
		} else {
			i := e.queueIndexLocked(queueID)
			if i < 0 {
				return errors.New("queue not found")
			}
			if e.queues[i].ScheduledAt != "" {
				return errors.New("clear the queue schedule before adding more links")
			}
		}
		if err := os.MkdirAll(dir, 0755); err != nil {
			rollback()
			return err
		}
		existing := make(map[string]bool)
		for _, j := range e.jobs {
			if j.QueueID == queueID && j.Status != "completed" {
				existing[batchURLKey(j.URL)] = true
			}
		}
		now := time.Now().UTC().Format(time.RFC3339)
		for _, row := range rows {
			if existing[batchURLKey(row.URL)] {
				rollback()
				return errors.New("a selected link is already in this queue")
			}
			target, err := e.uniqueTargetLocked(dir, nameFromURL(row.URL))
			if err != nil {
				rollback()
				return err
			}
			j := &Job{ID: newID(), URL: row.URL, FileName: filepath.Base(target), Directory: dir, Target: target, Status: "held", CreatedAt: now, QueueID: queueID, QueueHeld: true, Connections: e.settings.Segments}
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

func (e *Engine) queueIndexLocked(id string) int {
	for i, queue := range e.queues {
		if queue.ID == id {
			return i
		}
	}
	return -1
}

func (e *Engine) ScheduleQueue(id, at string) error {
	if at != "" {
		t, err := time.Parse(time.RFC3339, at)
		if err != nil || !t.After(time.Now()) {
			return errors.New("choose a future start time")
		}
		at = t.UTC().Format(time.RFC3339Nano)
	}
	err := e.queueChange(func() error {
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
		old := e.queues[i].ScheduledAt
		e.queues[i].ScheduledAt = at
		if err := e.saveLocked(); err != nil {
			e.queues[i].ScheduledAt = old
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
		count, err = e.releaseQueueLocked(i)
		return err
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return count, err
}

func (e *Engine) releaseQueueLocked(i int) (int, error) {
	var released []*Job
	old := e.queues[i].ScheduledAt
	for _, j := range e.jobs {
		if j.QueueID == e.queues[i].ID && j.QueueHeld {
			j.QueueHeld = false
			j.Status = "queued"
			released = append(released, j)
		}
	}
	if old == "" && len(released) == 0 {
		return 0, nil
	}
	e.queues[i].ScheduledAt = ""
	if err := e.saveLocked(); err != nil {
		e.queues[i].ScheduledAt = old
		for _, j := range released {
			j.QueueHeld = true
			j.Status = "held"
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
		if q.ScheduledAt != "" {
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
			at, err := time.Parse(time.RFC3339Nano, q.ScheduledAt)
			if err == nil && !now.Before(at) {
				if _, err := e.releaseQueueLocked(i); err == nil {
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
