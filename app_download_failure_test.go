package main

import (
	"fmt"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestFormatDownloadFailureNoticePrivacyAndGrouping(t *testing.T) {
	filename := "map-1.zip"
	title, body := formatFailureNotice([]downloader.FinalFailure{{Name: filename, Reason: "denied"}}, false)
	if title != "A download needs attention" || !strings.Contains(body, filename) || !strings.Contains(body, "denied access") {
		t.Fatal(title, body)
	}
	secret := "https://example.test/download?token=do-not-leak"
	_, body = formatFailureNotice([]downloader.FinalFailure{{Name: secret, Reason: "rate"}}, false)
	if strings.Contains(body, secret) || strings.Contains(body, "do-not-leak") || !strings.Contains(body, "limited") {
		t.Fatal(body)
	}
	batch := make([]downloader.FinalFailure, 100)
	for i := range batch {
		batch[i] = downloader.FinalFailure{ID: fmt.Sprint(i), Name: "copy.zip", Reason: "network"}
	}
	title, body = formatFailureNotice(batch, true)
	if !strings.Contains(title, "۱۰۰") || !strings.Contains(body, "اتصال") || strings.Contains(body, "copy.zip") {
		t.Fatal(title, body)
	}
}
