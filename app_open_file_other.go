//go:build !windows

package main

import (
	"os/exec"
	"runtime"
)

func openPlatformCompletedFile(path string) error {
	command := "xdg-open"
	if runtime.GOOS == "darwin" {
		command = "open"
	}
	// Absolute path, structured args; no shell evaluation.
	cmd := exec.Command(command, path)
	if err := cmd.Start(); err != nil {
		return err
	}
	go func() { _ = cmd.Wait() }()
	return nil
}
