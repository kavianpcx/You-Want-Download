package main

// OpenFile is invoked only by the user's explicit Open action. The existing
// desktop target validator rejects missing, partial, substituted-size, device
// or out-of-job paths; no renderer-provided path is ever passed to the OS.
func (a *App) OpenFile(id string) error {
	path, err := a.completedFileForDesktop(id)
	if err != nil {
		return err
	}
	return openPlatformCompletedFile(path)
}
