package startup

import (
	"errors"
	"strings"
)

// LaunchArgument marks the ordinary minimized launch chosen by the user.
// The process is never hidden from Windows or from its own taskbar button.
const LaunchArgument = "--windows-sign-in"

func SignInLaunch(args []string) bool {
	return Supported() && len(args) == 1 && args[0] == LaunchArgument
}

const valueName = "KavianPCX.YouWantDownload"
const commandSuffix = `" ` + LaunchArgument

var errInvalidLocation = errors.New("move the app to a local folder before enabling Windows sign-in")

// commandFor writes a single quoted, absolute local Windows program path.
// Never append extra arguments, variables or a shell invocation.
func commandFor(path string) (string, error) {
	if len(path) < 8 || path[1:3] != `:\` ||
		!strings.ContainsRune("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", rune(path[0])) ||
		!strings.HasSuffix(strings.ToLower(path), ".exe") ||
		strings.ContainsAny(path[3:], "\x00\r\n\t\"%:/") {
		return "", errInvalidLocation
	}
	command := `"` + path + commandSuffix
	// The Run key supports command lines up to 260 characters.
	if len(command) > 260 {
		return "", errInvalidLocation
	}
	return command, nil
}

func ownedPath(command string) (string, bool) {
	if !strings.HasPrefix(command, `"`) || !strings.HasSuffix(command, commandSuffix) {
		return "", false
	}
	path := strings.TrimSuffix(strings.TrimPrefix(command, `"`), commandSuffix)
	want, err := commandFor(path)
	return path, err == nil && want == command
}
