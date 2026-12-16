package tray

import (
	"reflect"
	"testing"
)

func TestNoticeTextPreservesTermination(t *testing.T) {
	cases := []struct {
		input string
		size  int
		want  []uint16
	}{
		{"x💡a", 3, []uint16{120, 0, 0}},
		{"x💡a", 4, []uint16{120, 0xd83d, 0xdca1, 0}},
		{"A\x00ب", 3, []uint16{65, 0x628, 0}},
		{"abc", 1, []uint16{0}},
	}
	for _, c := range cases {
		out := make([]uint16, c.size)
		for i := range out {
			out[i] = 1
		}
		copyNotice(out, c.input)
		if !reflect.DeepEqual(out, c.want) {
			t.Fatalf("%q -> %x, want %x", c.input, out, c.want)
		}
	}
}
