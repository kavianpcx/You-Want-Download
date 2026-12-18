package main

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

func TestReplayIPCOnlyAcceptsMinimizedPairedBrowserEvidence(t *testing.T) {
	const inner = `{"claim":{"nonce":"a","profileKey":"b","transaction":"c","downloadId":19,"artifactFingerprint":"d"}, "metadata":{"etag":"\"pin\"","size":3,"requestAtMs":1,"responseAtMs":2,"downloadAtMs":3,"observedAtMs":4,"state":"in_progress"}}`
	cases := []struct {
		packet string
		ok     bool
	}{
		{`{"handoffReplayEvidence":` + inner + `}`, true},
		{`{"handoffReplayEvidence":` + inner + `,"links":[]}`, false},
		{`{"handoffReplayEvidence":` + strings.Replace(inner, `"profileKey":"b"`, `"profileKey":null`, 1) + `}`, false},
		{`{"handoffReplayEvidence":` + strings.Replace(inner, `"size":3`, `"size":3,"approved":true`, 1) + `}`, false},
		{`{"handoffReplayEvidence":` + strings.Replace(inner, `"size":3`, `"size":3,"authorization":"secret"`, 1) + `}`, false},
		{`{"handoffReplayEvidence":` + strings.Replace(inner, `"state":"in_progress"`, `"state":"in_progress","url":"https://other.example/file"`, 1) + `}`, false},
	}
	for _, tc := range cases {
		var frame struct {
			Payload json.RawMessage `json:"handoffReplayEvidence"`
		}
		if err := json.Unmarshal([]byte(tc.packet), &frame); err != nil {
			t.Fatal(err)
		}
		called := false
		response, err := acceptReplayEvidence([]byte(tc.packet), frame.Payload, func(msg browserinbox.BrowserReplayMessage) error {
			called = true
			if msg.Claim.DownloadID != 19 || msg.Metadata.ETag != `"pin"` {
				t.Fatalf("unexpected native body: %#v", msg)
			}
			return nil
		})
		if called != tc.ok || (err == nil) != tc.ok || response.OK != tc.ok || (response.Replay == "received-browser-owned") != tc.ok {
			t.Fatalf("unscoped replay frame: %+v %v", response, err)
		}
	}
}
