package main

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"runtime"
	"strconv"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

func (a *App) BrowserArtifactReviewAvailable(browser string) bool {
	return runtime.GOOS == "windows" && a.BrowserSetupStatus(browser).Connected
}

// ReviewBrowserArtifactOffer never queues a transfer. The exact native
// browser item is retrieved by its pairing code, never a renderer-supplied
// URL. A native prompt shows the actual browser item's URL and the
// independently obtained pin before issuing an observation-only token.
func (a *App) ReviewBrowserArtifactOffer(browser, code, digest, byteCount string) (string, error) {
	if runtime.GOOS != "windows" || a.ctx == nil {
		return "", errors.New("this browser review is available on supported Windows installations")
	}
	pin, size, err := browserReviewPin(digest, byteCount)
	if err != nil {
		return "", err
	}
	code = strings.TrimSpace(code)
	in, err := browserinbox.LookupBrowserIntake(browser, code)
	if err != nil {
		return "", errors.New("no matching live browser artifact; start the review from the selected browser")
	}
	const approve = "Yes"
	answer, err := wailsruntime.MessageDialog(a.ctx, wailsruntime.MessageDialogOptions{
		Type: wailsruntime.QuestionDialog, Title: "Review pinned browser artifact",
		Message: fmt.Sprintf("Review this exact artifact?\n\n%s\n\n%d bytes\nSHA-256: %s\n\nUse a checksum from a publisher you trust. Your browser stays in control. This review does not start, move, or cancel a download.", in.URL, size, pin),
		Buttons: []string{approve, "No"}, DefaultButton: "No", CancelButton: "No",
	})
	if err != nil {
		return "", err
	}
	if answer != approve {
		return "", nil
	}
	// The receipt and receiving process must still match after the user
	// considers the dialog. No fallback is allowed if the recipient changed.
	current, err := browserinbox.LookupBrowserIntake(browser, code)
	if err != nil || current != in {
		return "", errors.New("browser review expired; no download was changed")
	}
	nonce, fingerprint, err := browserinbox.IssueReviewedIntakeObservation(current, pin, size)
	if err != nil {
		return "", errors.New("browser review could not be approved; no download was changed")
	}
	reply, err := json.Marshal(struct {
		Nonce       string `json:"nonce"`
		Fingerprint string `json:"artifactFingerprint"`
	}{nonce, fingerprint})
	if err != nil {
		return "", err
	}
	return string(reply), nil
}

func browserReviewPin(hash, byteCount string) (string, int64, error) {
	hash = strings.ToLower(strings.TrimSpace(hash))
	data, decode := hex.DecodeString(hash)
	if len(hash) != 64 || decode != nil || len(data) != 32 || hash == strings.Repeat("0", 64) {
		return "", 0, errors.New("enter an independently verified SHA-256 checksum")
	}
	n, err := strconv.ParseInt(strings.TrimSpace(byteCount), 10, 64)
	if err != nil || n < 1 || strconv.FormatInt(n, 10) != strings.TrimSpace(byteCount) {
		return "", 0, errors.New("enter the exact published byte size")
	}
	return hash, n, nil
}
