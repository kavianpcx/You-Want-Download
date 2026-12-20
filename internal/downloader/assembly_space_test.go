package downloader

import (
	"errors"
	"strings"
	"testing"
)

func TestAssemblyChecksAdditionalDestinationSpace(t *testing.T) {
	for _, tt := range []struct {
		name      string
		available uint64
		queryErr  error
		wantError bool
	}{
		{"one-byte-short", 99, nil, true},
		{"exact", 100, nil, false},
		{"enough", 101, nil, false},
		{"unknown-is-not-zero", 0, errors.New("volume query unavailable"), false},
	} {
		t.Run(tt.name, func(t *testing.T) {
			err := checkAssemblySpace("destination", 100, func(dir string) (uint64, error) {
				if dir != "destination" {
					t.Fatalf("checked %q instead of destination", dir)
				}
				return tt.available, tt.queryErr
			})
			if (err != nil) != tt.wantError {
				t.Fatalf("checkAssemblySpace returned %v", err)
			}
			if err != nil && !strings.Contains(err.Error(), "need 100 additional bytes, 99 bytes available; partial data was kept") {
				t.Fatalf("unexpected error: %v", err)
			}
		})
	}
}
