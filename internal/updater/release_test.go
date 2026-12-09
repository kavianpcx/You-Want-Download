package updater

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

type roundTripFunc func(*http.Request) (*http.Response, error)

func (fn roundTripFunc) RoundTrip(req *http.Request) (*http.Response, error) { return fn(req) }
func fixture(body string) (release, asset) {
	a := asset{Name: "You-Want-Download-0.4.4-Portable.exe", Digest: fmt.Sprintf("sha256:%x", sha256.Sum256([]byte(body))), Size: int64(len(body)), State: "uploaded"}
	a.URL = releaseURL + "/download/v0.4.4/" + a.Name
	return release{Tag: "v0.4.4", Assets: []asset{a}}, a
}
func response(r *http.Request, status int, body string) *http.Response {
	return &http.Response{StatusCode: status, Body: io.NopCloser(strings.NewReader(body)), ContentLength: int64(len(body)), Header: make(http.Header), Request: r}
}
func TestRejectMismatchedMetadata(t *testing.T) {
	for name, change := range map[string]func(*release){
		"other repo":     func(r *release) { r.Assets[0].URL = strings.Replace(r.Assets[0].URL, "kavianpcx", "not-kavian", 1) },
		"http":           func(r *release) { r.Assets[0].URL = strings.Replace(r.Assets[0].URL, "https", "http", 1) },
		"query":          func(r *release) { r.Assets[0].URL += "?other-path" },
		"duplicate":      func(r *release) { r.Assets = append(r.Assets, r.Assets[0]) },
		"not stable":     func(r *release) { r.Tag = "v0.4.4-beta" },
		"draft":          func(r *release) { r.Draft = true },
		"missing digest": func(r *release) { r.Assets[0].Digest = "" },
		"oversized":      func(r *release) { r.Assets[0].Size = maxPackage + 1 },
		"not uploaded":   func(r *release) { r.Assets[0].State = "new" },
		"wrong name":     func(r *release) { r.Assets[0].Name = "../elsewhere.exe" },
	} {
		t.Run(name, func(t *testing.T) {
			r, _ := fixture("known official bytes")
			change(&r)
			if _, err := r.packageFor(Portable); err == nil {
				t.Fatal("untrusted metadata was accepted")
			}
		})
	}
	r, a := fixture("known official bytes")
	if got, err := r.packageFor(Portable); err != nil || got != a {
		t.Fatal(got, err)
	}
	if _, err := r.packageFor(Setup); err == nil {
		t.Fatal("portable asset accepted for setup")
	}
	if !newer("v0.4.10", "0.4.9") || newer("v0.4.4", "0.4.4") || newer("v1.0.0-rc", "0.4.4") || newer("v0.4.04", "0.4.3") {
		t.Fatal("incorrect stable version handling")
	}
}

func TestDownloadTamperingNeverReachesInstalledFile(t *testing.T) {
	const good = "known official bytes"
	_, a := fixture(good)
	for name, body := range map[string]string{"same length corruption": "Known official bytes", "truncated": "short", "extra bytes": good + "!"} {
		t.Run(name, func(t *testing.T) {
			dir := t.TempDir()
			old := filepath.Join(dir, "running.exe")
			if err := os.WriteFile(old, []byte("original"), 0600); err != nil {
				t.Fatal(err)
			}
			client := downloadClient()
			client.Transport = roundTripFunc(func(r *http.Request) (*http.Response, error) {
				resp := response(r, 200, body)
				resp.ContentLength = -1
				return resp, nil
			})
			if _, err := download(context.Background(), client, dir, a, nil); err == nil {
				t.Fatal("accepted corrupted download")
			}
			if _, err := os.Stat(filepath.Join(dir, a.Name)); !os.IsNotExist(err) {
				t.Fatalf("left potentially executable corrupt bytes: %v", err)
			}
			actual, err := os.ReadFile(old)
			if err != nil || string(actual) != "original" {
				t.Fatalf("changed running file: %q, %v", actual, err)
			}
		})
	}
}

func TestAPIAndAssetRedirectPolicy(t *testing.T) {
	const good = "known official bytes"
	r, a := fixture(good)
	api := apiClient()
	api.Transport = roundTripFunc(func(req *http.Request) (*http.Response, error) {
		if req.URL.String() != apiURL || req.Method != http.MethodGet {
			t.Fatal(req)
		}
		data, _ := json.Marshal(r)
		return response(req, 200, string(data)), nil
	})
	if got, err := latest(context.Background(), api); err != nil || got.Tag != r.Tag {
		t.Fatal(got, err)
	}
	for _, redirect := range []string{"https://release-assets.githubusercontent.com/immutable-fixture", "https://release-assets.githubusercontent.com.evil.example/file", "https://github.com/other/repo/releases/file", "http://release-assets.githubusercontent.com/file", "https://release-assets.githubusercontent.com:443/file", "https://user@release-assets.githubusercontent.com/file"} {
		t.Run(redirect, func(t *testing.T) {
			client := downloadClient()
			client.Transport = roundTripFunc(func(req *http.Request) (*http.Response, error) {
				if req.URL.String() == a.URL {
					resp := response(req, 302, "")
					resp.Header.Set("Location", redirect)
					return resp, nil
				}
				return response(req, 200, good), nil
			})
			dst, err := download(context.Background(), client, t.TempDir(), a, nil)
			if strings.Contains(redirect, "immutable-fixture") {
				if err != nil {
					t.Fatal(err)
				}
				got, _ := os.ReadFile(dst)
				if string(got) != good {
					t.Fatalf("invalid staged contents %q", got)
				}
			} else if err == nil {
				t.Fatal("accepted untrusted redirect")
			}
		})
	}
}

func TestUpdateProgressTracksStagedBytesWithoutContentLength(t *testing.T) {
	const payload = "authenticated fixture payload"
	_, a := fixture(payload)
	client := downloadClient()
	client.Transport = roundTripFunc(func(r *http.Request) (*http.Response, error) {
		resp := response(r, http.StatusOK, payload)
		resp.ContentLength = -1
		resp.Body = io.NopCloser(io.MultiReader(strings.NewReader(payload[:7]), strings.NewReader(payload[7:])))
		return resp, nil
	})
	dir := t.TempDir()
	var got []Progress
	path, err := download(context.Background(), client, dir, a, func(progress Progress) {
		onDisk, err := os.Stat(filepath.Join(dir, a.Name))
		if err != nil || onDisk.Size() != progress.Downloaded {
			t.Fatalf("event not based on staged bytes: %+v, %v, %v", progress, onDisk, err)
		}
		got = append(got, progress)
	})
	if err != nil || path == "" {
		t.Fatalf("failed to stage fixture: %v", err)
	}
	want := []Progress{{Phase: "downloading", Total: a.Size}, {Phase: "downloading", Downloaded: 7, Total: a.Size},
		{Phase: "downloading", Downloaded: a.Size, Total: a.Size}, {Phase: "verifying", Downloaded: a.Size, Total: a.Size}}
	if len(got) != len(want) {
		t.Fatalf("incorrect progression: %+v", got)
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("event %d = %+v, want %+v", i, got[i], want[i])
		}
	}
}
