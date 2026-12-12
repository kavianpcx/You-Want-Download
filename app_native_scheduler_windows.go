//go:build windows

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"time"
	"unsafe"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/logger"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	winopts "github.com/wailsapp/wails/v2/pkg/options/windows"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
	"golang.org/x/sys/windows"
)

var schedulerProcess struct {
	sync.Mutex
	child *exec.Cmd
	done  chan struct{}
}

func (a *App) stopQueueScheduler() {
	schedulerProcess.Lock()
	child, done := schedulerProcess.child, schedulerProcess.done
	schedulerProcess.Unlock()
	if child != nil {
		_ = child.Process.Kill()
		select {
		case <-done:
		case <-time.After(5 * time.Second):
		}
	}
}
func showSchedulerForPID(pid int) {
	user := windows.NewLazySystemDLL("user32.dll")
	title, _ := windows.UTF16PtrFromString(schedulerTitle)
	hwnd, _, _ := user.NewProc("FindWindowW").Call(0, uintptr(unsafe.Pointer(title)))
	if hwnd == 0 {
		return
	}
	var found uint32
	user.NewProc("GetWindowThreadProcessId").Call(hwnd, uintptr(unsafe.Pointer(&found)))
	if found != uint32(pid) {
		return
	}
	user.NewProc("ShowWindowAsync").Call(hwnd, 9) // SW_RESTORE
	user.NewProc("SetForegroundWindow").Call(hwnd)
}
func (a *App) OpenQueueScheduler(id, theme, language string) bool {
	if a.ctx == nil || a.engine == nil || a.forceQuit.Load() {
		return false
	}
	schedulerProcess.Lock()
	defer schedulerProcess.Unlock()
	if cmd := schedulerProcess.child; cmd != nil {
		showSchedulerForPID(cmd.Process.Pid)
		return true
	}
	exe, err := os.Executable()
	if err != nil {
		return false
	}
	cmd := exec.Command(exe, schedulerArgument)
	input, err := cmd.StdinPipe()
	if err != nil {
		return false
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		input.Close()
		return false
	}
	if err = cmd.Start(); err != nil {
		input.Close()
		output.Close()
		return false
	}
	scanner := schedulerScanner(output)
	started := make(chan bool, 1)
	go func() {
		var request schedulerRequest
		started <- schedulerRead(scanner, &request) == nil && request.Method == "ready" && len(request.Args) == 0
	}()
	boot := schedulerOpen{QueueID: id, Theme: theme, Language: language, Compact: !a.engine.HasQueues()}.normalized()
	setupDone := make(chan error, 1)
	go func() { setupDone <- schedulerWrite(input, boot) }()
	timer := time.NewTimer(12 * time.Second)
	defer timer.Stop()
	abort := func() {
		_ = cmd.Process.Kill()
		input.Close()
		output.Close()
		_ = cmd.Wait()
	}
	select {
	case err = <-setupDone:
		if err != nil {
			abort()
			return false
		}
	case <-timer.C:
		abort()
		return false
	}
	select {
	case ok := <-started:
		if !ok {
			abort()
			return false
		}
	case <-timer.C:
		abort()
		return false
	}
	done := make(chan struct{})
	schedulerProcess.child, schedulerProcess.done = cmd, done
	go func() {
		defer func() {
			input.Close()
			output.Close()
			exited := make(chan struct{})
			go func() { _ = cmd.Wait(); close(exited) }()
			select {
			case <-exited:
			case <-time.After(4 * time.Second):
				_ = cmd.Process.Kill()
				<-exited
			}
			schedulerProcess.Lock()
			if schedulerProcess.child == cmd {
				schedulerProcess.child, schedulerProcess.done = nil, nil
			}
			close(done)
			schedulerProcess.Unlock()
		}()
		for {
			var request schedulerRequest
			if schedulerRead(scanner, &request) != nil {
				return
			}
			value, err := a.schedulerCall(request)
			reply := schedulerReply{Value: value}
			if err != nil {
				reply.Error = err.Error()
			}
			if schedulerWrite(input, reply) != nil {
				return
			}
		}
	}()
	return true
}

// Read-only overlay adds companion initialization before the regular app
// scripts. All queue markup and behavior originate from the main app assets.
type schedulerAssets struct{ fs.FS }
type schedulerIndex struct {
	fs.File
	*bytes.Reader
}

func (s schedulerIndex) Read(p []byte) (int, error) { return s.Reader.Read(p) }
func (s schedulerIndex) Stat() (fs.FileInfo, error) {
	old, err := s.File.Stat()
	if err != nil {
		return nil, err
	}
	return schedulerInfo{old, s.Reader.Size()}, nil
}

type schedulerInfo struct {
	fs.FileInfo
	size int64
}

func (s schedulerInfo) Size() int64 { return s.size }
func (s schedulerAssets) Open(name string) (fs.File, error) {
	f, err := s.FS.Open(name)
	if err != nil || name != "frontend/dist/index.html" {
		return f, err
	}
	before, err := io.ReadAll(io.LimitReader(f, 2<<20))
	if err != nil {
		f.Close()
		return nil, err
	}
	header := []byte("<script src=\"appearance.js\"></script>")
	if !bytes.Contains(before, header) {
		f.Close()
		return nil, errors.New("scheduler shell assets unavailable")
	}
	after := bytes.Replace(before, header, []byte("<link rel=\"stylesheet\" href=\"queue-companion.css\"><script src=\"queue-companion.js\"></script>"+string(header)), 1)
	return schedulerIndex{File: f, Reader: bytes.NewReader(after)}, nil
}

type QueueSchedulerWindow struct {
	ctx     context.Context
	boot    schedulerOpen
	replies <-chan json.RawMessage
	gone    <-chan struct{}
	calls   sync.Mutex
	ready   bool
}

func (s *QueueSchedulerWindow) Init() schedulerOpen { return s.boot }
func (s *QueueSchedulerWindow) Ready() error {
	s.calls.Lock()
	defer s.calls.Unlock()
	if s.ready {
		return nil
	}
	if err := schedulerWrite(os.Stdout, schedulerRequest{Method: "ready"}); err != nil {
		return err
	}
	s.ready = true
	return nil
}
func (s *QueueSchedulerWindow) Call(method, args string) (string, error) {
	if len(method) > 32 || len(args) > 128<<10 {
		return "", errors.New("invalid scheduler operation")
	}
	s.calls.Lock()
	defer s.calls.Unlock()
	if !s.ready {
		return "", errors.New("scheduler unavailable")
	}
	var parsed []json.RawMessage
	if schedulerDecode([]byte(args), &parsed) != nil {
		return "", errors.New("invalid scheduler parameters")
	}
	if schedulerWrite(os.Stdout, schedulerRequest{method, parsed}) != nil {
		return "", errors.New("download manager disconnected")
	}
	reply, ok := <-s.replies
	if !ok {
		return "", errors.New("download manager disconnected")
	}
	return string(reply), nil
}
func schedulerWindowSize(compact bool) (width, height, minWidth, minHeight int) {
	if compact {
		return 416, 212, 310, 198
	}
	return 900, 650, 780, 540
}
func (s *QueueSchedulerWindow) SetCompact(compact bool) {
	width, height, minWidth, minHeight := schedulerWindowSize(compact)
	wailsruntime.WindowSetMinSize(s.ctx, minWidth, minHeight)
	wailsruntime.WindowSetSize(s.ctx, width, height)
	wailsruntime.WindowCenter(s.ctx)
}
func (s *QueueSchedulerWindow) Close() { wailsruntime.Quit(s.ctx) }
func tryQueueSchedulerMode() bool {
	if len(os.Args) != 2 || os.Args[1] != schedulerArgument {
		return false
	}
	scanner := schedulerScanner(os.Stdin)
	var boot schedulerOpen
	if schedulerRead(scanner, &boot) != nil {
		return true
	}
	cfg, err := os.UserConfigDir()
	if err != nil {
		return true
	}
	replies := make(chan json.RawMessage, 1)
	gone := make(chan struct{})
	go func() {
		defer close(gone)
		defer close(replies)
		for {
			var frame json.RawMessage
			if schedulerRead(scanner, &frame) != nil {
				return
			}
			select {
			case replies <- frame:
			default:
				return
			}
		}
	}()
	child := &QueueSchedulerWindow{boot: boot.normalized(), replies: replies, gone: gone}
	width, height, minWidth, minHeight := schedulerWindowSize(boot.Compact)
	_ = wails.Run(&options.App{
		Title: schedulerTitle, Width: width, Height: height, MinWidth: minWidth, MinHeight: minHeight,
		Frameless:        true,
		BackgroundColour: &options.RGBA{R: 15, G: 19, B: 27, A: 255},
		LogLevel:         logger.ERROR,
		AssetServer:      &assetserver.Options{Assets: schedulerAssets{assets}},
		Windows:          &winopts.Options{WebviewUserDataPath: filepath.Join(cfg, "YouWantDownload", "SchedulerWebView")},
		OnStartup: func(ctx context.Context) {
			child.ctx = ctx
			go func() {
				select {
				case <-child.gone:
					wailsruntime.Quit(ctx)
				case <-ctx.Done():
				}
			}()
		},
		Bind: []interface{}{child},
	})
	return true
}
