package main

import (
	"fmt"
	"strings"
	"sync"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

const failureBurstDelay = 2 * time.Second
const failureCooldown = 20 * time.Second

type downloadFailureNotices struct {
	mu      sync.Mutex
	pending map[string]downloader.FinalFailure
	timer   *time.Timer
	last    time.Time
	stopped bool
}

func (n *downloadFailureNotices) stop() {
	n.mu.Lock()
	defer n.mu.Unlock()
	n.stopped = true
	if n.timer != nil {
		n.timer.Stop()
		n.timer = nil
	}
	n.pending = nil
}

// SetDownloadNoticeLanguage mirrors the saved app interface preference.
// Nothing is added to the dedicated native notification history.
func (a *App) SetDownloadNoticeLanguage(language string) {
	if language != "fa" {
		language = "en"
	}
	a.noticeLanguage.Store(&language)
}

func (a *App) scheduleDownloadFailure(item downloader.FinalFailure) {
	if a.ctx == nil || a.forceQuit.Load() || !a.trayAvailable.Load() {
		return
	}
	n := &a.failureNotices
	n.mu.Lock()
	defer n.mu.Unlock()
	if n.stopped {
		return
	}
	if n.pending == nil {
		n.pending = make(map[string]downloader.FinalFailure)
	}
	n.pending[item.ID] = item
	if n.timer == nil {
		delay := max(failureBurstDelay, time.Until(n.last.Add(failureCooldown)))
		n.timer = time.AfterFunc(delay, a.deliverDownloadFailures)
	}
}

func (a *App) deliverDownloadFailures() {
	n := &a.failureNotices
	n.mu.Lock()
	batch := n.pending
	n.pending = nil
	n.timer = nil
	stopped := n.stopped
	// Reserve a single emission slot even if an engine update races this flush.
	n.last = time.Now()
	n.mu.Unlock()
	if stopped || a.forceQuit.Load() || a.engine == nil || a.ctx == nil {
		return
	}
	failures := a.engine.StillFailed(batch)
	if len(failures) == 0 {
		return
	}
	fa := a.noticeLanguage.Load()
	title, body := formatFailureNotice(failures, fa != nil && *fa == "fa")
	a.showDownloadFailureNotice(title, body)
}

func safeNoticeFilename(name string) string {
	name = strings.TrimSpace(name)
	if name == "" || len([]rune(name)) > 72 || strings.ContainsAny(name, ":/\\?&#=\r\n\t") {
		return ""
	}
	for _, c := range name {
		if c < 32 || c == 127 || c >= 0x202a && c <= 0x202e || c >= 0x2066 && c <= 0x2069 {
			return ""
		}
	}
	return name
}

func formatFailureNotice(items []downloader.FinalFailure, persian bool) (title, body string) {
	if len(items) == 0 {
		return "", ""
	}
	reasons := map[string]string{"denied": "The server denied access.", "unavailable": "The link is no longer available.", "rate": "The server limited downloads.", "network": "The server or connection stopped responding.", "storage": "The download drive is full.", "write": "The app could not write to the download folder.", "integrity": "The file could not be verified.", "unknown": "The download stopped."}
	tail := "Open Failed downloads for details."
	if persian {
		reasons = map[string]string{"denied": "سرور اجازهٔ دانلود نداد.", "unavailable": "لینک دیگر در دسترس نیست.", "rate": "سرور دانلود را محدود کرد.", "network": "اتصال قطع شد یا سرور پاسخ نداد.", "storage": "فضای درایو دانلود پر است.", "write": "برنامه نتوانست در پوشهٔ دانلود بنویسد.", "integrity": "صحت فایل تأیید نشد.", "unknown": "دانلود متوقف شد."}
		tail = "برای جزئیات، دانلودهای ناموفق را باز کن."
	}
	if len(items) == 1 {
		title = "A download needs attention"
		if persian {
			title = "یک دانلود نیاز به بررسی دارد"
		}
		message := reasons[items[0].Reason]
		if message == "" {
			message = reasons["unknown"]
		}
		if name := safeNoticeFilename(items[0].Name); name != "" {
			message = name + "\n" + message
		}
		return title, message + " " + tail
	}
	if persian {
		count := strings.NewReplacer("0", "۰", "1", "۱", "2", "۲", "3", "۳", "4", "۴", "5", "۵", "6", "۶", "7", "۷", "8", "۸", "9", "۹").Replace(fmt.Sprint(len(items)))
		title = count + " دانلود نیاز به بررسی دارند"
	} else {
		title = fmt.Sprintf("%d downloads need attention", len(items))
	}
	allSame := true
	for _, item := range items[1:] {
		if item.Reason != items[0].Reason {
			allSame = false
			break
		}
	}
	if allSame && reasons[items[0].Reason] != "" {
		tail = reasons[items[0].Reason] + " " + tail
	}
	return title, tail
}
