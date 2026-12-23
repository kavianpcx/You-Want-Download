package browserinbox

import (
	"fmt"
	"os"
	"sync"
	"testing"
	"time"
)

func captureFixture(id, path string) CaptureRequest {
	return CaptureRequest{ID: id, Mode: "ask", URL: "https://example.com/" + path + ".zip", Length: 100, ETag: `"fixture"`, MIME: "application/octet-stream"}
}
func TestCaptureDuplicateActiveAcrossConcurrentOffersAndSingleClaim(t *testing.T) {
	isolatedConfig(t)
	var wg sync.WaitGroup
	ids := make(chan string, 20)
	for i := range 20 {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			id := fmt.Sprintf("10000000-0000-4000-8000-%012x", i)
			got, err := HandleCaptureRequest(captureFixture(id, "one"))
			if err != nil || got.State != "pending" {
				t.Errorf("offer %v %v", got, err)
				return
			}
			if got.ID != "" {
				id = got.ID
			}
			ids <- id
		}(i)
	}
	wg.Wait()
	close(ids)
	canonical := ""
	for id := range ids {
		if canonical == "" {
			canonical = id
		}
		if id != canonical {
			t.Fatalf("concurrent duplicate created %s, expected %s", id, canonical)
		}
	}
	if canonical == "" {
		t.Fatal("no canonical capture")
	}
	claims := make(chan string, 20)
	for range 20 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			c, err := TakeCaptureReview()
			if err != nil {
				t.Error(err)
			}
			claims <- c.ID
		}()
	}
	wg.Wait()
	close(claims)
	n := 0
	for id := range claims {
		if id != "" {
			n++
			if id != canonical {
				t.Fatal("wrong capture")
			}
		}
	}
	if n != 1 {
		t.Fatalf("claimed %d times", n)
	}
	if got, err := Take(); err != nil || len(got) != 0 {
		t.Fatal("capture leaked into unscoped legacy URL review")
	}
	if got, err := CancelCaptureReview(canonical); err != nil || got.State != "cancelled" {
		t.Fatalf("cancel: %v %v", got, err)
	}
	if got, err := ReleaseCaptureToBrowser(canonical); err != nil || got.State != "cancelled" {
		t.Fatalf("cancel incorrectly authorized browser fallback: %v %v", got, err)
	}
	later := captureFixture("20000000-0000-4000-8000-000000000001", "one")
	got, err := HandleCaptureRequest(later)
	if err != nil || got.State != "pending" || got.ID != "" {
		t.Fatalf("intentional later click incorrectly deduplicated: %v %v", got, err)
	}
}
func TestCaptureDecisionMutualExclusionAndRecovery(t *testing.T) {
	isolatedConfig(t)
	for i := range 24 {
		c := captureFixture(fmt.Sprintf("30000000-0000-4000-8000-%012x", i), fmt.Sprintf("file%d", i))
		if _, err := HandleCaptureRequest(c); err != nil {
			t.Fatal(err)
		}
		var a, b CaptureResult
		var ae, be error
		var wg sync.WaitGroup
		wg.Add(2)
		go func() { defer wg.Done(); a, ae = ReserveCaptureReview(c.ID) }()
		go func() { defer wg.Done(); b, be = ReleaseCaptureToBrowser(c.ID) }()
		wg.Wait()
		if ae != nil || be != nil {
			t.Fatal(ae, be)
		}
		got, err := CaptureStatus(c.ID)
		if err != nil {
			t.Fatal(err)
		}
		if got.State == "accepting" {
			if a.State != "accepting" || b.State != "accepting" {
				t.Fatalf("inconsistent decision %v %v", a, b)
			}
			if _, err = FinishCaptureReview(c.ID, CaptureResult{State: "desktop", JobID: "123456789012345678901234567890ab"}); err != nil {
				t.Fatal(err)
			}
			result, err := CancelCaptureReview(c.ID)
			if err != nil || result.State != "desktop" {
				t.Fatal("accepted ownership overridden")
			}
		} else if got.State == "browser" {
			if a.State != "browser" || b.State != "browser" {
				t.Fatalf("browser release and desktop reserve both won: %v %v", a, b)
			}
			result, err := FinishCaptureReview(c.ID, CaptureResult{State: "desktop", JobID: "123456789012345678901234567890ab"})
			if err != nil || result.State != "browser" {
				t.Fatal("released transaction committed")
			}
		} else {
			t.Fatalf("unexpected %v", got)
		}
	}
	accepted := captureFixture("40000000-0000-4000-8000-000000000001", "accepted")
	aborted := captureFixture("40000000-0000-4000-8000-000000000002", "aborted")
	pending := captureFixture("40000000-0000-4000-8000-000000000003", "pending")
	for _, r := range []CaptureRequest{accepted, aborted, pending} {
		if _, err := HandleCaptureRequest(r); err != nil {
			t.Fatal(err)
		}
	}
	_, _ = ReserveCaptureReview(accepted.ID)
	_, _ = ReserveCaptureReview(aborted.ID)
	if c, err := TakeCaptureReview(); err != nil || c.ID != pending.ID {
		t.Fatalf("pending claim: %v %v", c, err)
	}
	if err := RecoverCaptureReviews(func(c CaptureReview) (string, bool) { return "123456789012345678901234567890ab", c.ID == accepted.ID }); err != nil {
		t.Fatal(err)
	}
	for _, v := range []struct{ id, state string }{{accepted.ID, "desktop"}, {aborted.ID, "browser"}, {pending.ID, "cancelled"}} {
		got, err := CaptureStatus(v.id)
		if err != nil || got.State != v.state {
			t.Fatalf("recovery %s: %v %v", v.state, got, err)
		}
	}
}
func TestCaptureRejectsUnsafeMixedEvidenceAndConflicts(t *testing.T) {
	isolatedConfig(t)
	c := captureFixture("50000000-0000-4000-8000-000000000001", "valid")
	if _, err := HandleCaptureRequest(c); err != nil {
		t.Fatal(err)
	}
	conflict := c
	conflict.Length++
	if _, err := HandleCaptureRequest(conflict); err == nil {
		t.Fatal("conflicting payload accepted")
	}
	for _, url := range []string{"https://127.0.0.1/x.zip", "https://host.local/x.zip", "https://example.com:444/x.zip", "https://example.com/x.zip?sig=a", "https://example.com/x.zip#frag", "https://u:p@example.com/x.zip", "https://example.com/opaque"} {
		invalid := c
		invalid.URL = url
		if _, err := HandleCaptureRequest(invalid); err == nil {
			t.Fatalf("unsafe %s accepted", url)
		}
	}
	c.Action = "status"
	if _, err := HandleCaptureRequest(c); err == nil {
		t.Fatal("mixed status/create accepted")
	}
}

func TestCaptureWakeEligibilityOnlyNewPendingRecord(t *testing.T) {
	isolatedConfig(t)
	c := captureFixture("90000000-0000-4000-8000-000000000001", "wake")
	first, err := HandleCaptureRequest(c)
	if err != nil || !first.Created || first.State != "pending" {
		t.Fatal("new durable offer not identified", first, err)
	}
	second, err := HandleCaptureRequest(c)
	if err != nil || second.Created {
		t.Fatal("retry eligible to start app twice", second, err)
	}
	alias := c
	alias.ID = "90000000-0000-4000-8000-000000000002"
	got, err := HandleCaptureRequest(alias)
	if err != nil || got.Created || got.ID != c.ID {
		t.Fatal("alias eligible to launch", got, err)
	}
	for _, action := range []string{"status", "cancel", "release"} {
		got, err := HandleCaptureRequest(CaptureRequest{ID: c.ID, Action: action})
		if err != nil || got.Created {
			t.Fatalf("%s eligible to launch: %v %v", action, got, err)
		}
	}
}

func TestCaptureAbandonedExpiredRecordsDoNotExhaustInbox(t *testing.T) {
	isolatedConfig(t)
	old := captureFixture("91000000-0000-4000-8000-000000000001", "expired")
	path, err := capturePath(old.ID, true)
	if err != nil {
		t.Fatal(err)
	}
	record := CaptureReview{ID: old.ID, Mode: old.Mode, URL: old.URL, Length: old.Length, ETag: old.ETag, MIME: old.MIME, Created: time.Now().Add(-captureRetention - time.Minute)}
	if err = publishCaptureJSON(path, record); err != nil {
		t.Fatal(err)
	}
	next := captureFixture("91000000-0000-4000-8000-000000000002", "fresh")
	result, err := HandleCaptureRequest(next)
	if err != nil || result.State != "pending" || !result.Created {
		t.Fatal("new capture blocked by abandoned expired record", result, err)
	}
	if _, err = os.Stat(path); !os.IsNotExist(err) {
		t.Fatal("expired abandoned record retained forever", err)
	}
}
