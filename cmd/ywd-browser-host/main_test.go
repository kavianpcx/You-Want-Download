package main

import (
	"bytes"
	"encoding/binary"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

func TestNativeMessageFraming(t *testing.T) {
	var framed bytes.Buffer
	msg := []byte(`{"links":["https://example.test/a"]}`)
	if err := binary.Write(&framed, binary.LittleEndian, uint32(len(msg))); err != nil {
		t.Fatal(err)
	}
	framed.Write(msg)
	called := false
	if _, err := receive(&framed, func(_ string, links []string) error {
		called = true
		if len(links) != 1 || links[0] != "https://example.test/a" {
			t.Fatalf("unexpected request %v", links)
		}
		return nil
	}); err != nil || !called {
		t.Fatalf("receive: %v, called=%v", err, called)
	}
	for _, bad := range []string{"\xff\xff\xff\xff", "\x0f\x00\x00\x00{}", "\x03\x00\x00\x00[+]"} {
		if _, err := receive(strings.NewReader(bad), func(string, []string) error { t.Fatal("invalid packet forwarded"); return nil }); err == nil {
			t.Fatal("invalid frame accepted")
		}
	}
}

func TestNativeConnectionCheckDoesNotQueueDownloads(t *testing.T) {
	for _, tc := range []struct {
		message string
		wantOK  bool
	}{
		{`{"check":"native-host-v1"}`, true},
		{`{"check":"unsupported"}`, false},
		{`{"check":"native-host-v1","links":["https://example.test/never"]}`, false},
		{`{"check":"native-host-v1","links":[]}`, false},
	} {
		var frame bytes.Buffer
		if err := binary.Write(&frame, binary.LittleEndian, uint32(len(tc.message))); err != nil {
			t.Fatal(err)
		}
		frame.WriteString(tc.message)
		got, err := receive(&frame, func(string, []string) error {
			t.Fatal("connection check must not queue a download")
			return nil
		})
		if (err == nil) != tc.wantOK || got.OK != tc.wantOK || (got.Check == "native-host-v1") != tc.wantOK {
			t.Fatalf("check %s: %#v %v", tc.message, got, err)
		}
	}
}

func TestNativeBrowserArgumentsFailClosed(t *testing.T) {
	expected := firefoxManifest(t.TempDir())
	for _, args := range [][]string{{origin}, {origin, "--parent-window=0"}, {expected, firefoxID}} {
		if !browserArgument(args, expected) {
			t.Fatalf("expected browser invocation denied: %v", args)
		}
	}
	for _, args := range [][]string{nil, {expected}, {expected, "other@id"}, {"not-app-manifest.json", firefoxID}, {expected, firefoxID, "extra"}, {"chrome-extension://other/"}} {
		if browserArgument(args, expected) {
			t.Fatalf("unrecognized browser invocation accepted: %v", args)
		}
	}
}

func TestNativeReservationCannotQueueOrUseOldRoutes(t *testing.T) {
	for _, tc := range []struct {
		packet   string
		wantCall bool
	}{
		{`{"handoffReservation":{"action":"reserve","id":"abc","fingerprint":"def"}}`, true},
		{`{"handoffReservation":{"action":"reserve"},"links":[]}`, false},
		{`{"handoffReservation":{"action":"reserve"},"links":null}`, false},
		{`{"handoffReservation":null,"links":["https://example.test/never"]}`, false},
		{`{"handoffReservation":{"action":"reserve"},"check":"native-host-v1"}`, false},
		{`{"handoffReservation":{"action":"reserve","url":"https://example.test/file"}}`, false},
	} {
		var frame bytes.Buffer
		if err := binary.Write(&frame, binary.LittleEndian, uint32(len(tc.packet))); err != nil {
			t.Fatal(err)
		}
		frame.WriteString(tc.packet)
		called := false
		res, err := receive(&frame, func(string, []string) error {
			t.Fatal("handoff reservation must not create download")
			return nil
		}, func(req browserinbox.HandoffReservation) (string, error) {
			called = true
			return "reserved", nil
		})
		if called != tc.wantCall || (err == nil) != tc.wantCall || (res.Reservation == "reserved") != tc.wantCall {
			t.Fatalf("packet %s: %v %v %v", tc.packet, called, res, err)
		}
	}
}
