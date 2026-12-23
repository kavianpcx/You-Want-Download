package downloader

import (
	"errors"
	"strings"
)

// QueueListJob is the queue UI projection. Never send download URLs or paths
// to the separate window, or copy worker-owned range and route slices.
type QueueListJob struct {
	SpeedLimitKiB   int    `json:"speedLimitKiB,omitempty"`
	Priority        string `json:"priority,omitempty"`
	QueueID         string `json:"queueId,omitempty"`
	QueuePosition   int    `json:"queuePosition"`
	QueueHeld       bool   `json:"queueHeld"`
	ID              string `json:"id"`
	FileName        string `json:"fileName"`
	Status          string `json:"status"`
	Total           *int64 `json:"total"`
	Downloaded      int64  `json:"downloaded"`
	Speed           int64  `json:"speed"`
	QueueRetryAt    string `json:"queueRetryAt,omitempty"`
	QueueRetryCount int    `json:"queueRetryCount,omitempty"`
}

type QueueListState struct {
	Queues   []DownloadQueue `json:"queues"`
	Items    []QueueListJob  `json:"items"`
	Settings struct {
		Concurrency          int `json:"concurrency"`
		EffectiveConcurrency int `json:"effectiveConcurrency"`
	} `json:"settings"`
}

func queueListJob(j *Job) QueueListJob {
	var total *int64
	if j.Total != nil {
		x := *j.Total
		total = &x
	}
	return QueueListJob{
		SpeedLimitKiB: j.SpeedLimitKiB, Priority: j.Priority, QueueID: j.QueueID, QueuePosition: j.QueuePosition, QueueHeld: j.QueueHeld,
		ID: j.ID, FileName: j.FileName, Status: j.Status, Total: total,
		Downloaded: j.Downloaded, Speed: j.Speed, QueueRetryAt: j.QueueRetryAt,
		QueueRetryCount: j.QueueRetryCount,
	}
}

func (e *Engine) QueueListState() QueueListState {
	e.mu.Lock()
	defer e.mu.Unlock()
	var out QueueListState
	out.Queues = append([]DownloadQueue(nil), e.queues...)
	out.Items = []QueueListJob{}
	out.Settings.Concurrency = e.settings.Concurrency
	out.Settings.EffectiveConcurrency = trafficSettings(e.settings, e.trafficMode, e.trafficProfiles).Concurrency
	for i := range out.Queues {
		if policy := out.Queues[i].WeeklySchedule; policy != nil {
			cp := *policy
			cp.Weekdays = append([]int(nil), policy.Weekdays...)
			out.Queues[i].WeeklySchedule = &cp
		}
	}
	for _, j := range e.jobs {
		if j.QueueID != "" {
			out.Items = append(out.Items, queueListJob(j))
		}
	}
	return out
}

const QueueImportPageSize = 50

type QueueImportResult struct {
	Total int            `json:"total"`
	Items []QueueListJob `json:"items"`
}

// QueueImportPage scans the live list but only allocates rows for one page.
// Complete files are filtered before matching; history never crosses IPC.
func (e *Engine) QueueImportPage(query string, page int) (QueueImportResult, error) {
	if len(query) > 1024 || page < 0 || page > int(^uint(0)>>1)/QueueImportPageSize {
		return QueueImportResult{}, errors.New("invalid download page")
	}
	query = strings.ToLower(strings.TrimSpace(query))
	start := page * QueueImportPageSize
	out := QueueImportResult{Items: make([]QueueListJob, 0, QueueImportPageSize)}
	e.mu.Lock()
	defer e.mu.Unlock()
	for _, job := range e.jobs {
		if job.Status == "completed" || (query != "" && !containsImportName(job.FileName, query)) {
			continue
		}
		if out.Total >= start && len(out.Items) < QueueImportPageSize {
			out.Items = append(out.Items, queueListJob(job))
		}
		out.Total++
	}
	return out, nil
}

func containsImportName(name, lowerQuery string) bool {
	// Searching lowercase names is common and needs no temporary lowercase copy.
	return strings.Contains(name, lowerQuery) || strings.Contains(strings.ToLower(name), lowerQuery)
}
