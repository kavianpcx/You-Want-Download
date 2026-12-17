package downloader

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestNovaTransferMeterCountsReadRetryBodyAndActiveRequests(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { _, _ = io.WriteString(w, "six123") }))
	defer srv.Close()
	meter := &transferMeter{configuredMax: 4}
	ctx := context.WithValue(context.Background(), transferMeterKey{}, meter)
	e := New("", "")
	initial, err := e.clientRequest(ctx, srv.Client(), http.MethodGet, srv.URL, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer initial.Body.Close()
	retry, err := e.clientRequest(context.WithValue(ctx, transferRetryKey{}, true), srv.Client(), http.MethodGet, srv.URL, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer retry.Body.Close()
	if d := meter.snapshot(); d.ActiveHTTPRequests != 2 || d.PeakHTTPRequests != 2 || d.BodyBytesRead != 0 {
		t.Fatalf("before body reads: %+v", d)
	}
	if _, err = io.CopyN(io.Discard, initial.Body, 2); err != nil {
		t.Fatal(err)
	}
	if _, err = io.Copy(io.Discard, retry.Body); err != nil {
		t.Fatal(err)
	}
	_ = initial.Body.Close()
	_ = retry.Body.Close()
	if d := meter.snapshot(); d.ActiveHTTPRequests != 0 || d.PeakHTTPRequests != 2 || d.BodyBytesRead != 8 || d.RetryBodyBytesRead != 6 {
		t.Fatalf("final: %+v", d)
	}
}
