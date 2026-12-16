package tray

import (
	"strings"
	utf16enc "unicode/utf16"
)

// Copy only complete UTF-16 code points, leaving space for the NUL.
func copyNotice(dst []uint16, text string) {
	if len(dst) == 0 {
		return
	}
	clear(dst)
	units := utf16enc.Encode([]rune(strings.ReplaceAll(text, "\x00", "")))
	n := min(len(units), len(dst)-1)
	if n > 0 && units[n-1] >= 0xD800 && units[n-1] <= 0xDBFF {
		n--
	}
	copy(dst, units[:n])
}
