package downloader

import (
	"context"
	"path/filepath"
	"testing"
	"time"
)

func TestNovaAutoProbeCommitsAndRollsBackOnUsefulRate(t *testing.T) {
	p := newAutomaticPacer(6)
	if p.limit != 2 {
		t.Fatal("Auto did not start conservatively")
	}
	for i := 0; i < 2; i++ {
		if err := p.acquire(context.Background()); err != nil {
			t.Fatal(err)
		}
	}
	now := time.Now().Add(time.Second)
	p.observe(now, 100, 100<<20)
	p.observe(now.Add(time.Second), 100, 100<<20)
	if p.limit != 4 {
		t.Fatalf("expected a bounded probe, got %d", p.limit)
	}
	for i := 0; i < 2; i++ {
		if err := p.acquire(context.Background()); err != nil {
			t.Fatal(err)
		}
	}
	p.observe(now.Add(2*time.Second), 150, 100<<20)
	p.observe(now.Add(3*time.Second), 150, 100<<20)
	if p.limit != 4 || p.probeFrom != 0 {
		t.Fatal("useful improvement did not retain four permits")
	}
	p.observe(now.Add(4*time.Second), 150, 100<<20)
	if p.limit != 6 {
		t.Fatalf("expected one further probe, got %d", p.limit)
	}
	for i := 0; i < 2; i++ {
		if err := p.acquire(context.Background()); err != nil {
			t.Fatal(err)
		}
	}
	p.observe(now.Add(5*time.Second), 120, 100<<20)
	p.observe(now.Add(6*time.Second), 120, 100<<20)
	if p.limit != 4 || p.active != 6 {
		t.Fatal("poor probe should back off without canceling the other two")
	}
}

func TestNovaAutoPreferenceSurvivesRestart(t *testing.T) {
	base := t.TempDir()
	dest := filepath.Join(base, "downloads")
	state := filepath.Join(base, "state.json")
	start := func() *Engine {
		e := New(state, dest)
		if err := e.Init(); err != nil {
			t.Fatal(err)
		}
		return e
	}
	e := start()
	cfg := e.Snapshot().Settings
	if cfg.SegmentsAuto {
		t.Fatal("old/fresh preferences must remain manual")
	}
	cfg.Segments = 32
	cfg.SegmentsAuto = true
	if err := e.UpdateSettings(cfg); err != nil {
		t.Fatal(err)
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	next := start()
	defer next.Close()
	got := next.Snapshot().Settings
	if got.Segments != 32 || !got.SegmentsAuto {
		t.Fatalf("wrong persisted settings: %+v", got)
	}
}

func TestNovaManualKeepsCapUntilRealThrottle(t *testing.T) {
	p := newFixedPacer(16)
	for i := 0; i < 16; i++ {
		if err := p.acquire(context.Background()); err != nil {
			t.Fatal(err)
		}
	}
	p.release(false, true)
	if p.limit != 16 {
		t.Fatal("normal errors must not change the manual effective cap")
	}
	p.holdGrowth(time.Now().Add(time.Second))
	p.release(false, true)
	if p.limit != 8 || p.active != 14 {
		t.Fatalf("throttle should reduce admission, not cancel active work: limit=%d active=%d", p.limit, p.active)
	}
	for i := 0; i < 14; i++ {
		p.release(true, true)
		p.accepted()
	}
	if p.limit != 8 || p.active != 0 {
		t.Fatal("manual mode reopened a throttled burst")
	}
}
