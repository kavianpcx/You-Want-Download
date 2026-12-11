//go:build !windows

package fileicons

import "image"

func associatedIcon(string) image.Image { return nil }
