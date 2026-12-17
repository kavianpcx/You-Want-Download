package downloader

import (
	"io"
	"sync"
	"sync/atomic"
)

// TransferDiagnostics describes only the current engine attempt. It does not
// include bytes buffered or discarded by the transport, TLS overhead, TCP
// retransmissions, or previous attempts persisted before restart.
type TransferDiagnostics struct {
	ConfiguredMax      int   `json:"configuredMax"`
	ActiveHTTPRequests int64 `json:"activeHttpRequests"`
	PeakHTTPRequests   int64 `json:"peakHttpRequests"`
	BodyBytesRead      int64 `json:"bodyBytesRead"`
	RetryBodyBytesRead int64 `json:"retryBodyBytesRead"`
}

type transferMeter struct {
	configuredMax                       int
	active, peak, payload, retryPayload atomic.Int64
}
type transferMeterKey struct{}
type transferRetryKey struct{}

func (m *transferMeter) snapshot() *TransferDiagnostics {
	if m == nil {
		return nil
	}
	return &TransferDiagnostics{m.configuredMax, m.active.Load(), m.peak.Load(), m.payload.Load(), m.retryPayload.Load()}
}
func (m *transferMeter) begin() {
	n := m.active.Add(1)
	for prev := m.peak.Load(); n > prev && !m.peak.CompareAndSwap(prev, n); prev = m.peak.Load() {
	}
}

type measuredTransferBody struct {
	io.ReadCloser
	meter *transferMeter
	retry bool
	done  sync.Once
}

func (b *measuredTransferBody) Read(p []byte) (int, error) {
	n, err := b.ReadCloser.Read(p)
	if n > 0 {
		b.meter.payload.Add(int64(n))
		if b.retry {
			b.meter.retryPayload.Add(int64(n))
		}
	}
	return n, err
}
func (b *measuredTransferBody) Close() error {
	err := b.ReadCloser.Close()
	b.done.Do(func() { b.meter.active.Add(-1) })
	return err
}
