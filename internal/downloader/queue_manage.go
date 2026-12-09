package downloader

import (
	"errors"
	"strings"
	"unicode"
	"unicode/utf8"
)

// RenameQueue preserves the queue ID, ordering, schedule and every member.
func (e *Engine) RenameQueue(id, name string) error {
	name = strings.TrimSpace(name)
	if name == "" || utf8.RuneCountInString(name) > 80 || strings.ContainsFunc(name, unicode.IsControl) {
		return errors.New("enter a queue name of 1–80 characters")
	}
	err := e.queueChange(func() error {
		i := e.queueIndexLocked(id)
		if i < 0 {
			return errors.New("queue not found")
		}
		for _, q := range e.queues {
			if q.ID != id && strings.EqualFold(q.Name, name) {
				return errors.New("a queue with that name already exists")
			}
		}
		old := e.queues[i].Name
		e.queues[i].Name = name
		if err := e.saveLocked(); err != nil {
			e.queues[i].Name = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
	}
	return err
}

// DeleteQueue drops the schedule and detaches its members without deleting or
// restarting their files. Active transfers must first be paused by the user.
func (e *Engine) DeleteQueue(id string) error {
	err := e.queueChange(func() error {
		i := e.queueIndexLocked(id)
		if i < 0 {
			return errors.New("queue not found")
		}
		for _, j := range e.jobs {
			if j.QueueID == id && (e.active[j.ID] != nil || j.Status == "downloading") {
				return errors.New("pause this queue and wait for its active downloads to stop first")
			}
		}
		old := e.queues
		next := append([]DownloadQueue(nil), old[:i]...)
		e.queues = append(next, old[i+1:]...)
		originals := map[*Job]Job{}
		for _, j := range e.jobs {
			if j.QueueID != id {
				continue
			}
			originals[j] = *j
			j.QueueID, j.ScheduledAt, j.QueueRetryAt = "", "", ""
			j.QueuePosition, j.QueueRetryCount, j.QueueHeld = 0, 0, false
			if j.Status == "held" || j.Status == "queued" {
				j.Status = "paused"
			}
		}
		if err := e.saveLocked(); err != nil {
			e.queues = old
			for job, original := range originals {
				*job = original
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
