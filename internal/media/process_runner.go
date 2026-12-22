package media

import "os/exec"

func runConfigured(cmd *exec.Cmd) error {
	cleanup, e := startConfigured(cmd)
	if e != nil {
		return e
	}
	defer cleanup()
	return cmd.Wait()
}
