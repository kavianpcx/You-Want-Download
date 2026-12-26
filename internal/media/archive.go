package media

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"net/http"
	"net/url"
	"path"
	"regexp"
	"strconv"
	"strings"
)

var archiveIdentifier = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$`)
var archiveFileName = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_. -]{0,119}$`)

// The Archive metadata API describes public files, not a universal license.
// This adapter only handles the explicitly public-domain NASA audio collection
// and selects individually listed MP3 files. It does not open Archive streams.
func (r *Resolver) resolveArchive(ctx context.Context, res Result, u *url.URL) Result {
	res.Status = StatusUnsupported
	res.Message = "This Archive item has no supported public-domain audio download."
	if u.Scheme != "https" || u.Host != "archive.org" || u.User != nil || u.RawQuery != "" || u.Fragment != "" {
		return res
	}
	p, ok := strings.CutPrefix(u.Path, "/details/")
	id, name, file := strings.Cut(strings.TrimSuffix(p, "/"), "/")
	if !ok || !archiveIdentifier.MatchString(id) || file && !archiveFileName.MatchString(name) {
		return res
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, "https://archive.org/metadata/"+id, nil)
	if err != nil {
		return res
	}
	req.Header.Set("Accept", "application/json")
	client := *r.client
	client.Jar = nil
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	resp, err := client.Do(req)
	if err != nil {
		return res
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK || contentType(resp.Header) != "application/json" {
		return res
	}
	const limit = 2 << 20
	body, err := io.ReadAll(io.LimitReader(resp.Body, limit+1))
	if err != nil || len(body) > limit {
		return res
	}
	var item struct {
		Restricted json.RawMessage `json:"is_dark"`
		Metadata struct {
			ID string `json:"identifier"`
			Title string `json:"title"`
			Creator string `json:"creator"`
			License string `json:"licenseurl"`
			Collection []string `json:"collection"`
			Restricted json.RawMessage `json:"access-restricted-item"`
			Lending json.RawMessage `json:"lending___status"`
		} `json:"metadata"`
		Files []struct {
			Name string `json:"name"`
			Format string `json:"format"`
			Size string `json:"size"`
			Duration string `json:"length"`
			Private json.RawMessage `json:"private"`
		} `json:"files"`
	}
	if json.Unmarshal(body, &item) != nil || item.Metadata.ID != id ||
		!archivePublicFlag(item.Restricted) || !archivePublicFlag(item.Metadata.Restricted) ||
		len(item.Metadata.Lending) != 0 {
		return res
	}
	meta := item.Metadata
	license := strings.TrimSuffix(strings.TrimPrefix(strings.TrimPrefix(meta.License, "https://"), "http://"), "/")
	if license != "creativecommons.org/publicdomain/mark/1.0" || !strings.EqualFold(meta.Creator, "NASA") {
		return res
	}
	nasaAudio := false
	for _, collection := range meta.Collection {
		nasaAudio = nasaAudio || collection == "nasaaudiocollection"
	}
	if !nasaAudio {
		return res
	}
	res.Title = display(meta.Title, 512)
	res.Creator = display(meta.Creator, 160)
	seen := make(map[string]bool)
	for _, f := range item.Files {
		size, err := strconv.ParseInt(f.Size, 10, 64)
		if err != nil || size <= 0 || !archiveFileName.MatchString(f.Name) ||
			!strings.EqualFold(path.Ext(f.Name), ".mp3") || f.Format != "VBR MP3" && f.Format != "MP3" ||
			!archivePublicFlag(f.Private) || seen[f.Name] {
			continue
		}
		seen[f.Name] = true
		duration, _ := strconv.ParseFloat(f.Duration, 64)
		if file {
			if f.Name != name {
				continue
			}
			download := (&url.URL{Scheme: "https", Host: "archive.org", Path: "/download/"+id+"/"+f.Name}).String()
			identity := sha256.Sum256([]byte(id + "/" + f.Name))
			info := extractorInfo{ID: hex.EncodeToString(identity[:]), Title: strings.TrimSuffix(f.Name, path.Ext(f.Name)), Artist: meta.Creator, Duration: duration,
				Formats: []extractorFormat{{ID: "original", URL: download, Extension: "mp3", Protocol: "https", Vcodec: "none", Acodec: "mp3", Filesize: size}}}
			return r.fromInfo(ctx, res, info, false)
		}
		res.CollectionCount++
		if len(res.Items) >= 1000 {
			res.CollectionTruncated = true
			continue
		}
		detail := (&url.URL{Scheme:"https", Host:"archive.org", Path:"/details/"+id+"/"+f.Name}).String()
		res.Items = append(res.Items, Item{ID:f.Name, URL:detail, Title:display(f.Name, 512), Creator:res.Creator, DurationSeconds:scalar(duration)})
	}
	if len(res.Items) != 0 {
		res.Status = StatusMetadata
		res.Message = "Choose the public-domain files to review."
		res.CanResolveCollection = true
		res.EnumeratedCount = len(res.Items)
	}
	return res
}

func archivePublicFlag(raw json.RawMessage) bool {
	switch string(raw) {
	case "", "null", "false", "\"false\"", "0", "\"0\"":
		return true
	}
	return false
}
