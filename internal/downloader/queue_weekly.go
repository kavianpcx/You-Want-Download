package downloader

import (
	"errors"
	"strings"
	"time"
	_ "time/tzdata" // IANA names from the WebView also work on Windows.
)

const weeklyStartGrace = time.Minute

type WeeklyQueueRequest struct {
	LocalTime string `json:"localTime"`
	Weekdays  []int  `json:"weekdays"`
	TimeZone  string `json:"timeZone"`
}

type WeeklyQueueSchedule struct {
	WeeklyQueueRequest
	NextAt string `json:"nextAt"`
}

type weeklyClock struct {
	hour, minute int
	days         [7]bool
	zone         *time.Location
}

func validateWeekly(input WeeklyQueueRequest) (weeklyClock, error) {
	var clock weeklyClock
	parsed, err := time.Parse("15:04", input.LocalTime)
	if err != nil || len(input.LocalTime) != 5 || parsed.Format("15:04") != input.LocalTime {
		return clock, errors.New("choose a valid 24-hour time (HH:MM)")
	}
	clock.hour, clock.minute = parsed.Hour(), parsed.Minute()
	if len(input.Weekdays) == 0 || len(input.Weekdays) > 7 {
		return clock, errors.New("select at least one weekday")
	}
	for _, day := range input.Weekdays {
		if day < 0 || day > 6 || clock.days[day] {
			return clock, errors.New("select valid, unique weekdays")
		}
		clock.days[day] = true
	}
	if input.TimeZone == "" || input.TimeZone == "Local" || len(input.TimeZone) > 128 || strings.TrimSpace(input.TimeZone) != input.TimeZone {
		return clock, errors.New("choose a named time zone")
	}
	clock.zone, err = time.LoadLocation(input.TimeZone)
	if err != nil {
		return clock, errors.New("choose a valid time zone")
	}
	return clock, nil
}

// next returns the first matching local wall-clock occurrence after 'after'.
// A skipped DST time is skipped entirely; a repeated time fires only on the
// first matching offset, never twice on the same calendar date.
func (c weeklyClock) next(after time.Time) time.Time {
	local := after.In(c.zone)
	y, m, d := local.Date()
	base := time.Date(y, m, d, c.hour, c.minute, 0, 0, time.UTC)
	for offset := 0; offset < 21; offset++ {
		wall := base.AddDate(0, 0, offset)
		if !c.days[wall.Weekday()] {
			continue
		}
		var earliest time.Time
		for _, delta := range [...]time.Duration{-24 * time.Hour, 0, 24 * time.Hour} {
			_, zoneOffset := wall.Add(delta).In(c.zone).Zone()
			candidate := wall.Add(-time.Duration(zoneOffset) * time.Second)
			z := candidate.In(c.zone)
			if y1, m1, d1 := z.Date(); y1 != wall.Year() || m1 != wall.Month() || d1 != wall.Day() || z.Hour() != c.hour || z.Minute() != c.minute || z.Second() != 0 {
				continue
			}
			if earliest.IsZero() || candidate.Before(earliest) {
				earliest = candidate
			}
		}
		if earliest.After(after) {
			return earliest
		}
	}
	return time.Time{}
}

func (e *Engine) ScheduleQueueWeekly(id string, input WeeklyQueueRequest) error {
	return e.scheduleQueueWeeklyAt(id, input, time.Now())
}

func (e *Engine) scheduleQueueWeeklyAt(id string, input WeeklyQueueRequest, now time.Time) error {
	clock, err := validateWeekly(input)
	if err != nil {
		return err
	}
	next := clock.next(now)
	if next.IsZero() {
		return errors.New("could not find the next selected weekday")
	}
	input.Weekdays = make([]int, 0, len(input.Weekdays))
	for day, selected := range clock.days {
		if selected {
			input.Weekdays = append(input.Weekdays, day)
		}
	}
	err = e.queueChange(func() error {
		i := e.queueIndexLocked(id)
		if i < 0 {
			return errors.New("queue not found")
		}
		q := e.queues[i]
		q.ScheduledAt = ""
		q.WeeklySchedule = &WeeklyQueueSchedule{WeeklyQueueRequest: input, NextAt: next.UTC().Format(time.RFC3339)}
		_, err := e.commitQueueReleaseLocked(i, q, false, false)
		return err
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return err
}

// advanceWeeklyQueueLocked only catches an occurrence in its current minute.
// If the computer slept or the app was closed past that minute, run the next
// future occurrence instead of silently queuing work out of schedule.
func (e *Engine) advanceWeeklyQueueLocked(i int, queue DownloadQueue, now time.Time) bool {
	policy := queue.WeeklySchedule
	due, dueErr := time.Parse(time.RFC3339, policy.NextAt)
	if dueErr == nil && now.Before(due) {
		return false
	}
	clock, err := validateWeekly(policy.WeeklyQueueRequest)
	if err != nil {
		return false
	}
	next := clock.next(now)
	if next.IsZero() {
		return false
	}
	p := *policy
	p.NextAt = next.UTC().Format(time.RFC3339)
	queue.WeeklySchedule = &p
	release := dueErr == nil && now.Sub(due) < weeklyStartGrace
	_, err = e.commitQueueReleaseLocked(i, queue, release, false)
	return err == nil
}
