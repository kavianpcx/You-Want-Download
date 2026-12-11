package updater

import (
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestCheckGateCoalescesBurstAndRefreshesAfterInterval(t *testing.T) {
	now := time.Date(2026, 12, 11, 0, 0, 0, 0, time.UTC)
	clock := func() time.Time { return now }
	var gate CheckGate
	var calls atomic.Int32
	start, finish := make(chan struct{}), make(chan struct{})
	var group sync.WaitGroup
	for i := 0; i < 50; i++ {
		group.Add(1)
		go func() {
			defer group.Done()
			got := gate.do(clock, func() Info {
				if calls.Add(1) == 1 {
					close(start)
					<-finish
				}
				return Info{Status: "offline"}
			})
			if got.Status != "offline" {
				t.Errorf("unexpected result: %+v", got)
			}
		}()
	}
	<-start
	close(finish)
	group.Wait()
	if got := calls.Load(); got != 1 {
		t.Fatalf("burst made %d network checks, expected one", got)
	}
	now = now.Add(minimumCheckInterval - time.Second)
	got := gate.do(clock, func() Info { t.Fatal("retried too soon"); return Info{} })
	if got.Status != "offline" {
		t.Fatalf("failed checks must also cool down, got %+v", got)
	}
	now = now.Add(time.Second)
	got = gate.do(clock, func() Info { return Info{Status: "available", Version: "v0.5.14"} })
	if got.Status != "available" {
		t.Fatalf("new check after cooldown failed: %+v", got)
	}
}
