//go:build !windows

package browserhandoff

import "os"

func lockPrefixParents(string) (func(), error)         { return nil, errPrefixUnsupported }
func openStableBrowserPrefix(string) (*os.File, error) { return nil, errPrefixUnsupported }
