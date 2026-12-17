//go:build !windows

package main

const windowsFilePropertiesSupported = false

func showPlatformFileProperties(path string) error { return errFilePropertiesUnavailable }
