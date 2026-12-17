package main

import (
	"errors"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

const propertiesTitle = "You Want Download - Download properties"

type propertiesSession struct{ id string }

func validPropertiesID(id string) bool {
	return len(id) > 0 && len(id) <= 128 && !strings.ContainsAny(id, "\x00\r\n")
}

// The isolated window has no generic main-application binding. In particular
// it may neither enumerate all downloads nor change a different job.
func (a *App) propertiesCall(s *propertiesSession, req schedulerRequest) (any, error) {
	if a.engine == nil || a.forceQuit.Load() {
		return nil, errors.New("download manager disconnected")
	}
	bad := errors.New("invalid download properties operation")
	if req.Method == "State" && len(req.Args) == 0 {
		j, err := a.engine.Get(s.id)
		if err != nil {
			return map[string]any{"items": []*downloader.Job{}}, nil
		}
		return map[string]any{"items": []*downloader.Job{j}, "configuredConnections": a.engine.ConfiguredConnections(), "queueName": a.engine.QueueNameForProperties(j.QueueID)}, nil
	}
	if len(req.Args) == 0 {
		return nil, bad
	}
	var id string
	if schedulerDecode(req.Args[0], &id) != nil || id != s.id {
		return nil, bad
	}
	switch req.Method {
	case "CompletedFileActions":
		if len(req.Args) == 1 {
			return a.CompletedFileActions(id), nil
		}
	case "ShowWindowsProperties":
		if len(req.Args) == 1 {
			return nil, a.ShowWindowsProperties(id)
		}
	case "Pause":
		if len(req.Args) == 1 {
			a.updateMu.Lock()
			defer a.updateMu.Unlock()
			if a.updateReady {
				return nil, errors.New("the app is restarting to install an update")
			}
			return nil, a.Pause(id)
		}
	case "Resume":
		if len(req.Args) == 1 {
			return nil, a.Resume(id)
		}
	case "ResumeOriginalLink":
		var original, mirror string
		if len(req.Args) == 3 && schedulerDecode(req.Args[1], &original) == nil && schedulerDecode(req.Args[2], &mirror) == nil {
			return nil, a.ResumeOriginalLink(id, original, mirror)
		}
	case "EditDownload":
		var edit *downloader.DownloadEdit
		if len(req.Args) == 2 && schedulerDecode(req.Args[1], &edit) == nil && edit != nil {
			a.updateMu.Lock()
			defer a.updateMu.Unlock()
			if a.updateReady {
				return nil, errors.New("the app is restarting to install an update")
			}
			next, err := a.EditDownload(id, *edit)
			if err == nil {
				s.id = next
			}
			return next, err
		}
	}
	return nil, bad
}
