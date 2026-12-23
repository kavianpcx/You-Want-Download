package downloader

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

const maxPastedBytes = 1 << 20

type PastedLinkRow struct {
	URL    string `json:"url"`
	Status string `json:"status"`
	Reason string `json:"reason,omitempty"`
}

type ReviewedDownloadsRequest struct {
	QueueID         string   `json:"queueId,omitempty"`
	Hold            bool     `json:"hold,omitempty"`
	OperationID     string   `json:"operationId,omitempty"`
	DuplicateAction string   `json:"duplicateAction,omitempty"`
	URLs            []string `json:"urls"`
	Directory       string   `json:"directory"`
}

// Require a link boundary so URL-like strings inside another URL's query or an
// identifier aren't inadvertently turned into extra independent downloads.
var pastedScheme = regexp.MustCompile(`(?i)(?:^|[\s\p{Z}<>()\[\]{}"'“”‘’«»,;，；=：])([a-z][a-z0-9+.-]*://)`)
var nextPastedScheme = regexp.MustCompile(`(?i)^[,;，；][a-z][a-z0-9+.-]*://`)

func ReviewPastedLinks(input string) ([]PastedLinkRow, error) {
	if len(input) > maxPastedBytes {
		return nil, errors.New("pasted text must be at most 1 MiB")
	}
	// A URL occupying an entire line is explicit input rather than prose. Keep
	// its punctuation and case exactly as entered (notably signed query data).
	// Other lines retain the established prose parsing and validation rules.
	links := make([]string, 0)
	for _, line := range strings.Split(input, "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		if explicitPastedURL(line) {
			links = append(links, line)
		} else {
			endOfPrevious := 0
			for _, match := range pastedScheme.FindAllStringSubmatchIndex(line, -1) {
				start := match[2]
				if start < endOfPrevious {
					continue
				}
				previous := rune(0)
				if start > 0 {
					previous, _ = utf8.DecodeLastRuneInString(line[:start])
				}
				end := pastedEnd(line, start, previous)
				links = append(links, line[start:end])
				endOfPrevious = end
				if len(links) > maxBatchLinks {
					return nil, fmt.Errorf("review up to %d links at a time", maxBatchLinks)
				}
			}
		}
		if len(links) > maxBatchLinks {
			return nil, fmt.Errorf("review up to %d links at a time", maxBatchLinks)
		}
	}
	return reviewPastedRows(links), nil
}

func explicitPastedURL(line string) bool {
	if strings.IndexFunc(line, unicode.IsSpace) >= 0 || strings.ContainsAny(line, "<>\"") {
		return false
	}
	if _, err := validateURL(line); err != nil {
		return false
	}
	// A comma-separated prose-style list without a query is still handled
	// by the established parser. Query values may legitimately contain URLs.
	if !strings.Contains(line, "?") {
		for _, separator := range []string{",", ";", "，", "；"} {
			for _, scheme := range []string{"http://", "https://"} {
				if strings.Contains(strings.ToLower(line), separator+scheme) {
					return false
				}
			}
		}
	}
	return true
}

func pastedEnd(s string, start int, previous rune) int {
	end := start
	parens, brackets, braces := 0, 0, 0
	for end < len(s) {
		r, n := utf8.DecodeRuneInString(s[end:])
		if unicode.IsSpace(r) || unicode.IsControl(r) || strings.ContainsRune(`<>"'\`+"“”‘’«»", r) {
			break
		}
		if r == ',' || r == ';' || r == '，' || r == '；' {
			if nextPastedScheme.MatchString(s[end:]) {
				break
			}
		}
		switch r {
		case '(':
			parens++
		case '[':
			brackets++
		case '{':
			braces++
		case ')':
			if parens == 0 {
				goto trimmed
			}
			parens--
		case ']':
			if brackets == 0 {
				goto trimmed
			}
			brackets--
		case '}':
			if braces == 0 {
				goto trimmed
			}
			braces--
		}
		end += n
	}
trimmed:
	if !strings.ContainsRune(`<"'[({`+"“‘«", previous) {
		// Plain prose commonly identifies sentence punctuation this way. Angle-
		// bracket or Markdown-wrapped links preserve punctuation inside the wrapper.
		end = start + len(strings.TrimRightFunc(s[start:end], func(r rune) bool { return strings.ContainsRune(".,;:!?،؛。！？", r) }))
	}
	return end
}

func reviewPastedRows(links []string) []PastedLinkRow {
	rows := make([]PastedLinkRow, 0, len(links))
	seen := make(map[string]bool, len(links))
	for _, link := range links {
		row := PastedLinkRow{URL: strings.TrimSpace(link), Status: "valid"}
		switch {
		case len(row.URL) > 8192:
			row = PastedLinkRow{Status: "invalid", Reason: "URL exceeds 8,192 bytes"}
		default:
			value, err := validateURL(row.URL)
			if err != nil || batchURLKey(value) == "" {
				if u, parseErr := url.Parse(row.URL); parseErr == nil && u.User != nil {
					u.User = nil
					row.URL = u.String()
				}
				row.Status, row.Reason = "invalid", "Enter a direct HTTP(S) URL with a hostname and no credentials."
			} else {
				row.URL = value
				key := batchURLKey(value)
				if seen[key] {
					row.Status, row.Reason = "duplicate", "This link already appears in the review."
				}
				seen[key] = true
			}
		}
		rows = append(rows, row)
	}
	return rows
}

func (e *Engine) AddReviewedDownloads(arg ReviewedDownloadsRequest) ([]string, error) {
	if arg.Hold && arg.QueueID != "" {
		return nil, errors.New("choose only one timing mode")
	}
	if arg.DuplicateAction != "" && arg.DuplicateAction != "keep" {
		return nil, errors.New("invalid batch duplicate decision")
	}
	if len(arg.URLs) == 0 || len(arg.URLs) > maxBatchLinks {
		return nil, fmt.Errorf("select 1–%d reviewed links", maxBatchLinks)
	}
	rows := reviewPastedRows(arg.URLs)
	for i, row := range rows {
		if row.Status != "valid" {
			return nil, fmt.Errorf("link %d: %s", i+1, row.Reason)
		}
	}
	if arg.Directory != "" && !filepath.IsAbs(arg.Directory) {
		return nil, errors.New("choose an absolute download folder")
	}
	ids := make([]string, 0, len(rows))
	fingerprint, err := reviewFingerprint(arg.OperationID, arg)
	if err != nil {
		return nil, err
	}
	err = e.queueChange(func() error {
		if found, err := e.reviewReceiptLocked(arg.OperationID, fingerprint, len(rows)); err != nil {
			return err
		} else if len(found) > 0 {
			ids = found
			return nil
		}
		oldJobs := e.jobs
		rollback := func(err error) error { e.jobs = oldJobs; return err }
		now := time.Now().UTC().Format(time.RFC3339)
		position := 0
		queueRunning := false
		if arg.QueueID != "" {
			idx := e.queueIndexLocked(arg.QueueID)
			if idx < 0 {
				return errors.New("queue not found")
			}
			position = e.queueLastPositionLocked(arg.QueueID)
			queueRunning = e.queueAdmissionRunningLocked(idx, time.Now())
		}
		for index, row := range rows {
			dir := arg.Directory
			if dir == "" {
				dir = e.settings.DownloadDirectory
				if e.settings.SeparatePrograms && e.settings.ProgramsDirectory != "" && isInstaller("", row.URL) {
					dir = e.settings.ProgramsDirectory
				}
			}
			dir, err := filepath.Abs(dir)
			if err != nil {
				return rollback(err)
			}
			if err = os.MkdirAll(dir, 0755); err != nil {
				return rollback(err)
			}
			target, err := e.targetForAddLocked(dir, nameFromURL(row.URL), row.URL, arg.DuplicateAction)
			if err != nil {
				return rollback(err)
			}
			j := &Job{ID: newID(), URL: row.URL, FileName: filepath.Base(target), Directory: dir, Target: target, Status: "queued", CreatedAt: now}
			if arg.Hold {
				j.QueueHeld, j.Status = true, "held"
			}
			if arg.QueueID != "" {
				position++
				j.QueueID, j.QueuePosition = arg.QueueID, position
				if !queueRunning {
					j.Status, j.QueueHeld = "held", true
				}
			}
			j.ReviewOperationID, j.ReviewFingerprint, j.ReviewOrder = arg.OperationID, fingerprint, index
			setNewTransferLayout(j)
			e.jobs = append([]*Job{j}, e.jobs...)
			ids = append(ids, j.ID)
		}
		if err := e.saveLocked(); err != nil {
			return rollback(err)
		}
		return nil
	})
	if err != nil {
		return nil, err
	}
	e.broadcast()
	e.kick()
	return ids, nil
}

// Existing queue admission never releases the queue or changes its schedule.
// A future trigger or a due stop remains authoritative. Otherwise a queue
// with released work can accept a new eligible member within its limits.
// Caller holds the engine lock and has validated the queue index.
func (e *Engine) queueAdmissionRunningLocked(index int, now time.Time) bool {
	q := e.queues[index]
	if q.ScheduledAt != "" || dueAt(q.StopAt, now) || (q.WeeklySchedule != nil && q.WeeklySchedule.LocalTime == "" && dueAt(q.WeeklySchedule.NextAt, now)) {
		return false
	}
	for _, existing := range e.jobs {
		if existing.QueueID == q.ID && !existing.QueueHeld && (existing.Status == "downloading" || existing.Status == "queued") {
			return true
		}
	}
	return false
}
