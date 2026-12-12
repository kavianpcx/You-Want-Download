//go:build windows

package fileicons

import "testing"

func TestUnregisteredSuffixUsesReviewFallback(t *testing.T) {
	ext := "ywd-qa-no-such-extension-9b7a4"
	if hasRegisteredIcon(ext) {
		t.Fatal("Windows returned an Unknown/generic icon instead of the review fallback")
	}
	if image := associatedIcon(ext); image != nil {
		t.Fatal("unregistered suffix should not replace the review fallback")
	}
}
