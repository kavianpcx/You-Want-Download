package main

import (
	"bytes"
	"encoding/json"
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

const offerFrameCap = 1024

func acceptOfferClaim(data, nested []byte, handler func(browserinbox.HandoffOfferClaim) bool) (response, error) {
	invalid := errors.New("invalid or unmatched handoff observation")
	if handler == nil || len(data) > offerFrameCap {
		return response{}, invalid
	}
	var fields map[string]json.RawMessage
	if json.Unmarshal(data, &fields) != nil || len(fields) != 1 {
		return response{}, invalid
	}
	var members map[string]json.RawMessage
	if json.Unmarshal(nested, &members) != nil || len(members) != 5 {
		return response{}, invalid
	}
	for _, key := range []string{"nonce", "profileKey", "transaction", "downloadId", "artifactFingerprint"} {
		value := members[key]
		if len(value) == 0 || bytes.Equal(value, []byte("null")) {
			return response{}, invalid
		}
	}
	var claim *browserinbox.HandoffOfferClaim
	parser := json.NewDecoder(bytes.NewReader(nested))
	parser.DisallowUnknownFields()
	if parser.Decode(&claim) != nil || claim == nil || !handler(*claim) {
		return response{}, invalid
	}
	return response{OK: true, Offer: "observed-only"}, nil
}

func verifyLiveOfferClaim(request browserinbox.HandoffOfferClaim) bool {
	peer, ok := browsersetup.IdentifyNativeHandoffPeer()
	return ok && browserinbox.ObserveHandoffOffer(peer, request)
}
