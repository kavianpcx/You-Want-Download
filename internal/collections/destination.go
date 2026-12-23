package collections

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

// DestinationReadiness is a non-mutating check of an automation target. It is
// advisory: permissions, capacity, mounted drives and ACLs can change before
// a future download. No directories or probe files are ever created here.
type DestinationReadiness struct {
	Path   string `json:"path"`
	Exists bool   `json:"exists"`
	Parent string `json:"parent"`
}

func InspectDestination(path string) (DestinationReadiness, error) {
	if !validDestination(path) {
		return DestinationReadiness{}, errors.New("rule destination must be an absolute folder")
	}
	clean := filepath.Clean(path)
	for candidate := clean; ; candidate = filepath.Dir(candidate) {
		info, err := os.Stat(candidate)
		if err == nil {
			if !info.IsDir() {
				return DestinationReadiness{}, fmt.Errorf("destination or ancestor is not a folder: %s", candidate)
			}
			if err = destinationWritable(candidate); err != nil {
				return DestinationReadiness{}, fmt.Errorf("cannot write to the destination or its existing ancestor: %w", err)
			}
			return DestinationReadiness{Path: clean, Exists: candidate == clean, Parent: candidate}, nil
		}
		if !os.IsNotExist(err) {
			return DestinationReadiness{}, fmt.Errorf("cannot inspect destination: %w", err)
		}
		if filepath.Dir(candidate) == candidate {
			return DestinationReadiness{}, errors.New("destination has no accessible existing folder")
		}
	}
}
