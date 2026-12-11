package main

import (
	"bytes"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestNativeReviewValidation(t *testing.T) {
	input, err := prepareNativeReview([]string{"https://example.test/first.zip?opaque=%26", "http://example.test/fetch"}, downloader.Snapshot{Queues: []downloader.DownloadQueue{{ID: "safe", Name: "Work"}, {ID: "timed", ScheduledAt: "tomorrow"}}})
	if err != nil || len(input.Queues) != 1 || input.PreviewNames[0] != "first.zip" {
		t.Fatalf("invalid review model: %+v %v", input, err)
	}
	for _, c := range []reviewChoice{
		{Action: "ready", Picked: []int{0}},
		{Action: "start", Picked: []int{0, 0}},
		{Action: "start", Picked: []int{2}},
		{Action: "start", Picked: []int{-1}},
		{Action: "start", Picked: []int{0}, QueueID: "safe"},
		{Action: "queue", Picked: []int{0}, QueueID: "timed"},
		{Action: "queue", Picked: []int{0}, QueueID: "safe", QueueName: "Wrong"},
		{Action: "queue", Picked: []int{0}, QueueName: " "},
		{Action: "queue", Picked: []int{0}, QueueName: "New from review"},
		{Action: "start", Picked: []int{0}, Directory: "C:\\bad\npath"},
	} {
		if _, err := reviewSelected(input, c); err == nil {
			t.Errorf("accepted invalid decision: %+v", c)
		}
	}
	got, err := reviewSelected(input, reviewChoice{Action: "queue", Picked: []int{1}, QueueID: "safe"})
	if err != nil || len(got) != 1 || got[0] != input.Links[1] {
		t.Fatalf("queue changed selected URL: %v %v", got, err)
	}
}
func TestNativeReviewPipeFrames(t *testing.T) {
	var p bytes.Buffer
	choice := reviewChoice{Action: "start", Picked: []int{0}}
	if err := writeReview(&p, choice); err != nil {
		t.Fatal(err)
	}
	var got reviewChoice
	if err := readReview(reviewScanner(&p), &got); err != nil || got.Action != choice.Action {
		t.Fatalf("pipe roundtrip: %v %v", got, err)
	}
	for _, in := range []string{"{\"action\":\"start\",\"url\":\"http://wrong.test\"}\n", "{} {}\n", strings.Repeat("x", reviewFrameMax) + "\n", ""} {
		if err := readReview(reviewScanner(strings.NewReader(in)), &got); err == nil {
			t.Errorf("invalid frame accepted (len %d)", len(in))
		}
	}
}
