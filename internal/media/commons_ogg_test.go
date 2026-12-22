package media

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

func realOwnedOgg(t *testing.T) []byte {
	t.Helper()
	bin, e := exec.LookPath("ffmpeg")
	if e != nil {
		t.Skip("optional local FFmpeg fixture generator unavailable")
	}
	filename := filepath.Join(t.TempDir(), "owned.ogv")
	if out, e := exec.Command(bin, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=128x96:rate=10", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "2", "-c:v", "libtheora", "-pix_fmt", "yuv420p", "-c:a", "libvorbis", filename).CombinedOutput(); e != nil {
		t.Skipf("local FFmpeg Ogg encoders unavailable: %v %s", e, out)
	}
	data, e := os.ReadFile(filename)
	if e != nil {
		t.Fatal(e)
	}
	return data
}
func TestCommonsRealOggOriginalFallback(t *testing.T) {
	data := realOwnedOgg(t)
	if v, a, ok := identifyOggPrefix(data); !ok || v != "theora" || a != "vorbis" {
		t.Fatalf("actual generated Ogg codec proof failed: %s %s %v", v, a, ok)
	}
	raw := "https://upload.wikimedia.org/wikipedia/commons/a/a0/Owned_clip.ogv"
	jsonBody := fmt.Sprintf(`{"query":{"pages":[{"ns":6,"pageid":123,"title":"File:Owned clip.ogv","videoinfo":[{"url":%s,"size":%d,"mime":"video/ogg","derivatives":[{"src":"https://upload.wikimedia.org/wikipedia/commons/transcoded/a/a0/Owned_clip.ogv/Owned_clip.ogv.120p.webm.m3u8","type":"application/vnd.apple.mpegurl","transcodekey":"manifest"}]}]}]}}`, strconv.Quote(raw+"?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"), len(data))
	if !json.Valid([]byte(jsonBody)) {
		t.Fatal(jsonBody)
	}
	for _, mode := range []string{"valid", "bad-range", "ignored-range", "bad-crc", "redirect"} {
		t.Run(mode, func(t *testing.T) {
			calls := []string{}
			hit := 0
			transport := commonsTransport(func(req *http.Request) (*http.Response, error) {
				h := http.Header{}
				status := 200
				body := []byte{}
				calls = append(calls, req.Method+" "+req.URL.Hostname())
				switch {
				case req.Method == "GET" && req.URL.Hostname() == "commons.wikimedia.org":
					h.Set("Content-Type", "application/json")
					body = []byte(jsonBody)
				case req.Method == "GET" && req.URL.String() == raw:
					hit++
					n := min(len(data)-1, maxOggProbe)
					if req.Header.Get("Range") != fmt.Sprintf("bytes=0-%d", n-1) {
						t.Fatalf("incorrect bounded Range: %s", req.Header.Get("Range"))
					}
					status = 206
					h.Set("Content-Type", "video/ogg")
					h.Set("Content-Length", strconv.Itoa(n))
					h.Set("Content-Range", fmt.Sprintf("bytes 0-%d/%d", n-1, len(data)))
					body = append([]byte(nil), data[:n]...)
					switch mode {
					case "bad-range":
						h.Set("Content-Range", "bytes 0-5/100")
					case "ignored-range":
						status = 200
					case "bad-crc":
						body[22] ^= 1
					case "redirect":
						status = 307
						h.Set("Location", "https://evil.example/owned.ogv")
					}
				case req.Method == "HEAD" && req.URL.String() == raw:
					h.Set("Content-Type", "video/ogg")
					h.Set("Content-Length", strconv.Itoa(len(data)))
				default:
					t.Errorf("unexpected request %s %s", req.Method, req.URL)
				}
				return &http.Response{StatusCode: status, Header: h, Body: io.NopCloser(bytes.NewReader(body)), Request: req}, nil
			})
			r := NewResolver(Options{HTTPClient: &http.Client{Transport: transport}, DirectPlanSupported: true})
			res, e := r.Resolve(context.Background(), "https://commons.wikimedia.org/wiki/File:Owned_clip.ogv")
			if e != nil || hit != 1 {
				t.Fatalf("actual adapter %v %v", res, e)
			}
			if mode == "valid" {
				p, e := res.Plan("original")
				if e != nil || p.SizeBytes != int64(len(data)) || len(res.Formats) != 1 || res.Formats[0].VideoCodec != "theora" || res.Formats[0].AudioCodec != "vorbis" || len(calls) != 3 {
					t.Fatalf("actual audio/video original not admitted: %+v %+v %v %v", res, p, e, calls)
				}
			} else if len(res.Formats) != 0 || len(calls) != 2 {
				t.Fatalf("unsafe header admitted in mode %s %+v %v", mode, res, calls)
			}
		})
	}
}

// Test malformed stream IDs and unknown packets with valid CRC to distinguish
// mere CRC detection from actual stream identification.
func TestOggPrefixFailsClosed(t *testing.T) {
	data := realOwnedOgg(t)
	n := int(data[26])
	headerLen := 27 + n
	for _, l := range data[27 : 27+n] {
		headerLen += int(l)
	}
	for _, mode := range []string{"corrupt-crc", "unknown-codec", "duplicate-serial", "missing-data-page"} {
		b := append([]byte(nil), data...)
		switch mode {
		case "corrupt-crc":
			b[22] ^= 1
		case "unknown-codec":
			copy(b[27+n:], strings.Repeat("x", 7))
			binary.LittleEndian.PutUint32(b[22:26], oggCRC(b[:headerLen]))
		case "duplicate-serial":
			copy(b[headerLen+14:headerLen+18], b[14:18])
			count := int(b[headerLen+26])
			second := 27 + count
			for _, l := range b[headerLen+27 : headerLen+27+count] {
				second += int(l)
			}
			binary.LittleEndian.PutUint32(b[headerLen+22:headerLen+26], oggCRC(b[headerLen:headerLen+second]))
		case "missing-data-page":
			b = b[:headerLen]
		}
		if _, _, ok := identifyOggPrefix(b); ok {
			t.Fatalf("accepted malformed %s", mode)
		}
	}
}
