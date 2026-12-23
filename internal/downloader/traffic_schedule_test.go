package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestNextTrafficScheduleWallClockBoundaries(t *testing.T) {
	loc, err := time.LoadLocation("America/New_York")
	if err != nil {
		t.Fatal(err)
	}
	s := TrafficSchedule{Enabled: true, StartMinute: 22 * 60, EndMinute: 6 * 60, Weekdays: []int{6}, SpeedLimitKiB: 128}
	l := &transferLimiter{bytesPerSecond: 512 * 1024, schedule: s}
	// Saturday night crossing into Sunday's daylight-saving fall-back.
	tests := []struct {
		stamp string
		want  int
	}{
		{"2026-10-31T21:59:59-04:00", 512},
		{"2026-10-31T22:00:00-04:00", 128},
		{"2026-11-01T01:30:00-04:00", 128},
		{"2026-11-01T01:30:00-05:00", 128},
		{"2026-11-01T05:59:59-05:00", 128},
		{"2026-11-01T06:00:00-05:00", 512},
		{"2026-11-01T22:00:00-05:00", 512},
	}
	for _, v := range tests {
		stamp, err := time.Parse(time.RFC3339, v.stamp)
		if err != nil {
			t.Fatal(err)
		}
		if got := l.rateAt(stamp.In(loc)) / 1024; got != int64(v.want) {
			t.Fatalf("%s: rate %d want %d", v.stamp, got, v.want)
		}
	}
	l.bytesPerSecond = 64 * 1024
	stamp := time.Date(2026, 10, 31, 23, 0, 0, 0, loc)
	if l.rateAt(stamp) != 64*1024 {
		t.Fatal("schedule relaxed tighter manual limit")
	}
	// A daytime schedule must not leak into adjacent days or after end.
	s.StartMinute, s.EndMinute, s.Weekdays = 2*60, 3*60, []int{0}
	l.schedule = s
	l.bytesPerSecond = 0
	before := time.Date(2026, 3, 8, 1, 59, 0, 0, loc)
	after := before.Add(time.Minute)
	if l.rateAt(before) != 0 || l.rateAt(after) != 0 || after.Hour() != 3 {
		t.Fatalf("spring-forward policy wrong: %v %v", before, after)
	}
	if l.rateAt(time.Date(2026, 3, 15, 2, 15, 0, 0, loc)) != 128*1024 {
		t.Fatal("ordinary Sunday daytime interval not enforced")
	}
	if l.rateAt(time.Date(2026, 3, 16, 2, 15, 0, 0, loc)) != 0 {
		t.Fatal("weekday leaked")
	}
}

func TestNextTrafficSchedulePersistenceAndInvalidEdits(t *testing.T) {
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	e := New(state, dir)
	s := TrafficSchedule{Enabled: true, StartMinute: 0, EndMinute: 600, Weekdays: []int{2, 0}, SpeedLimitKiB: 64}
	if err := e.SetTrafficSchedule(s); err != nil {
		t.Fatal(err)
	}
	s.Weekdays[0] = 6
	if got := e.TrafficState().Schedule.Weekdays; len(got) != 2 || got[0] != 0 || got[1] != 2 {
		t.Fatalf("schedule aliases caller: %v", got)
	}
	x := e.TrafficState()
	x.Schedule.Weekdays[0] = 4
	if e.TrafficState().Schedule.Weekdays[0] != 0 {
		t.Fatal("state aliases persisted schedule")
	}
	bad := []TrafficSchedule{
		{Enabled: true, StartMinute: 0, EndMinute: 0, Weekdays: []int{0}, SpeedLimitKiB: 64},
		{Enabled: true, StartMinute: 23, EndMinute: 1440, Weekdays: []int{0}, SpeedLimitKiB: 64},
		{Enabled: true, StartMinute: 23, EndMinute: 45, Weekdays: []int{0, 0}, SpeedLimitKiB: 64},
		{Enabled: true, StartMinute: 23, EndMinute: 45, Weekdays: []int{7}, SpeedLimitKiB: 64},
		{Enabled: true, StartMinute: 23, EndMinute: 45, Weekdays: []int{}, SpeedLimitKiB: 64},
		{Enabled: true, StartMinute: 23, EndMinute: 45, Weekdays: []int{0}, SpeedLimitKiB: 0},
	}
	for _, b := range bad {
		if e.SetTrafficSchedule(b) == nil {
			t.Fatalf("invalid policy accepted: %+v", b)
		}
	}
	if err := os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if e.SetTrafficSchedule(TrafficSchedule{}) == nil || !e.TrafficState().Schedule.Enabled {
		t.Fatal("failed save changed persisted policy")
	}
	if err := os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	next := New(state, dir)
	if err := next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	got := next.TrafficState().Schedule
	if !got.Enabled || got.SpeedLimitKiB != 64 || got.EndMinute != 600 || len(got.Weekdays) != 2 || got.Weekdays[1] != 2 {
		t.Fatalf("restart lost policy: %+v", got)
	}
	if err := next.SetTrafficSchedule(TrafficSchedule{}); err != nil || next.TrafficState().Schedule.Enabled {
		t.Fatal("disable failed", err)
	}
}

func TestNextTrafficScheduleRealPayloadAndAttemptEdit(t *testing.T) {
	payload := bytes.Repeat([]byte{86}, 128*1024)
	digest := sha256.Sum256(payload)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
		_, _ = w.Write(payload)
	}))
	defer srv.Close()
	e := newEngine(t, t.TempDir())
	cfg := e.Snapshot().Settings
	cfg.SpeedLimitKiB = 512
	if err := e.UpdateSettings(cfg); err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	m := now.Hour()*60 + now.Minute()
	// Include at least 30 future wall-clock minutes, including midnight.
	s := TrafficSchedule{Enabled: true, StartMinute: (m + 1440 - 30) % 1440, EndMinute: (m + 30) % 1440, Weekdays: []int{0, 1, 2, 3, 4, 5, 6}, SpeedLimitKiB: 64}
	if err := e.SetTrafficSchedule(s); err != nil {
		t.Fatal(err)
	}
	if got := e.TrafficState(); got.EffectiveSpeedLimitKiB != 64 || got.ScheduledSpeedLimitKiB != 64 || got.ConfiguredSpeedLimitKiB != 512 {
		t.Fatalf("effective cap wrong: %+v", got)
	}
	start := time.Now()
	id, err := e.Add(AddRequest{URL: srv.URL + "/schedule", SHA256: hex.EncodeToString(digest[:])})
	if err != nil {
		t.Fatal(err)
	}
	check := func(expected int) {
		waitAssignment(t, func() bool {
			j, err := e.Get(id)
			if err != nil {
				t.Fatal(err)
			}
			if j.Status != "downloading" || j.TransferDiagnostics == nil {
				return false
			}
			if j.TransferDiagnostics.AppliedSpeedLimitKiB != expected {
				t.Fatalf("cap %+v != %d", j.TransferDiagnostics, expected)
			}
			return true
		}, "active attempt unavailable")
	}
	check(64)
	if err = e.SetTrafficSchedule(TrafficSchedule{}); err != nil {
		t.Fatal(err)
	}
	check(64)
	j := await(t, e, id)
	if time.Since(start) < 1800*time.Millisecond || !j.Verified || j.ActualSHA256 != hex.EncodeToString(digest[:]) {
		t.Fatalf("scheduled cap or integrity failed: %+v %v", j, time.Since(start))
	}
	raw, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(raw, payload) {
		t.Fatal("output corrupted", err)
	}
	if got := e.TrafficState(); got.ScheduledSpeedLimitKiB != 0 || got.EffectiveSpeedLimitKiB != 512 {
		t.Fatalf("edited future cap not reflected: %+v", got)
	}
}

func TestNextTrafficScheduleCreatesLimiterFromUnlimited(t *testing.T) {
	s := TrafficSchedule{Enabled: true, StartMinute: 0, EndMinute: 1439, Weekdays: []int{0, 1, 2, 3, 4, 5, 6}, SpeedLimitKiB: 64}
	ctx := context.WithValue(context.Background(), transferMeterKey{}, &transferMeter{schedule: s})
	l := newTransferLimiter(ctx, 0)
	if l == nil {
		t.Fatal("no limiter for scheduled unlimited transfer")
	}
	if l.rateAt(time.Date(2026, 1, 1, 12, 0, 0, 0, time.Local)) != 64*1024 {
		t.Fatal("unlimited bypass")
	}
	if l.rateAt(time.Date(2026, 1, 1, 23, 59, 0, 0, time.Local)) != 0 {
		t.Fatal("unlimited not resumed")
	}
	if newTransferLimiter(context.Background(), 0) != nil {
		t.Fatal("ordinary unlimited download unexpectedly throttled")
	}
}

func TestNextTrafficScheduleSingleAttemptChangesAtBoundary(t *testing.T) {
	s := TrafficSchedule{Enabled: true, StartMinute: 60, EndMinute: 120, Weekdays: []int{4}, SpeedLimitKiB: 64}
	l := newTransferLimiter(context.WithValue(context.Background(), transferMeterKey{}, &transferMeter{schedule: s}), 0)
	if l == nil {
		t.Fatal("missing active limiter")
	}
	t0 := time.Date(2026, 1, 1, 0, 59, 59, 0, time.UTC)
	if err := l.waitAt(context.Background(), 32*1024, t0); err != nil {
		t.Fatal(err)
	}
	start := time.Now()
	if err := l.waitAt(context.Background(), 32*1024, t0.Add(time.Second)); err != nil {
		t.Fatal(err)
	}
	if elapsed := time.Since(start); elapsed < 450*time.Millisecond {
		t.Fatalf("boundary did not activate real pacing: %v", elapsed)
	}
	end := t0.Add(time.Hour + time.Second)
	if err := l.waitAt(context.Background(), 32*1024, end); err != nil {
		t.Fatal(err)
	}
	if !l.next.Before(end) {
		t.Fatal("old timed cap reserved new bandwidth after window")
	}
}
