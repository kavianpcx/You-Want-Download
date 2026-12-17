//go:build windows

package fileicons

import "testing"

func TestUnregisteredSuffixUsesReviewFallback(t *testing.T) {
	ext := "ywd-qa-no-such-extension-9b7a4"
	if associationString(ext, 15) != "" {
		t.Fatal("Windows returned an Unknown/generic icon instead of the review fallback")
	}
	if image := associatedIcon(ext); image != nil {
		t.Fatal("unregistered suffix should not replace the review fallback")
	}
}

func TestUnsafeRegistryPathCannotReachFile(t *testing.T) {
	for _, path := range []string{`C:\Users\Public\Downloads\payload.exe`, `C:\Windows\Temp\icon.ico`, `C:\Program Files\Other\..\..\Users\Public\payload.dll`, `\\server\share\file.ico`, `\\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1\image.dll`, `C:\Windows\System32\example.dll:stream`, `C:\Users\Public\image.svg`} {
		if v := staticIconPath(path); v != "" {
			t.Fatalf("unsafe registry icon path accepted: %q", v)
		}
	}
}
