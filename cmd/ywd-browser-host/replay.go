package main

import (
	"bytes"
	"encoding/json"
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

func exactReplayFrame(raw []byte, keys ...string) (map[string]json.RawMessage, bool) {
	var object map[string]json.RawMessage
	if json.Unmarshal(raw, &object) != nil || len(object) != len(keys) {
		return nil, false
	}
	for _, key := range keys {
		v := object[key]
		if len(v) == 0 || bytes.Equal(v, []byte("null")) {
			return nil, false
		}
	}
	return object, true
}

func acceptReplayEvidence(data, nested []byte, handler func(browserinbox.BrowserReplayMessage) error) (response, error) {
	invalid := errors.New("invalid or unmatched browser evidence")
	if handler == nil || len(data) > 1536 {
		return response{}, invalid
	}
	if _, ok := exactReplayFrame(data, "handoffReplayEvidence"); !ok {
		return response{}, invalid
	}
	members, ok := exactReplayFrame(nested, "claim", "metadata")
	if !ok {
		return response{}, invalid
	}
	if _, ok := exactReplayFrame(members["claim"], "nonce", "profileKey", "transaction", "downloadId", "artifactFingerprint"); !ok {
		return response{}, invalid
	}
	if _, ok := exactReplayFrame(members["metadata"], "etag", "size", "requestAtMs", "responseAtMs", "downloadAtMs", "observedAtMs", "state"); !ok {
		return response{}, invalid
	}
	var packet browserinbox.BrowserReplayMessage
	if json.Unmarshal(nested, &packet) != nil {
		return response{}, invalid
	}
	if err := handler(packet); err != nil {
		return response{}, err
	}
	return response{OK: true, Replay: "received-browser-owned"}, nil
}

func recordLiveReplayEvidence(packet browserinbox.BrowserReplayMessage) error {
	peer, ok := browsersetup.IdentifyNativeHandoffPeer()
	if !ok {
		return errors.New("browser evidence sender not verified")
	}
	return browserinbox.RecordBrowserReplay(peer, packet)
}
