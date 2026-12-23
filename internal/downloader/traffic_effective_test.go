package downloader

import (
	"reflect"
	"testing"
	"time"
)

// The reported sources are explanations of the existing engine cap, not
// a second transfer policy. Inactive profile edits do not change the mode.
func TestEffectiveTrafficCeilingReason(t *testing.T) {
	e := newEngine(t, t.TempDir())
	cfg := e.Snapshot().Settings
	cfg.SpeedLimitKiB = 512
	if err := e.UpdateSettings(cfg); err != nil {
		t.Fatal(err)
	}
	p := TrafficProfiles{
		Background: TrafficProfile{Concurrency: 1, Connections: 2, SpeedLimitKiB: 128},
		Custom:     TrafficProfile{Concurrency: 2, Connections: 4, SpeedLimitKiB: 256},
	}
	if err := e.SetTrafficMode(TrafficBalanced); err != nil {
		t.Fatal(err)
	}
	if err := e.SetTrafficProfiles(p); err != nil {
		t.Fatal(err)
	}
	check := func(mode string, speed int, sources []string) {
		t.Helper()
		s := e.TrafficState()
		if s.Mode != mode || s.EffectiveSpeedLimitKiB != speed || !reflect.DeepEqual(s.EffectiveSpeedLimitSources, sources) {
			t.Fatalf("state=%+v expected %s %d %v", s, mode, speed, sources)
		}
	}
	check(TrafficBalanced, 512, []string{"manual"})
	if err := e.SetTrafficMode(TrafficCustom); err != nil {
		t.Fatal(err)
	}
	check(TrafficCustom, 256, []string{"custom"})
	now := time.Now()
	m := now.Hour()*60 + now.Minute()
	schedule := TrafficSchedule{Enabled: true, StartMinute: (m + 1440 - 30) % 1440, EndMinute: (m + 30) % 1440, Weekdays: []int{0, 1, 2, 3, 4, 5, 6}, SpeedLimitKiB: 64}
	if err := e.SetTrafficSchedule(schedule); err != nil {
		t.Fatal(err)
	}
	check(TrafficCustom, 64, []string{"timed"})
	schedule.SpeedLimitKiB = 256
	if err := e.SetTrafficSchedule(schedule); err != nil {
		t.Fatal(err)
	}
	check(TrafficCustom, 256, []string{"custom", "timed"})
	schedule.SpeedLimitKiB = 1024
	if err := e.SetTrafficSchedule(schedule); err != nil {
		t.Fatal(err)
	}
	check(TrafficCustom, 256, []string{"custom"})
	if err := e.SetTrafficMode(TrafficBackground); err != nil {
		t.Fatal(err)
	}
	check(TrafficBackground, 128, []string{"background"})
	if err := e.SetTrafficMode(TrafficBalanced); err != nil {
		t.Fatal(err)
	}
	check(TrafficBalanced, 512, []string{"manual"})
	p.Custom.SpeedLimitKiB = 64
	if err := e.SetTrafficProfiles(p); err != nil {
		t.Fatal(err)
	}
	check(TrafficBalanced, 512, []string{"manual"})
	if err := e.SetTrafficSchedule(TrafficSchedule{}); err != nil {
		t.Fatal(err)
	}
	cfg.SpeedLimitKiB = 0
	if err := e.UpdateSettings(cfg); err != nil {
		t.Fatal(err)
	}
	check(TrafficBalanced, 0, []string{})
}
