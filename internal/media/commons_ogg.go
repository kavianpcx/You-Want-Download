package media

// Ogg original metadata probe: RFC 3533 requires grouped stream BOS pages
// before data pages. Xiph identification headers identify actual Theora/Vorbis
// streams; RFC 7845 defines OpusHead. This is a bounded metadata observation,
// not a full-file decoder or proof that later chained streams are playable.
// https://www.rfc-editor.org/rfc/rfc3533
// https://xiph.org/theora/doc/Theora.pdf
// https://xiph.org/vorbis/doc/Vorbis_I_spec.html
// https://www.rfc-editor.org/rfc/rfc7845
import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"path"
	"strings"
)

const maxOggProbe = 64 << 10

// CRC-32 used by Ogg pages, non-reflected polynomial, no initial/final XOR.
func oggCRC(page []byte) uint32 {
	var crc uint32
	for i, v := range page {
		if i >= 22 && i < 26 {
			v = 0
		}
		crc ^= uint32(v) << 24
		for k := 0; k < 8; k++ {
			if crc&0x80000000 != 0 {
				crc = (crc << 1) ^ 0x04c11db7
			} else {
				crc <<= 1
			}
		}
	}
	return crc
}

func identifyOggPrefix(data []byte) (video, audio string, ok bool) {
	video, audio = "none", "none"
	streams := map[uint32]bool{}
	skeleton := false
	for len(data) >= 27 {
		if string(data[:4]) != "OggS" || data[4] != 0 || data[5]&^byte(7) != 0 {
			return "", "", false
		}
		serial := binary.LittleEndian.Uint32(data[14:18])
		if data[5]&2 == 0 {
			// A non-BOS page belonging to an already seen logical stream establishes
			// the end of the initial grouped stream identification section.
			if !streams[serial] || len(streams) == 0 || video == "none" && audio == "none" {
				return "", "", false
			}
			return video, audio, true
		}
		if data[5] != 2 || binary.LittleEndian.Uint64(data[6:14]) != 0 || binary.LittleEndian.Uint32(data[18:22]) != 0 || streams[serial] || len(streams) >= 8 {
			return "", "", false
		}
		count := int(data[26])
		if count == 0 || len(data) < 27+count {
			return "", "", false
		}
		lens := data[27 : 27+count]
		length := 0
		for i, s := range lens {
			length += int(s)
			if s < 255 && i != len(lens)-1 {
				return "", "", false
			}
		}
		if lens[len(lens)-1] == 255 || length < 8 || len(data) < 27+count+length {
			return "", "", false
		}
		whole := data[:27+count+length]
		if oggCRC(whole) != binary.LittleEndian.Uint32(whole[22:26]) {
			return "", "", false
		}
		packet := data[27+count : 27+count+length]
		switch {
		case len(packet) == 42 && bytes.Equal(packet[:7], []byte{0x80, 't', 'h', 'e', 'o', 'r', 'a'}) && packet[7] == 3:
			if video != "none" {
				return "", "", false
			}
			video = "theora"
		case len(packet) == 30 && bytes.Equal(packet[:7], []byte{1, 'v', 'o', 'r', 'b', 'i', 's'}) && binary.LittleEndian.Uint32(packet[7:11]) == 0 && packet[11] > 0 && binary.LittleEndian.Uint32(packet[12:16]) > 0 && packet[29]&1 == 1:
			if audio != "none" {
				return "", "", false
			}
			audio = "vorbis"
		case len(packet) >= 19 && bytes.Equal(packet[:8], []byte("OpusHead")) && packet[8] >= 1 && packet[8] < 16 && packet[9] > 0:
			if audio != "none" {
				return "", "", false
			}
			audio = "opus"
		case len(packet) >= 64 && bytes.Equal(packet[:8], []byte("fishead\x00")):
			if skeleton {
				return "", "", false
			}
			skeleton = true
		default:
			return "", "", false
		}
		streams[serial] = true
		data = data[len(whole):]
	}
	return "", "", false
}

func (r *Resolver) probeCommonsOggOriginal(ctx context.Context, u *url.URL, size int64, width, height int, mimeType string) (extractorFormat, string) {
	if !publicURL(u) || u.Scheme != "https" || u.Hostname() != "upload.wikimedia.org" || !strings.HasPrefix(u.Path, "/wikipedia/commons/") || u.RawQuery != "" || u.Fragment != "" || size <= 1 || size > 8<<30 {
		return extractorFormat{}, "publisher original location or size not eligible"
	}
	ext := strings.TrimPrefix(strings.ToLower(path.Ext(u.Path)), ".")
	if ext != "ogv" && ext != "ogg" && ext != "oga" && ext != "opus" {
		return extractorFormat{}, "publisher original is not an Ogg file"
	}
	if mimeType != "application/ogg" && mimeType != "video/ogg" && mimeType != "audio/ogg" && mimeType != "audio/opus" {
		return extractorFormat{}, "publisher original MIME is not a supported Ogg media type"
	}
	n := min(int64(maxOggProbe), size-1) // never request the complete media object during inspection
	req, e := http.NewRequestWithContext(ctx, http.MethodGet, u.String(), nil)
	if e != nil {
		return extractorFormat{}, "could not create original metadata request"
	}
	req.Header.Set("Range", fmt.Sprintf("bytes=0-%d", n-1))
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("User-Agent", "YouWantDownload/0.6.0 (https://github.com/kavianpcx/You-Want-Download)")
	// Don't follow any redirect for this representation probe. The public-only
	// transport remains enabled; this adds exact same-object request semantics.
	c := *r.client
	c.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	resp, e := c.Do(req)
	if e != nil {
		return extractorFormat{}, "original metadata request failed"
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusPartialContent || resp.Request == nil || resp.Request.URL.String() != u.String() || resp.Header.Get("Content-Range") != fmt.Sprintf("bytes 0-%d/%d", n-1, size) || contentLength(resp.Header) != n || resp.Uncompressed {
		return extractorFormat{}, "original source did not return the exact bounded 206 response"
	}
	enc := strings.ToLower(strings.TrimSpace(resp.Header.Get("Content-Encoding")))
	if enc != "" && enc != "identity" {
		return extractorFormat{}, "original metadata response used unexpected encoding"
	}
	t := contentType(resp.Header)
	if t != "video/ogg" && t != "audio/ogg" && t != "application/ogg" && t != "audio/opus" {
		return extractorFormat{}, "original metadata response MIME is not Ogg"
	}
	data, e := io.ReadAll(io.LimitReader(resp.Body, n+1))
	if e != nil || int64(len(data)) != n {
		return extractorFormat{}, "original metadata response length differs"
	}
	v, a, ok := identifyOggPrefix(data)
	if !ok || strings.HasPrefix(mimeType, "video/") && v == "none" || strings.HasPrefix(mimeType, "audio/") && v != "none" {
		return extractorFormat{}, "original Ogg stream identification could not be verified"
	}
	return extractorFormat{ID: "original", URL: u.String(), Extension: ext, Protocol: "https", Vcodec: v, Acodec: a, Width: width, Height: height, Filesize: size}, ""
}
