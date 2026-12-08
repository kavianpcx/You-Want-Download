package main

import (
	"bytes"
	"encoding/binary"
	"strings"
	"testing"
)

func TestNativeMessageFraming(t *testing.T) {
	var framed bytes.Buffer
	msg := []byte(`{"links":["https://example.test/a"]}`)
	if err := binary.Write(&framed, binary.LittleEndian, uint32(len(msg))); err != nil {
		t.Fatal(err)
	}
	framed.Write(msg)
	called := false
	if err := receive(&framed, func(links []string) error {
		called = true
		if len(links) != 1 || links[0] != "https://example.test/a" {
			t.Fatalf("unexpected request %v", links)
		}
		return nil
	}); err != nil || !called {
		t.Fatalf("receive: %v, called=%v", err, called)
	}
	for _, bad := range []string{"\xff\xff\xff\xff", "\x0f\x00\x00\x00{}", "\x03\x00\x00\x00[+]"} {
		if err := receive(strings.NewReader(bad), func([]string) error { t.Fatal("invalid packet forwarded"); return nil }); err == nil {
			t.Fatal("invalid frame accepted")
		}
	}
}
