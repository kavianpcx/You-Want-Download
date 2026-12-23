package main

import (
	"bytes"
	"fmt"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestNativeReviewValidation(t *testing.T) {
	input, err := prepareNativeReview([]string{"https://example.test/first.zip?opaque=%26", "http://example.test/fetch"}, downloader.Snapshot{Queues: []downloader.DownloadQueue{{ID: "safe", Name: "Work"}, {ID: "timed", Name: "Tomorrow", ScheduledAt: time.Now().Add(time.Hour).UTC().Format(time.RFC3339)}}})
	if err != nil || len(input.Queues) != 2 || input.Queues[1].NextStart == "" || input.Queues[1].MayStart || input.PreviewNames[0] != "first.zip" {
		t.Fatalf("invalid review model: %+v %v", input, err)
	}
	for _, c := range []reviewChoice{
		{Action: "ready", Picked: []int{0}},
		{Action: "start", Picked: []int{0, 0}},
		{Action: "start", Picked: []int{2}},
		{Action: "start", Picked: []int{-1}},
		{Action: "start", Picked: []int{0}, QueueID: "safe"},
		{Action: "queue", Picked: []int{0}, QueueID: "missing"},
		{Action: "queue", Picked: []int{0}, QueueID: "safe", QueueName: "Wrong"},
		{Action: "queue", Picked: []int{0}, QueueName: " "},
		{Action: "queue", Picked: []int{0}, QueueName: "New from review"},
		{Action: "start", Picked: []int{0}, Directory: "C:\\bad\npath"},
	} {
		if _, err := reviewSelected(input, c); err == nil {
			t.Errorf("accepted invalid decision: %+v", c)
		}
	}
	if _, err := reviewSelected(input, reviewChoice{Action: "queue", Picked: []int{0}, QueueID: "timed"}); err != nil {
		t.Fatal("displayed scheduled queue rejected", err)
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

func TestNativeReviewFullBatchPreservesLongSignedURLs(t *testing.T) {
	links := make([]string, browserinbox.MaxLinks)
	for i := range links {
		base := fmt.Sprintf("https://example.test/part-%03d.rar?token=abc", i)
		tail := strings.Repeat("&x=ab", (2048-len(base))/5)
		links[i] = base + tail
	}
	input, err := prepareNativeReview(links, downloader.Snapshot{})
	if err != nil {
		t.Fatal(err)
	}
	var packet bytes.Buffer
	if err := writeReview(&packet, input); err != nil {
		t.Fatal(err)
	}
	var received reviewInput
	if err := readReview(reviewScanner(&packet), &received); err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(received.Links, links) || len(received.PreviewNames) != len(links) {
		t.Fatal("native review did not receive the full selection unchanged")
	}
}

func TestBrowserManualMediaReviewRouting(t *testing.T) {
	if browserLinksNeedMediaReview([]string{"https://example.test/a.zip", "https://example.test/b.mp3"}) {
		t.Fatal("ordinary files incorrectly moved to media review")
	}
	if !browserLinksNeedMediaReview([]string{"https://example.test/a.zip", "https://commons.wikimedia.org/wiki/File:Example.ogv"}) {
		t.Fatal("mixed browser discovery would bypass media review")
	}
}
