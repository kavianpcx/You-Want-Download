package downloader

import (
	"errors"
	"sort"
	"time"
)

// TrafficSchedule is a weekly additional per-file bandwidth ceiling, based on
// local wall-clock time. An overnight interval belongs to its starting weekday.
// It does not stop or start a queue, override manual caps, count ISP traffic,
// detect metered networks, or promise an aggregate network throughput ceiling.
type TrafficSchedule struct {
	Enabled       bool  `json:"enabled"`
	StartMinute   int   `json:"startMinute"`
	EndMinute     int   `json:"endMinute"`
	Weekdays      []int `json:"weekdays"` // 0=Sunday, 6=Saturday.
	SpeedLimitKiB int   `json:"speedLimitKiB"`
}

func normalizeTrafficSchedule(s TrafficSchedule) (TrafficSchedule, error) {
	if !s.Enabled {
		return TrafficSchedule{}, nil
	}
	if s.StartMinute < 0 || s.StartMinute >= 1440 || s.EndMinute < 0 || s.EndMinute >= 1440 || s.StartMinute == s.EndMinute ||
		s.SpeedLimitKiB < 64 || s.SpeedLimitKiB > 1048576 || len(s.Weekdays) == 0 || len(s.Weekdays) > 7 {
		return TrafficSchedule{}, errors.New("choose distinct start and end times, weekdays, and 64–1048576 KiB/s")
	}
	s.Weekdays = append([]int(nil), s.Weekdays...)
	sort.Ints(s.Weekdays)
	for i, d := range s.Weekdays {
		if d < 0 || d > 6 || (i > 0 && s.Weekdays[i-1] == d) {
			return TrafficSchedule{}, errors.New("choose distinct weekdays from Sunday to Saturday")
		}
	}
	return s, nil
}

func (s TrafficSchedule) clone() TrafficSchedule {
	s.Weekdays = append([]int(nil), s.Weekdays...)
	return s
}

// Use wall-clock minutes, not elapsed UTC duration, so overnight and
// daylight-saving repeated/missing clock times retain their stated meaning.
func (s TrafficSchedule) speedAt(now time.Time) int {
	if !s.Enabled {
		return 0
	}
	m := now.Hour()*60 + now.Minute()
	d := int(now.Weekday())
	if s.StartMinute < s.EndMinute {
		if m < s.StartMinute || m >= s.EndMinute {
			return 0
		}
	} else if m < s.EndMinute {
		d = (d + 6) % 7
	} else if m < s.StartMinute {
		return 0
	}
	for _, day := range s.Weekdays {
		if d == day {
			return s.SpeedLimitKiB
		}
	}
	return 0
}

// Edits are durable and do not interrupt active attempts. An admitted
// attempt holds its schedule configuration but evaluates clock boundaries
// as it transfers; a newly edited schedule takes effect on the next attempt.
func (e *Engine) SetTrafficSchedule(s TrafficSchedule) error {
	s, err := normalizeTrafficSchedule(s)
	if err != nil {
		return err
	}
	err = e.queueChange(func() error {
		old := e.trafficSchedule
		e.trafficSchedule = s
		if err := e.saveLocked(); err != nil {
			e.trafficSchedule = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return err
}
