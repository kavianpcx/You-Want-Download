package browserinbox

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestRequestIDsAreDurableWithoutDeduplicatingDifferentClicks(t *testing.T) {
	isolatedConfig(t)
	first := "10000000-0000-4000-8000-000000000001"
	second := "20000000-0000-4000-8000-000000000002"
	links := []string{"https://example.test/one?token=redacted"}
	for _, id := range []string{first, first, second} {
		if err := PutRequest(id, links); err != nil {
			t.Fatal(err)
		}
	}
	if err := PutRequest(first, []string{"https://example.test/different"}); err == nil {
		t.Fatal("conflicting payload accepted")
	}
	if err := PutRequest("../invalid", links); err == nil {
		t.Fatal("invalid id reached filesystem")
	}
	for range 2 {
		if got, err := Take(); err != nil || len(got) != 1 || got[0] != links[0] {
			t.Fatalf("take: %v %v", got, err)
		}
	}
	if err := PutRequest(first, links); err != nil {
		t.Fatal(err)
	}
	if got, err := Take(); err != nil || len(got) != 0 {
		t.Fatalf("duplicate queue: %v %v", got, err)
	}
	dir, _ := transactionFolder(false)
	if raw, err := os.ReadFile(filepath.Join(dir, first+".json")); err != nil || strings.Contains(string(raw), "token") {
		t.Fatalf("consumed request retained raw URL; read error: %v", err)
	}
}

func TestBrowserRequestConcurrentDeliveryAndClaim(t *testing.T) {
	isolatedConfig(t)
	id := "10000000-0000-4000-8000-000000000001"
	var wg sync.WaitGroup
	for range 20 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if err := PutRequest(id, []string{"https://example.test/one"}); err != nil {
				t.Error(err)
			}
		}()
	}
	wg.Wait()
	results := make(chan int, 20)
	for range 20 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			links, err := Take()
			if err != nil {
				t.Error(err)
			}
			results <- len(links)
		}()
	}
	wg.Wait()
	close(results)
	n := 0
	for count := range results {
		n += count
	}
	if n != 1 {
		t.Fatalf("the same transaction was claimed %d times", n)
	}
}

func TestBrowserRequestQueueCapacityAndAge(t *testing.T) {
	isolatedConfig(t)
	for i := range transactionLimit {
		id := fmt.Sprintf("10000000-0000-4000-8000-%012x", i)
		if err := PutRequest(id, []string{"https://example.test/one"}); err != nil {
			t.Fatal(err)
		}
	}
	if err := PutRequest("20000000-0000-4000-8000-000000000000", []string{"https://example.test/one"}); err == nil {
		t.Fatal("over capacity accepted")
	}
	dir, _ := transactionFolder(false)
	old := filepath.Join(dir, "10000000-0000-4000-8000-000000000000.json")
	expired := time.Now().Add(-transactionTTL - 2*time.Minute)
	packet, err := readTransaction(old)
	if err != nil {
		t.Fatal(err)
	}
	packet.Created = expired
	tmp, err := requestTemp(dir, packet)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.Rename(tmp, old); err != nil {
		t.Fatal(err)
	}
	if err = os.Chtimes(old, expired, expired); err != nil {
		t.Fatal(err)
	}
	if err = PutRequest("20000000-0000-4000-8000-000000000000", []string{"https://example.test/new"}); err != nil {
		t.Fatal(err)
	}
	if _, err = os.Stat(old); !os.IsNotExist(err) {
		t.Fatalf("expired request was not cleaned: %v", err)
	}
}
