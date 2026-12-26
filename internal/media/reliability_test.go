package media

import (
	"context"
	"strings"
	"testing"
)

func TestMissingResolverIncident(t *testing.T) {
	for _, raw := range []string{"https://youtu.be/00000000000", "https://www.youtube.com/watch?v=00000000000", "https://music.youtube.com/watch?v=00000000000"} {
		r := NewResolver(Options{})
		r.run = func(context.Context, string, bool) ([]byte, error) { t.Fatal("unexpected process"); return nil, nil }
		got, err := r.Resolve(context.Background(), raw)
		t.Log(got.Source, got.Status, got.Message)
		if err != nil || got.Status != StatusPartial || len(got.Formats) != 0 || !strings.Contains(got.Message, "yt-dlp") {
			t.Error("no actionable setup path")
		}
	}
}

func TestSanitizedInspection(t *testing.T) {
	for evidence, code := range map[string]string{"SSL: certificate_verify_failed": "tls", "getaddrinfo failed": "dns", "HTTP Error 403": "access", "ProxyError": "proxy", "unknown": "resolver-failed", "no such option": "incompatible", "JavaScript runtime": "runtime", "timed out": "timeout", "HTTP Error 429": "rate", "Unsupported URL": "unsupported", "No video formats found": "no-formats"} {
		got := inspectionError(Result{}, classifyFailure(context.Canceled, evidence+" https://example.invalid/?key=SECRET"))
		if got.Diagnostic != code || got.Message == "" || strings.Contains(got.Message, "SECRET") {
			t.Error(code, got.Diagnostic)
		}
	}
}
