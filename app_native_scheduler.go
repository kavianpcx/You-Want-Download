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
	Design       string `json:"design,omitempty"`
	PropertyID   string `json:"propertyId,omitempty"`
	SuggestedURL string `json:"suggestedUrl,omitempty"`
	QueueID      string `json:"queueId"`
	Theme        string `json:"theme"`
	Language     string `json:"language"`
	Compact      bool   `json:"compact"`
}
type schedulerRequest struct {
	Method string            `json:"method"`
	Args   []json.RawMessage `json:"args"`
}
type schedulerReply struct {
	Value any    `json:"value"`
	Error string `json:"error,omitempty"`
}

func (s schedulerOpen) normalized() schedulerOpen {
	if len(s.QueueID) > 128 || strings.ContainsAny(s.QueueID, "\x00\r\n") {
		s.QueueID = ""
	}
	if !validPropertiesID(s.PropertyID) {
		s.PropertyID = ""
	}
	if s.Design != "v2" || s.PropertyID == "" {
		s.Design = ""
	}
	if len(s.SuggestedURL) > 8192 {
		s.SuggestedURL = ""
	}
	switch s.Theme {
	case "cinema", "light", "cute", "black", "matrix":
	default:
		s.Theme = "classic"
	}
	switch s.Language {
	case "en", "fa", "es", "tr", "ar", "fr", "de", "ja", "ko", "zh-Hans":
	default:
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
		return a.engine.QueueListState(), nil
	}
	var f any
	switch q.Method {
	case "QueueImportPage":
		return schedulerImportPage(a.engine, q.Args)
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

func (a *App) QueueImportPage(query string, page int) (downloader.QueueImportResult, error) {
	if a.engine == nil {
		return downloader.QueueImportResult{}, errors.New("scheduler unavailable")
	}
	return a.engine.QueueImportPage(query, page)
}

func schedulerImportPage(engine *downloader.Engine, args []json.RawMessage) (downloader.QueueImportResult, error) {
	var query *string
	var page *int
	if engine == nil || len(args) != 2 || schedulerDecode(args[0], &query) != nil ||
		schedulerDecode(args[1], &page) != nil || query == nil || page == nil {
		return downloader.QueueImportResult{}, errors.New("invalid download page")
	}
	return engine.QueueImportPage(*query, *page)
}
