package main

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"

	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

const originalDesign = "original"
const designV2 = "v2"

type interfaceDesignState struct {
	mu         sync.Mutex
	path       string
	current    string
	launchedV2 bool
	ready      bool
	restart    *exec.Cmd
}

func interfaceDesignPath() string {
	config, err := os.UserConfigDir()
	if err != nil {
		config, _ = os.UserHomeDir()
	}
	if config == "" {
		return ""
	}
	return filepath.Join(config, "YouWantDownload", "interface-design")
}

func readInterfaceDesign(path string) string {
	data, err := os.ReadFile(path)
	if err == nil && strings.TrimSpace(string(data)) == designV2 {
		return designV2
	}
	return originalDesign
}

func saveInterfaceDesign(path, design string) error {
	if path == "" {
		return errors.New("The settings folder is unavailable.")
	}
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	f, err := os.CreateTemp(filepath.Dir(path), ".interface-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.WriteString(design + "\n")
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), path)
}

func (a *App) InterfaceDesign() string {
	a.interfaceDesign.mu.Lock()
	defer a.interfaceDesign.mu.Unlock()
	if a.interfaceDesign.current == designV2 {
		return designV2
	}
	return originalDesign
}

func (a *App) ApplyInterfaceDesign(design string) error {
	if design != originalDesign && design != designV2 {
		return errors.New("Unknown interface design.")
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateInProgress || a.updateReady {
		return errors.New("Finish the app update before switching designs.")
	}
	d := &a.interfaceDesign
	d.mu.Lock()
	defer d.mu.Unlock()
	if d.restart != nil {
		return errors.New("The app is already restarting.")
	}
	if design == d.current {
		return nil
	}
	return a.restartWithInterfaceLocked(design)
}

func (a *App) ConfirmInterfaceDesignReady() {
	d := &a.interfaceDesign
	d.mu.Lock()
	defer d.mu.Unlock()
	if d.launchedV2 && d.restart == nil {
		d.ready = true
	}
}

func (a *App) fallbackInterfaceDesign() {
	d := &a.interfaceDesign
	d.mu.Lock()
	defer d.mu.Unlock()
	if d.launchedV2 && !d.ready && d.restart == nil && !a.forceQuit.Load() {
		// If the preference folder becomes unwritable, Original can still boot once.
		_ = a.restartWithInterfaceLocked(originalDesign)
	}
}

func (a *App) restartWithInterfaceLocked(design string) error {
	d := &a.interfaceDesign
	if a.ctx == nil || a.engine == nil {
		return errors.New("The app is not ready to restart.")
	}
	executable, err := os.Executable()
	if err != nil {
		return err
	}
	cmd := exec.Command(executable)
	if err := saveInterfaceDesign(d.path, design); err != nil {
		if !(d.launchedV2 && !d.ready && design == originalDesign) {
			return err
		}
		cmd.Args = append(cmd.Args, "--interface-original-once")
	}
	d.restart = cmd
	a.forceQuit.Store(true)
	// Shutdown uses the existing engine safe stop: active transfers become queued,
	// workers finish saving partials, and explicitly paused transfers stay paused.
	go wailsruntime.Quit(a.ctx)
	return nil
}
