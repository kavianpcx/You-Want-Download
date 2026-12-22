package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestMiniPositionBounds(t *testing.T) {
	work := miniRect{-1920, -40, 0, 1040}
	for _, tc := range []struct {
		p    *miniPoint
		w, h int32
		ok   bool
	}{
		{&miniPoint{-400, 0}, 344, 226, true},
		{&miniPoint{-200, 0}, 344, 226, false},
		{&miniPoint{-1921, 0}, 344, 226, false},
		{&miniPoint{-400, 900}, 344, 226, false},
		{&miniPoint{2147483640, 0}, 344, 226, false},
		{nil, 344, 226, false},
	} {
		r, ok := miniRectAt(tc.p, tc.w, tc.h)
		if (ok && miniContained(r, work)) != tc.ok {
			t.Fatalf("invalid point policy: %+v", tc)
		}
	}
	path := filepath.Join(t.TempDir(), "mini-position.json")
	if p := loadMiniPoint(path); p != nil {
		t.Fatal("unexpected position")
	}
	saveMiniPoint(path, &miniPoint{-400, 0})
	if p := loadMiniPoint(path); p == nil || p.X != -400 || p.Y != 0 {
		t.Fatal("position failed to round trip")
	}
	if err := os.WriteFile(path, []byte("xxx"), 0600); err != nil {
		t.Fatal(err)
	}
	if p := loadMiniPoint(path); p != nil {
		t.Fatal("invalid position accepted")
	}
}
