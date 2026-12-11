package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"reflect"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

const schedulerArgument = "--ywd-private-queue-scheduler"
const schedulerTitle = "You Want Download - Queues"
const schedulerFrameLimit = 8 << 20

type schedulerOpen struct {
	QueueID  string `json:"queueId"`
	Theme    string `json:"theme"`
	Language string `json:"language"`
}
type schedulerRequest struct {
	Method string            `json:"method"`
	Args   []json.RawMessage `json:"args"`
}
type schedulerReply struct {
	Value any    `json:"value"`
	Error string `json:"error,omitempty"`
}
type schedulerJob struct {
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
type schedulerState struct {
	Queues   []downloader.DownloadQueue `json:"queues"`
	Items    []schedulerJob             `json:"items"`
	Settings struct {
		Concurrency int `json:"concurrency"`
	} `json:"settings"`
}

func schedulerSnapshot(in downloader.Snapshot) schedulerState {
	out := schedulerState{Queues: in.Queues, Items: make([]schedulerJob, 0, len(in.Items))}
	out.Settings.Concurrency = in.Settings.Concurrency
	for _, j := range in.Items {
		if j == nil {
			continue
		}
		out.Items = append(out.Items, schedulerJob{j.QueueID, j.QueuePosition, j.QueueHeld, j.ID, j.FileName, j.Status, j.Total, j.Downloaded, j.Speed, j.QueueRetryAt, j.QueueRetryCount})
	}
	return out
}
func (s schedulerOpen) normalized() schedulerOpen {
	if len(s.QueueID) > 128 || strings.ContainsAny(s.QueueID, "\x00\r\n") {
		s.QueueID = ""
	}
	switch s.Theme {
	case "cinema", "light", "cute", "black", "matrix":
	default:
		s.Theme = "classic"
	}
	if s.Language != "fa" {
		s.Language = "en"
	}
	return s
}
func schedulerScanner(r io.Reader) *bufio.Scanner {
	s := bufio.NewScanner(r)
	s.Buffer(make([]byte, 4096), schedulerFrameLimit)
	return s
}
func schedulerDecode(raw []byte, target any) error {
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	if err := d.Decode(target); err != nil {
		return err
	}
	if d.Decode(new(any)) != io.EOF {
		return errors.New("invalid scheduler data")
	}
	return nil
}
func schedulerRead(s *bufio.Scanner, value any) error {
	if !s.Scan() {
		if err := s.Err(); err != nil {
			return err
		}
		return io.EOF
	}
	return schedulerDecode(s.Bytes(), value)
}
func schedulerWrite(w io.Writer, value any) error {
	raw, err := json.Marshal(value)
	if err != nil {
		return err
	}
	if len(raw) >= schedulerFrameLimit-1 {
		return errors.New("too many entries for the separate scheduler window")
	}
	_, err = w.Write(append(raw, '\n'))
	return err
}
func (a *App) schedulerCall(q schedulerRequest) (any, error) {
	// Only explicitly named Scheduler operations, never the main app API.
	if q.Method == "State" {
		if a.engine == nil || len(q.Args) != 0 {
			return nil, errors.New("scheduler unavailable")
		}
		return schedulerSnapshot(a.engine.Snapshot()), nil
	}
	var f any
	switch q.Method {
	case "CreateQueue":
		f = a.CreateQueue
	case "RenameQueue":
		f = a.RenameQueue
	case "DeleteQueue":
		f = a.DeleteQueue
	case "StartQueue":
		f = a.StartQueue
	case "StopQueue":
		f = a.StopQueue
	case "AssignQueue":
		f = a.AssignQueue
	case "RemoveFromQueue":
		f = a.RemoveFromQueue
	case "MoveQueueJob":
		f = a.MoveQueueJob
	case "SetQueueConcurrency":
		f = a.SetQueueConcurrency
	case "SetQueueRetryLimit":
		f = a.SetQueueRetryLimit
	case "ScheduleQueue":
		f = a.ScheduleQueue
	case "ScheduleQueueWindow":
		f = a.ScheduleQueueWindow
	case "ScheduleQueueWeekly":
		f = a.ScheduleQueueWeekly
	default:
		return nil, errors.New("operation is not available in the scheduler")
	}
	fn := reflect.ValueOf(f)
	if fn.Type().NumIn() != len(q.Args) {
		return nil, errors.New("incorrect queue arguments")
	}
	argv := make([]reflect.Value, 0, len(q.Args))
	for i, raw := range q.Args {
		v := reflect.New(fn.Type().In(i))
		if bytes.Equal(bytes.TrimSpace(raw), []byte("null")) || schedulerDecode(raw, v.Interface()) != nil {
			return nil, errors.New("invalid queue arguments")
		}
		argv = append(argv, v.Elem())
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady || a.updateInProgress || a.forceQuit.Load() {
		return nil, errors.New("The download manager is restarting. Try again after it opens.")
	}
	out := fn.Call(argv)
	if err, _ := out[len(out)-1].Interface().(error); err != nil {
		return nil, err
	}
	if len(out) == 2 {
		return out[0].Interface(), nil
	}
	return nil, nil
}
