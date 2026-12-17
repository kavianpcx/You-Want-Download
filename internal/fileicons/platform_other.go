//go:build !windows

package fileicons

import "image"

func associatedIcon(string, int) image.Image { return nil }
