// ywd-browser-host handles explicitly selected browser links or a no-op connection check.
package main

import (
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

const name = "com.you_want_download.browser"
const origin = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"

type request struct {
	Links []string `json:"links"`
	Check string   `json:"check"`
}
type response struct {
	OK    bool   `json:"ok"`
	Check string `json:"check,omitempty"`
}

func receive(input io.Reader, destination func([]string) error) (response, error) {
	var size uint32
	if err := binary.Read(input, binary.LittleEndian, &size); err != nil {
		return response{}, err
	}
	if size == 0 || size > browserinbox.MaxBytes {
		return response{}, errors.New("invalid message size")
	}
	data := make([]byte, size)
	if _, err := io.ReadFull(input, data); err != nil {
		return response{}, err
	}
	var req request
	if err := json.Unmarshal(data, &req); err != nil {
		return response{}, err
	}
	if req.Check != "" {
		if req.Check != "native-host-v1" || req.Links != nil {
			return response{}, errors.New("invalid connection check")
		}
		return response{OK: true, Check: req.Check}, nil
	}
	err := destination(req.Links)
	return response{OK: err == nil}, err
}

func reply(w io.Writer, result response) error {
	data, err := json.Marshal(result)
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
	result, _ := receive(os.Stdin, browserinbox.Put)
	if reply(os.Stdout, result) != nil {
		os.Exit(1)
	}
}
