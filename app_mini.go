package main

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"sync"

	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

// One primary window, one download session. Mini mode changes presentation
// and native geometry only; no new window, polling loop or download engine.
type miniModeState struct {
	mu                                       sync.Mutex
	active, pinned, loaded, restoreMaximized bool
	compact                                  bool
	restoreWidth, restoreHeight              int
	restorePosition, lastPosition            *miniPoint
}
type miniPoint struct {
	X int32 `json:"x"`
	Y int32 `json:"y"`
}
type MiniModeStatus struct {
	Enabled     bool `json:"enabled"`
	AlwaysOnTop bool `json:"alwaysOnTop"`
}

func (a *App) miniPositionPath() string {
	if a.startupConfig == "" {
		return ""
	}
	return filepath.Join(a.startupConfig, "YouWantDownload", "mini-position.json")
}
func loadMiniPoint(path string) *miniPoint {
	if path == "" {
		return nil
	}
	f, err := os.Open(path)
	if err != nil {
		return nil
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 257))
	if err != nil || len(data) > 256 {
		return nil
	}
	var p *miniPoint
	if json.Unmarshal(data, &p) != nil {
		return nil
	}
	return p
}
func saveMiniPoint(path string, p *miniPoint) {
	if path == "" || p == nil {
		return
	}
	dir := filepath.Dir(path)
	if os.MkdirAll(dir, 0700) != nil {
		return
	}
	file, err := os.CreateTemp(dir, ".mini-position-*")
	if err != nil {
		return
	}
	name := file.Name()
	defer os.Remove(name)
	err = json.NewEncoder(file).Encode(p)
	if closeErr := file.Close(); err == nil {
		err = closeErr
	}
	if err == nil {
		_ = os.Rename(name, path)
	}
}

func (a *App) SetMiniMode(enabled, alwaysOnTop bool) (MiniModeStatus, error) {
	m := &a.mini
	m.mu.Lock()
	defer m.mu.Unlock()
	state := func() MiniModeStatus { return MiniModeStatus{m.active, m.pinned} }
	if a.ctx == nil {
		return state(), errors.New("main window is unavailable")
	}
	if enabled == m.active {
		// Idempotent ordinary Add restores do not change unrelated window geometry.
		if enabled && m.pinned != alwaysOnTop {
			wailsruntime.WindowSetAlwaysOnTop(a.ctx, alwaysOnTop)
			m.pinned = alwaysOnTop
		}
		return state(), nil
	}
	if enabled {
		if wailsruntime.WindowIsFullscreen(a.ctx) {
			return state(), errors.New("exit full screen before opening Mini Mode")
		}
		if wailsruntime.WindowIsMinimised(a.ctx) {
			wailsruntime.WindowUnminimise(a.ctx)
		}
		m.restoreMaximized = wailsruntime.WindowIsMaximised(a.ctx)
		if m.restoreMaximized {
			wailsruntime.WindowUnmaximise(a.ctx)
		}
		m.restoreWidth, m.restoreHeight = wailsruntime.WindowGetSize(a.ctx)
		m.restorePosition = currentMiniPoint()
		if !m.loaded {
			m.loaded = true
			m.lastPosition = loadMiniPoint(a.miniPositionPath())
		}
		wailsruntime.WindowSetMinSize(a.ctx, 300, 190)
		wailsruntime.WindowSetSize(a.ctx, 344, 204)
		if !moveMiniPoint(m.lastPosition) {
			wailsruntime.WindowCenter(a.ctx)
		}
		wailsruntime.WindowSetAlwaysOnTop(a.ctx, alwaysOnTop)
		m.active, m.pinned, m.compact = true, alwaysOnTop, false
		return state(), nil
	}
	// Remember only a complete rectangle inside an actual work area. No raw
	// coordinates obtained from renderer/localStorage are trusted on restore.
	if p := currentMiniPoint(); p != nil {
		m.lastPosition = p
		saveMiniPoint(a.miniPositionPath(), p)
	}
	wailsruntime.WindowSetAlwaysOnTop(a.ctx, false)
	minW, minH := 790, 500
	if a.interfaceDesign.launchedV2 {
		minW, minH = 800, 560
	}
	width, height := max(minW, m.restoreWidth), max(minH, m.restoreHeight)
	if screens, err := wailsruntime.ScreenGetAll(a.ctx); err == nil {
		for _, s := range screens {
			if s.IsCurrent && s.Size.Width > 0 && s.Size.Height > 0 {
				width = min(width, max(1, s.Size.Width-24))
				height = min(height, max(1, s.Size.Height-56))
				break
			}
		}
	}
	wailsruntime.WindowSetMinSize(a.ctx, min(minW, width), min(minH, height))
	wailsruntime.WindowSetSize(a.ctx, width, height)
	if !moveMiniPoint(m.restorePosition) {
		wailsruntime.WindowCenter(a.ctx)
	}
	if m.restoreMaximized {
		wailsruntime.WindowMaximise(a.ctx)
	}
	m.active, m.pinned, m.compact = false, false, false
	return state(), nil
}

// SetMiniModeCompact selects fixed, bounded idle/transfer geometries only.
// It is idempotent and keeps the existing native position. Rendering another
// progress event does not request another resize.
func (a *App) SetMiniModeCompact(compact bool) (MiniModeStatus, error) {
	m := &a.mini
	m.mu.Lock()
	defer m.mu.Unlock()
	state := MiniModeStatus{m.active, m.pinned}
	if !m.active || a.ctx == nil || compact == m.compact {
		return state, nil
	}
	if compact {
		wailsruntime.WindowSetMinSize(a.ctx, 300, 112)
		wailsruntime.WindowSetSize(a.ctx, 344, 112)
	} else {
		wailsruntime.WindowSetSize(a.ctx, 344, 204)
		wailsruntime.WindowSetMinSize(a.ctx, 300, 190)
	}
	// Keep the anchor when it still fits. If an idle window was dragged
	// near the bottom edge before a transfer began, retain the nearest
	// valid position instead of hiding the active controls off-screen.
	if !fitMiniWindow() {
		wailsruntime.WindowCenter(a.ctx)
	}
	m.compact = compact
	return state, nil
}

func (a *App) SetMiniModePin(alwaysOnTop bool) (MiniModeStatus, error) {
	m := &a.mini
	m.mu.Lock()
	defer m.mu.Unlock()
	if !m.active || a.ctx == nil {
		return MiniModeStatus{}, errors.New("Mini Mode is not active")
	}
	wailsruntime.WindowSetAlwaysOnTop(a.ctx, alwaysOnTop)
	m.pinned = alwaysOnTop
	return MiniModeStatus{true, m.pinned}, nil
}

// Use wide intermediate arithmetic for negative monitor origins and malformed
// persisted coordinates. Partial monitor intersection is insufficient.
type miniRect struct{ Left, Top, Right, Bottom int32 }

func miniContained(r, work miniRect) bool {
	return r.Right > r.Left && r.Bottom > r.Top && work.Right > work.Left && work.Bottom > work.Top &&
		r.Left >= work.Left && r.Top >= work.Top && r.Right <= work.Right && r.Bottom <= work.Bottom
}
func miniRectAt(p *miniPoint, width, height int32) (miniRect, bool) {
	if p == nil || width <= 0 || height <= 0 {
		return miniRect{}, false
	}
	right, bottom := int64(p.X)+int64(width), int64(p.Y)+int64(height)
	if right > 1<<31-1 || bottom > 1<<31-1 {
		return miniRect{}, false
	}
	return miniRect{p.X, p.Y, int32(right), int32(bottom)}, true
}

// miniClampPosition preserves the top-left anchor unless the new window
// dimensions would leave the verified monitor work area.
func miniClampPosition(r, work miniRect) (*miniPoint, bool) {
	width, height := int64(r.Right)-int64(r.Left), int64(r.Bottom)-int64(r.Top)
	if width <= 0 || height <= 0 || width > int64(work.Right)-int64(work.Left) || height > int64(work.Bottom)-int64(work.Top) {
		return nil, false
	}
	x := max(int64(work.Left), min(int64(r.Left), int64(work.Right)-width))
	y := max(int64(work.Top), min(int64(r.Top), int64(work.Bottom)-height))
	return &miniPoint{int32(x), int32(y)}, true
}
