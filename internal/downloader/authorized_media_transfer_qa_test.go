package downloader

// Independent, genuine authorized media fixture. The PCM content is generated
// here; the engine makes actual loopback HTTP Range requests and writes the
// output. This proves normal direct media intake without any external service
// claim or exception to the public-extractor SSRF policy.
import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"math"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func TestIndependentAuthorizedDirectPCMDownload(t *testing.T) {
	const sampleRate = 44100
	const frameCount = sampleRate * 2
	const channels = 2
	var b bytes.Buffer
	payloadSize := uint32(frameCount * channels * 2)
	write := func(v any) {
		if e := binary.Write(&b, binary.LittleEndian, v); e != nil {
			t.Fatal(e)
		}
	}
	b.WriteString("RIFF")
	write(payloadSize + 36)
	b.WriteString("WAVEfmt ")
	write(uint32(16))
	write(uint16(1))
	write(uint16(channels))
	write(uint32(sampleRate))
	write(uint32(sampleRate * channels * 2))
	write(uint16(channels * 2))
	write(uint16(16))
	b.WriteString("data")
	write(payloadSize)
	for i := 0; i < frameCount; i++ {
		v := int16(math.Sin(float64(i)*2*math.Pi*440/sampleRate) * 10000)
		write(v)
		write(v)
	}
	contents := b.Bytes()
	sum := sha256.Sum256(contents)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "audio/wav")
		w.Header().Set("ETag", `"synthetic-pcm-v1"`)
		http.ServeContent(w, r, "tone.wav", time.Unix(1, 0), bytes.NewReader(contents))
	}))
	defer srv.Close()
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	url := srv.URL + "/tone.wav"
	classified := media.Classify(url)
	if classified.Kind != media.KindDirect || classified.Status != media.StatusDirect {
		t.Fatalf("direct PCM was incorrectly classified as extraction: %+v", classified)
	}
	// The guarded media path must refuse local loopback even when owned by this test.
	if _, err := e.Add(AddRequest{URL: url, PublicMedia: true}); err == nil {
		t.Fatal("guarded extracted-media route accepted a private origin")
	}
	id, err := e.Add(AddRequest{URL: url, SHA256: hex.EncodeToString(sum[:])})
	if err != nil {
		t.Fatal(err)
	}
	j := await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(got, contents) || !j.Verified || j.PublicMedia {
		t.Fatalf("ordinary media transfer integrity or route failed: bytes=%d expected=%d verified=%v publicMedia=%v", len(got), len(contents), j.Verified, j.PublicMedia)
	}
	if len(got) < 44 || string(got[:4]) != "RIFF" || string(got[8:12]) != "WAVE" || binary.LittleEndian.Uint32(got[40:44]) != payloadSize {
		t.Fatal("media file structure lost")
	}
	t.Logf("actual generated PCM 2s, %d bytes, SHA-256 %x; exact network payload, ordinary engine, guarded private source refused", len(got), sum)
}
