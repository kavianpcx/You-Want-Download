//go:build ignore

// This loopback-only QA fixture models an explicit native review acceptance
// using the real inbox and download engine. It is not a desktop executable.
package main

import (
	"fmt"
	"net"
	"net/url"
	"os"
	"path/filepath"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func main() {
	if len(os.Args) != 4 {
		panic("usage: commit_review <isolated-directory> <loopback-address> <sha256>")
	}
	root, address, hash := os.Args[1], os.Args[2], os.Args[3]
	host, _, err := net.SplitHostPort(address)
	if err != nil || net.ParseIP(host) == nil || !net.ParseIP(host).IsLoopback() {
		panic("non-loopback test address")
	}
	links, err := browserinbox.Take()
	if err != nil || len(links) != 1 || links[0] != "http://downloads.ywd-fixture.example/eligible.zip" {
		panic("unexpected native review packet")
	}
	if more, err := browserinbox.Take(); err != nil || len(more) != 0 {
		panic("multiple native review packets")
	}
	// The browser uses its own isolated host resolver. Route the Go engine's
	// same file path to that exact server explicitly instead of changing DNS.
	targetURL := (&url.URL{Scheme: "http", Host: address, Path: "/eligible.zip"}).String()
	dst := filepath.Join(root, "completed")
	engine := downloader.New(filepath.Join(root, "state.json"), dst)
	if err := engine.Init(); err != nil {
		panic(err)
	}
	defer engine.Close()
	cfg := engine.Snapshot().Settings
	cfg.Segments = 1
	cfg.SegmentsAuto = false
	if err := engine.UpdateSettings(cfg); err != nil {
		panic(err)
	}
	id, err := engine.Add(downloader.AddRequest{URL: targetURL, Directory: dst, FileName: "eligible.zip", SHA256: hash})
	if err != nil {
		panic(err)
	}
	for deadline := time.Now().Add(20 * time.Second); time.Now().Before(deadline); {
		rows := engine.Snapshot().Items
		if len(rows) != 1 || rows[0].ID != id {
			panic("not exactly one desktop job")
		}
		switch rows[0].Status {
		case "completed":
			if !rows[0].Verified {
				panic("desktop hash not verified")
			}
			fmt.Printf("%s\n", rows[0].Target)
			return
		case "error":
			panic(rows[0].Error)
		}
		time.Sleep(45 * time.Millisecond)
	}
	panic("commit deadline")
}
