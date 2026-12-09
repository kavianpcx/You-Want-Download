package downloader

import (
	"errors"
	"strings"
	"time"
	_ "time/tzdata" // IANA names from the WebView also work on Windows.
)

const weeklyStartGrace = time.Minute

type WeeklyQueueRequest struct {
	LocalTime    string `json:"localTime"`
	EndLocalTime string `json:"endLocalTime,omitempty"`
	Weekdays     []int  `json:"weekdays"`
	TimeZone     string `json:"timeZone"`
}

type WeeklyQueueSchedule struct {
	WeeklyQueueRequest
	NextAt string `json:"nextAt"`
}

type weeklyClock struct {
	hour, minute int
	days         [7]bool
	zone         *time.Location
	endOnly      bool
}

func validateWeekly(input WeeklyQueueRequest) (weeklyClock, error) {
	var clock weeklyClock
	clockValue := input.LocalTime
	if clockValue == "" {
		clockValue = input.EndLocalTime
		clock.endOnly = true
	}
	hour, minute, err := queueClockTime(clockValue)
	if err != nil {
		return clock, err
	}
	clock.hour, clock.minute = hour, minute
	if input.EndLocalTime != "" {
		if _, _, err := queueClockTime(input.EndLocalTime); err != nil {
			return clock, err
		}
		if input.LocalTime == input.EndLocalTime {
			return clock, errors.New("choose different start and end times")
		}
	}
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

func queueClockTime(value string) (int, int, error) {
	parsed, err := time.Parse("15:04", value)
	if err != nil || len(value) != 5 || parsed.Format("15:04") != value {
		return 0, 0, errors.New("choose a valid 24-hour time (HH:MM)")
	}
	return parsed.Hour(), parsed.Minute(), nil
}

// earliestWall interprets the UTC components as local wall-clock fields.
func earliestWall(wall time.Time, zone *time.Location) time.Time {
	var earliest time.Time
	for _, delta := range [...]time.Duration{-24 * time.Hour, 0, 24 * time.Hour} {
		_, offset := wall.Add(delta).In(zone).Zone()
		candidate := wall.Add(-time.Duration(offset) * time.Second)
		z := candidate.In(zone)
		if y, m, d := z.Date(); y != wall.Year() || m != wall.Month() || d != wall.Day() || z.Hour() != wall.Hour() || z.Minute() != wall.Minute() || z.Second() != 0 {
			continue
		}
		if earliest.IsZero() || candidate.Before(earliest) {
			earliest = candidate
		}
	}
	return earliest
}

// weeklyEnd resolves the cutoff on the start date, or the next local date
// for overnight windows. A missing spring-forward end moves to the first
// real local minute, rather than letting an already-running queue run forever.
func (c weeklyClock) weeklyEnd(start time.Time, endValue string) time.Time {
	hour, minute, err := queueClockTime(endValue)
	if err != nil {
		return time.Time{}
	}
	y, m, d := start.In(c.zone).Date()
	wall := time.Date(y, m, d, hour, minute, 0, 0, time.UTC)
	if hour*60+minute < c.hour*60+c.minute {
		wall = wall.AddDate(0, 0, 1)
	}
	return cutoffWall(wall, c.zone, start)
}

func cutoffWall(wall time.Time, zone *time.Location, minimum time.Time) time.Time {
	for i := 0; i <= 48*60; i++ {
		stop := earliestWall(wall, zone)
		if stop.After(minimum) {
			return stop
		}
		wall = wall.Add(time.Minute)
	}
	return time.Time{}
}

// next returns the first matching local wall-clock occurrence after 'after'.
// A start in a skipped DST time is skipped; a stop advances to the first real
// minute. A repeated time fires only on the first offset on that date.
func (c weeklyClock) next(after time.Time) time.Time {
	local := after.In(c.zone)
	y, m, d := local.Date()
	base := time.Date(y, m, d, c.hour, c.minute, 0, 0, time.UTC)
	for offset := 0; offset < 21; offset++ {
		wall := base.AddDate(0, 0, offset)
		if !c.days[wall.Weekday()] {
			continue
		}
		earliest := earliestWall(wall, c.zone)
		if earliest.IsZero() && c.endOnly {
			earliest = cutoffWall(wall, c.zone, time.Time{})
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
		q.ScheduledAt, q.StopAt = "", ""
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

// advanceWeeklyQueueLocked only catches a start in its current minute.
// A missed start is skipped; a missed stop is applied before the queue
// can resume, then the weekly schedule advances to the next occurrence.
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
	if policy.LocalTime == "" {
		// A missed stop is safe to apply on restart: it cannot start or
		// discard transfers. Always advance to the next future occurrence.
		if dueErr == nil {
			_, err = e.commitQueueStopLocked(i, queue)
		} else {
			_, err = e.commitQueueReleaseLocked(i, queue, false, false)
		}
		return err == nil
	}
	release := dueErr == nil && now.Sub(due) < weeklyStartGrace
	if release && policy.EndLocalTime != "" {
		stop := clock.weeklyEnd(due, policy.EndLocalTime)
		release = stop.After(now)
		if release {
			queue.StopAt = stop.UTC().Format(time.RFC3339)
		}
	}
	_, err = e.commitQueueReleaseLocked(i, queue, release, false)
	return err == nil
}
