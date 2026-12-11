// ywd-browser-host forwards only explicitly selected browser links to desktop review.
package main

import (
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/startup"
)

const name = "com.you_want_download.browser"
const origin = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"

type request struct {
	Links []string `json:"links"`
}
type response struct {
	OK bool `json:"ok"`
}

func receive(input io.Reader, destination func([]string) error) error {
	var size uint32
	if err := binary.Read(input, binary.LittleEndian, &size); err != nil {
		return err
	}
	if size == 0 || size > browserinbox.MaxBytes {
		return errors.New("invalid message size")
	}
	data := make([]byte, size)
	if _, err := io.ReadFull(input, data); err != nil {
		return err
	}
	var req request
	if err := json.Unmarshal(data, &req); err != nil {
		return err
	}
	return destination(req.Links)
}

func reply(w io.Writer, ok bool) error {
	data, err := json.Marshal(response{ok})
	if err != nil {
		return err
	}
	if err := binary.Write(w, binary.LittleEndian, uint32(len(data))); err != nil {
		return err
	}
	_, err = w.Write(data)
	return err
}

func main() {
	if (len(os.Args) == 2 || len(os.Args) == 3) && os.Args[1] == "--manifest" {
		exe, err := os.Executable()
		if err != nil {
			os.Exit(1)
		}
		exe, err = filepath.Abs(exe)
		if err != nil {
			os.Exit(1)
		}
		manifest := map[string]any{
			"name": name, "description": "Optional You Want Download browser handoff",
			"path": exe, "type": "stdio", "allowed_origins": []string{origin},
		}
		data, err := json.Marshal(manifest)
		if err != nil {
			os.Exit(1)
		}
		data = append(data, '\n')
		if len(os.Args) == 3 {
			if err := os.WriteFile(os.Args[2], data, 0600); err != nil {
				os.Exit(1)
			}
		} else if _, err := os.Stdout.Write(data); err != nil {
			os.Exit(1)
		}
		return
	}
	if len(os.Args) < 2 || os.Args[1] != origin {
		os.Exit(1)
	}
	ok := receive(os.Stdin, browserinbox.Put) == nil
	if ok {
		startup.NotifyRunningWindow()
	}
	if reply(os.Stdout, ok) != nil {
		os.Exit(1)
	}
}
