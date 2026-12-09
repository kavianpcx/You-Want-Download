package browsersetup

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"

	"golang.org/x/sys/windows/registry"
)

const rootKey = `Software\`

type chromium struct {
	Browser
	family, exe, page string
}

var supported = []chromium{
	{Browser{"chrome", "Google Chrome"}, `Google\Chrome`, "chrome.exe", "chrome://extensions/"},
	{Browser{"edge", "Microsoft Edge"}, `Microsoft\Edge`, "msedge.exe", "edge://extensions/"},
}

func browserPath(b chromium) string {
	// Only launch executables at the browsers' known installation locations.
	for _, base := range []string{os.Getenv("ProgramW6432"), os.Getenv("ProgramFiles"), os.Getenv("ProgramFiles(x86)"), os.Getenv("LOCALAPPDATA")} {
		if !filepath.IsAbs(base) {
			continue
		}
		path := filepath.Join(base, b.family, "Application", b.exe)
		if st, err := os.Stat(path); err == nil && st.Mode().IsRegular() {
			return path
		}
	}
	return ""
}
func Browsers() []Browser {
	result := make([]Browser, 0, len(supported))
	for _, b := range supported {
		if browserPath(b) != "" {
			result = append(result, b.Browser)
		}
	}
	return result
}
func Locate(id string) (path, page string, err error) {
	for _, b := range supported {
		if b.ID == id {
			path = browserPath(b)
			if path == "" {
				return "", "", errors.New("selected browser is not installed in a standard location")
			}
			return path, b.page, nil
		}
	}
	return "", "", errors.New("unsupported browser")
}
func Register(id, manifest string) error {
	if !filepath.IsAbs(manifest) {
		return errors.New("invalid native messaging manifest")
	}
	for _, b := range supported {
		if b.ID != id {
			continue
		}
		key, _, err := registry.CreateKey(registry.CURRENT_USER, rootKey+b.family+`\NativeMessagingHosts\`+HostName, registry.SET_VALUE)
		if err != nil {
			return err
		}
		defer key.Close()
		return key.SetStringValue("", manifest)
	}
	return errors.New("unsupported browser")
}
func Open(path, page string) bool {
	cmd := exec.Command(path, page)
	if cmd.Start() != nil {
		return false
	}
	_ = cmd.Process.Release()
	return true
}
