package main

import (
	"bytes"
	"encoding/binary"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

func TestOfferFramingRejectsApprovalAndMixedRoutes(t *testing.T) {
	const bare = `"handoffOfferClaim":{"nonce":"a","downloadId":42,"profileKey":"b","transaction":"c","artifactFingerprint":"d"}`
	for _, tc := range []struct {
		message      string
		wantAccepted bool
	}{
		{"{" + bare + "}", true},
		{"{" + bare + `,"links":[]}`, false},
		{"{" + bare + `,"check":"native-host-v1"}`, false},
		{`{"handoffOfferClaim":{"nonce":"a","approved":true}}`, false},
		{`{"handoffOfferClaim":{"nonce":"a","cancelled":true}}`, false},
		{`{"handoffOfferClaim":null,"links":["https://invalid.test"]}`, false},
		{`{"handoffOfferClaim":{"nonce":"` + strings.Repeat("a", offerFrameCap) + `"}}`, false},
	} {
		var frame bytes.Buffer
		if err := binary.Write(&frame, binary.LittleEndian, uint32(len(tc.message))); err != nil {
			t.Fatal(err)
		}
		frame.WriteString(tc.message)
		got, err := receiveWithOffer(&frame, func(string, []string) error {
			t.Fatal("observation frame cannot queue links")
			return nil
		}, func(c browserinbox.HandoffOfferClaim) bool {
			return c.Nonce == "a" && c.DownloadID == 42
		})
		if (err == nil) != tc.wantAccepted || got.OK != tc.wantAccepted || (got.Offer == "observed-only") != tc.wantAccepted {
			t.Fatalf("unexpected offer result: %#v %v", got, err)
		}
	}
}
