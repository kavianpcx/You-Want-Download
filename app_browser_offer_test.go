package main

import (
	"strings"
	"testing"
)

func TestBrowserReviewPinRequiresIndependentExactInput(t *testing.T) {
	hash := strings.Repeat("a", 64)
	if pin, n, err := browserReviewPin(strings.ToUpper(hash), "1024"); err != nil || pin != hash || n != 1024 {
		t.Fatalf("valid pin: %q, %d, %v", pin, n, err)
	}
	for _, args := range [][2]string{{strings.Repeat("0", 64), "1024"}, {hash, " 0 "}, {hash, "-1"}, {hash, "+5"}, {hash, "1 KB"}, {hash, "18446744073709551616"}, {"https://publisher.example/file", "100"}} {
		if _, _, err := browserReviewPin(args[0], args[1]); err == nil {
			t.Fatalf("unsupported hash/size accepted: %v", args)
		}
	}
}
