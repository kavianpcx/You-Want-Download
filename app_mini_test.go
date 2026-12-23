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

func TestMiniResizeKeepsOrClampsAnchor(t *testing.T) {
	work := miniRect{-1920, -40, 0, 1040}
	for _, tc := range []struct {
		rect     miniRect
		expected miniPoint
		ok       bool
	}{
		{miniRect{-400, 500, -56, 704}, miniPoint{-400, 500}, true},
		{miniRect{-400, 960, -56, 1164}, miniPoint{-400, 836}, true},
		{miniRect{-200, 70, 144, 274}, miniPoint{-344, 70}, true},
		{miniRect{-1950, -80, -1606, 124}, miniPoint{-1920, -40}, true},
		{miniRect{-3000, -3000, 0, 0}, miniPoint{}, false},
	} {
		point, ok := miniClampPosition(tc.rect, work)
		if ok != tc.ok || ok && *point != tc.expected {
			t.Fatalf("invalid mini clamp: %+v %v", tc, point)
		}
	}
}
