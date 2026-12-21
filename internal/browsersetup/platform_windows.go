package browsersetup

import (
	"encoding/binary"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"unsafe"

	"golang.org/x/sys/windows"

	"golang.org/x/sys/windows/registry"
)

const programRoot = `Software\`
const startMenuInternet = `Software\Clients\StartMenuInternet`
const appPaths = `Software\Microsoft\Windows\CurrentVersion\App Paths\`

func localWindowsPath(path string) bool {
	volume := filepath.VolumeName(path)
	return filepath.IsAbs(path) && len(volume) == 2 && volume[1] == ':' && !strings.Contains(path[2:], ":")
}

// Preflight the local DOS and PE headers without executing code or loading
// executable resources. Neither App Paths nor a Registered Applications
// launch command is treated as executable input.
func regularBrowserBinary(path string) bool {
	if !localWindowsPath(path) {
		return false
	}
	physical, err := filepath.EvalSymlinks(path)
	if err != nil || !strings.EqualFold(filepath.Clean(path), physical) {
		return false
	}
	st, err := os.Lstat(path)
	if err != nil || !st.Mode().IsRegular() || st.Size() < 88 {
		return false
	}
	file, err := os.Open(path)
	if err != nil {
		return false
	}
	defer file.Close()
	var dos [64]byte
	if n, err := file.ReadAt(dos[:], 0); err != nil || n != len(dos) || string(dos[:2]) != "MZ" {
		return false
	}
	offset := int64(binary.LittleEndian.Uint32(dos[60:]))
	if offset < 64 || offset > st.Size()-24 {
		return false
	}
	var pe [24]byte
	if _, err := file.ReadAt(pe[:], offset); err != nil || string(pe[:4]) != "PE\x00\x00" {
		return false
	}
	flags := binary.LittleEndian.Uint16(pe[22:])
	return flags&0x0002 != 0 && flags&0x2000 == 0 // executable image, not DLL
}

func registryText(hive registry.Key, view uint32, path string) string {
	key, err := registry.OpenKey(hive, path, registry.QUERY_VALUE|view)
	if err != nil {
		return ""
	}
	defer key.Close()
	value, typ, err := key.GetStringValue("")
	if err != nil || len(value) > 4096 {
		return ""
	}
	if typ == registry.EXPAND_SZ {
		value, err = registry.ExpandString(value)
		if err != nil {
			return ""
		}
	}
	return value
}

func executableFromRegisteredCommand(input string) string {
	input = strings.TrimSpace(input)
	if input == "" {
		return ""
	}
	// Windows registrations sometimes use a quoted command plus arguments and
	// sometimes a bare path. Keep only the executable path, never arguments.
	if input[0] == '"' {
		if end := strings.IndexByte(input[1:], '"'); end >= 0 {
			return input[1 : 1+end]
		}
		return ""
	}
	for i := 0; i+4 <= len(input); i++ {
		if strings.EqualFold(input[i:i+4], ".exe") && (i+4 == len(input) || input[i+4] == ' ' || input[i+4] == '\t') {
			return input[:i+4]
		}
	}
	return ""
}

func registeredPaths(exes map[string]bool) []string {
	var result []string
	for _, hive := range []registry.Key{registry.CURRENT_USER, registry.LOCAL_MACHINE} {
		for _, view := range []uint32{registry.WOW64_64KEY, registry.WOW64_32KEY} {
			for exe := range exes {
				result = append(result, executableFromRegisteredCommand(registryText(hive, view, appPaths+exe)))
			}
			key, err := registry.OpenKey(hive, startMenuInternet, registry.ENUMERATE_SUB_KEYS|view)
			if err != nil {
				continue
			}
			clients, _ := key.ReadSubKeyNames(64)
			key.Close()
			for _, client := range clients {
				result = append(result, executableFromRegisteredCommand(registryText(hive, view, startMenuInternet+`\`+client+`\shell\open\command`)))
			}
		}
	}
	return result
}

func matchesBrowserLocation(path string, b adapter) bool {
	if !localWindowsPath(path) {
		return false
	}
	clean := strings.ToLower(filepath.Clean(path))
	for _, rel := range b.paths {
		if strings.HasSuffix(clean, `\`+strings.ToLower(rel)) {
			return true
		}
	}
	return false
}

func standardBrowserPath(b adapter) string {
	for _, base := range []string{os.Getenv("ProgramW6432"), os.Getenv("ProgramFiles"), os.Getenv("ProgramFiles(x86)"), os.Getenv("LOCALAPPDATA")} {
		if !localWindowsPath(base) {
			continue
		}
		for _, rel := range b.paths {
			if path := filepath.Join(base, rel); regularBrowserBinary(path) {
				return path
			}
		}
	}
	return ""
}

// A registry entry is data, not an endorsement of its publisher. For an
// otherwise recognized path outside the standard roots, require the Windows
// trust provider to validate the image without dialogs or network retrieval.
func trustedRegisteredBinary(path string) bool {
	name, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return false
	}
	file := windows.WinTrustFileInfo{Size: uint32(unsafe.Sizeof(windows.WinTrustFileInfo{})), FilePath: name}
	check := windows.WinTrustData{
		Size:                            uint32(unsafe.Sizeof(windows.WinTrustData{})),
		UIChoice:                        windows.WTD_UI_NONE,
		RevocationChecks:                windows.WTD_REVOKE_WHOLECHAIN,
		UnionChoice:                     windows.WTD_CHOICE_FILE,
		StateAction:                     windows.WTD_STATEACTION_VERIFY,
		FileOrCatalogOrBlobOrSgnrOrCert: unsafe.Pointer(&file),
		ProvFlags:                       windows.WTD_CACHE_ONLY_URL_RETRIEVAL | windows.WTD_REVOCATION_CHECK_CHAIN_EXCLUDE_ROOT | windows.WTD_DISABLE_MD2_MD4,
		UIContext:                       windows.WTD_UICONTEXT_EXECUTE,
	}
	err = windows.WinVerifyTrustEx(windows.InvalidHWND, &windows.WINTRUST_ACTION_GENERIC_VERIFY_V2, &check)
	check.StateAction = windows.WTD_STATEACTION_CLOSE
	_ = windows.WinVerifyTrustEx(windows.InvalidHWND, &windows.WINTRUST_ACTION_GENERIC_VERIFY_V2, &check)
	return err == nil
}

func registeredBrowserPath(b adapter, paths []string) string {
	for _, path := range paths {
		if matchesBrowserLocation(path, b) && regularBrowserBinary(path) && trustedRegisteredBinary(path) {
			return path
		}
	}
	return ""
}

// defaultBrowserAdapter uses only fixed recognized HTTP association IDs.
// It never loads an executable or treats a user association as install proof.
func defaultBrowserAdapter() string {
	key, err := registry.OpenKey(registry.CURRENT_USER,
		`Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice`, registry.QUERY_VALUE)
	if err != nil {
		return ""
	}
	defer key.Close()
	id, _, err := key.GetStringValue("ProgId")
	if err != nil {
		return ""
	}
	switch strings.ToLower(id) {
	case "chromehtml":
		return "chrome"
	case "msedgehtm":
		return "edge"
	case "bravehtml":
		return "brave"
	case "vivaldihtm", "vivaldihtml":
		return "vivaldi"
	case "chromiumhtm", "chromiumhtml":
		return "chromium"
	default:
		return ""
	}
}

func Choices() []Browser {
	detected := Browsers()
	id := defaultBrowserAdapter()
	for i := range detected {
		detected[i].Preferred = id == detected[i].ID && detected[i].InstallMode == GuidedLocal
	}
	return catalogWithDetected(detected)
}

func Browsers() []Browser {
	exes := map[string]bool{}
	for _, b := range supported {
		for _, path := range b.paths {
			exes[filepath.Base(path)] = true
		}
	}
	registered := registeredPaths(exes)
	result := make([]Browser, 0, len(supported))
	for _, b := range supported {
		if standardBrowserPath(b) != "" || registeredBrowserPath(b, registered) != "" {
			status := b.Browser
			status.Installed = true
			result = append(result, status)
		}
	}
	return result
}

func Locate(id string) (path, page string, err error) {
	b, ok := findAdapter(id)
	if !ok {
		return "", "", errors.New("unsupported browser")
	}
	path = standardBrowserPath(b)
	if path == "" {
		exes := map[string]bool{}
		for _, rel := range b.paths {
			exes[filepath.Base(rel)] = true
		}
		path = registeredBrowserPath(b, registeredPaths(exes))
	}
	if path == "" {
		return "", "", errors.New("selected browser is not installed in a recognized location")
	}
	return path, b.SetupURL, nil
}

// IdentifyPortable inspects only the exact file selected in the native chooser.
// A portable executable is not started by this operation. Shared executable
// names (chrome.exe, launcher.exe) need an unambiguous known directory layout.
func IdentifyPortable(path string) (Browser, error) {
	if !regularBrowserBinary(path) {
		return Browser{}, errors.New("choose a local browser executable")
	}
	var candidates []adapter
	for _, b := range supported {
		if matchesBrowserLocation(path, b) {
			b.Installed = true
			return b.Browser, nil
		}
		for _, name := range b.paths {
			if strings.EqualFold(filepath.Base(name), filepath.Base(path)) {
				candidates = append(candidates, b)
				break
			}
		}
	}
	if len(candidates) == 1 {
		b := candidates[0].Browser
		b.Installed = true
		return b, nil
	}
	return Browser{}, errors.New("could not identify this portable browser; open it yourself and use the manual instructions")
}

func nativeRegistryKey(id string) string {
	if b, ok := findAdapter(id); ok && b.hostKey != "" && b.InstallMode == GuidedLocal {
		return programRoot + b.hostKey + `\NativeMessagingHosts\` + HostName
	}
	return ""
}

func Register(id, manifest string) error {
	path := nativeRegistryKey(id)
	if path == "" {
		return errors.New("native messaging is not configured for this browser")
	}
	if !localWindowsPath(manifest) {
		return errors.New("invalid native messaging manifest")
	}
	// Do not take over a manually configured registration that points outside
	// our owned manifest. This key is shared by profiles (and some channels).
	for _, view := range []uint32{registry.WOW64_32KEY, registry.WOW64_64KEY} {
		key, e := registry.OpenKey(registry.CURRENT_USER, path, registry.QUERY_VALUE|view)
		if e != nil {
			if errors.Is(e, registry.ErrNotExist) {
				continue
			}
			return e
		}
		value, typ, e := key.GetStringValue("")
		key.Close()
		if e != nil && !errors.Is(e, registry.ErrNotExist) {
			return e
		}
		if typ == registry.EXPAND_SZ {
			value, e = registry.ExpandString(value)
			if e != nil {
				return e
			}
		}
		if value != "" && (!localWindowsPath(value) || !strings.EqualFold(value, manifest)) {
			return errors.New("native messaging already points to a different manifest")
		}
	}
	key, _, err := registry.CreateKey(registry.CURRENT_USER, path, registry.SET_VALUE)
	if err != nil {
		return err
	}
	defer key.Close()
	return key.SetStringValue("", manifest)
}

func Registered(id, manifest string) bool {
	path := nativeRegistryKey(id)
	if path == "" || !localWindowsPath(manifest) {
		return false
	}
	for _, view := range []uint32{registry.WOW64_32KEY, registry.WOW64_64KEY} {
		value := registryText(registry.CURRENT_USER, view, path)
		if value != "" {
			return localWindowsPath(value) && strings.EqualFold(value, manifest)
		}
	}
	return false
}

// Open starts the selected executable directly, never the default URL
// handler. Desktop Chromium restricts privileged WebUI launch targets;
// the caller provides the exact management address and manual paste action.
func Open(path string) bool {
	return start(browserLaunchCommand(path))
}

func browserLaunchCommand(path string) *exec.Cmd {
	return exec.Command(path)
}

func start(cmd *exec.Cmd) bool {
	if cmd.Start() != nil {
		return false
	}
	_ = cmd.Process.Release()
	return true
}

func Reveal(directory string) bool {
	root := os.Getenv("SystemRoot")
	if !filepath.IsAbs(root) {
		return false
	}
	return start(exec.Command(filepath.Join(root, "explorer.exe"), directory))
}
