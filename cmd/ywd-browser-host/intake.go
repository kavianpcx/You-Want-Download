package main

import (
	"bytes"
	"encoding/json"
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

func acceptIntakeFrame(data, nested []byte, handler func(browserinbox.HandoffIntake) error) (response, error) {
	invalid := errors.New("invalid or unmatched browser artifact intake")
	var outer, members map[string]json.RawMessage
	if handler == nil || len(data) > 1536 || json.Unmarshal(data, &outer) != nil || len(outer) != 1 ||
		json.Unmarshal(nested, &members) != nil || len(members) != 5 {
		return response{}, invalid
	}
	for _, key := range []string{"code", "profileKey", "transaction", "downloadId", "url"} {
		value := members[key]
		if len(value) == 0 || bytes.Equal(value, []byte("null")) {
			return response{}, invalid
		}
	}
	var packet browserinbox.HandoffIntake
	parser := json.NewDecoder(bytes.NewReader(nested))
	parser.DisallowUnknownFields()
	if parser.Decode(&packet) != nil {
		return response{}, invalid
	}
	if err := handler(packet); err != nil {
		return response{}, err
	}
	return response{OK: true, Intake: "review-only"}, nil
}

func recordLiveIntake(packet browserinbox.HandoffIntake) error {
	peer, ok := browsersetup.IdentifyNativeHandoffPeer()
	if !ok {
		return errors.New("browser artifact sender was not verified")
	}
	return browserinbox.RecordBrowserIntake(peer, packet)
}

func acceptIntakeReadiness(data []byte, chromium bool) (response, error) {
	var fields map[string]json.RawMessage
	if chromium && len(data) <= 128 && json.Unmarshal(data, &fields) == nil && len(fields) == 1 {
		if _, ok := browsersetup.IdentifyNativeHandoffPeer(); ok {
			browsersetup.RecordNativeConnection()
			return response{OK: true, Check: "handoff-intake-v1"}, nil
		}
	}
	return response{}, errors.New("artifact review is not available for this browser")
}
