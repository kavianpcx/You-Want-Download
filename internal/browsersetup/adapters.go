package browsersetup

import "errors"

type adapter struct {
	Browser
	// paths are fixed paths relative to supported installation roots. Launch
	// never uses a registry command line or supplies extension policy switches.
	paths   []string
	hostKey string
}

func chromium(id, name, channel, page, hostKey, mode string, paths ...string) adapter {
	return adapter{Browser: Browser{ID: id, Name: name, Engine: "chromium", Channel: channel, SetupURL: page, InstallMode: mode}, paths: paths, hostKey: hostKey}
}

func gecko(id, name, channel string, paths ...string) adapter {
	return adapter{Browser: Browser{ID: id, Name: name, Engine: "gecko", Channel: channel, SetupURL: "about:addons", InstallMode: SignedXPIUnavailable}, paths: paths}
}

const (
	chromePage = "chrome://extensions/"
	edgePage   = "edge://extensions/"
	bravePage  = "brave://extensions/"
)

// Detected does not mean compatible. A derivative with no validated native
// host lookup is detection-only rather than an invented installation flow.
var supported = []adapter{
	chromium("chrome", "Google Chrome", "", chromePage, `Google\Chrome`, GuidedLocal, `Google\Chrome\Application\chrome.exe`),
	chromium("edge", "Microsoft Edge", "", edgePage, `Microsoft\Edge`, GuidedLocal, `Microsoft\Edge\Application\msedge.exe`),
	chromium("brave", "Brave", "", bravePage, `BraveSoftware\Brave-Browser`, GuidedLocal, `BraveSoftware\Brave-Browser\Application\brave.exe`),
	chromium("vivaldi", "Vivaldi", "", "vivaldi://extensions/", `Vivaldi`, GuidedLocal, `Vivaldi\Application\vivaldi.exe`),
	chromium("chromium", "Chromium", "", chromePage, `Chromium`, GuidedLocal, `Chromium\Application\chrome.exe`),
	chromium("chrome-beta", "Google Chrome Beta", "Beta", chromePage, `Google\Chrome`, GuidedLocal, `Google\Chrome Beta\Application\chrome.exe`),
	chromium("chrome-dev", "Google Chrome Dev", "Dev", chromePage, `Google\Chrome`, GuidedLocal, `Google\Chrome Dev\Application\chrome.exe`),
	chromium("chrome-canary", "Google Chrome Canary", "Canary", chromePage, `Google\Chrome`, GuidedLocal, `Google\Chrome SxS\Application\chrome.exe`),
	chromium("edge-beta", "Microsoft Edge Beta", "Beta", edgePage, `Microsoft\Edge`, GuidedLocal, `Microsoft\Edge Beta\Application\msedge.exe`),
	chromium("edge-dev", "Microsoft Edge Dev", "Dev", edgePage, `Microsoft\Edge`, GuidedLocal, `Microsoft\Edge Dev\Application\msedge.exe`),
	chromium("edge-canary", "Microsoft Edge Canary", "Canary", edgePage, `Microsoft\Edge`, GuidedLocal, `Microsoft\Edge SxS\Application\msedge.exe`),
	chromium("brave-beta", "Brave Beta", "Beta", bravePage, "", DetectionOnly, `BraveSoftware\Brave-Browser-Beta\Application\brave.exe`),
	chromium("brave-nightly", "Brave Nightly", "Nightly", bravePage, "", DetectionOnly, `BraveSoftware\Brave-Browser-Nightly\Application\brave.exe`),
	chromium("vivaldi-snapshot", "Vivaldi Snapshot", "Snapshot", "vivaldi://extensions/", "", DetectionOnly, `Vivaldi Snapshot\Application\vivaldi.exe`),
	chromium("opera", "Opera", "", "opera:extensions", "", DetectionOnly, `Opera\launcher.exe`, `Programs\Opera\launcher.exe`, `Programs\Opera\opera.exe`),
	chromium("opera-gx", "Opera GX", "", "opera:extensions", "", DetectionOnly, `Opera GX\launcher.exe`, `Programs\Opera GX\launcher.exe`, `Programs\Opera GX\opera.exe`),
	chromium("yandex", "Yandex Browser", "", "browser://extensions/", "", DetectionOnly, `Yandex\YandexBrowser\Application\browser.exe`),
	chromium("thorium", "Thorium", "", chromePage, "", DetectionOnly, `Thorium\Application\thorium.exe`, `Thorium\thorium.exe`),
	chromium("ungoogled-chromium", "ungoogled-chromium", "", chromePage, "", DetectionOnly, `ungoogled-chromium\chrome.exe`, `ungoogled-chromium\Application\chrome.exe`),
	chromium("epic", "Epic Privacy Browser", "", chromePage, "", DetectionOnly, `Epic Privacy Browser\Application\epic.exe`, `Epic Privacy Browser\Application\chrome.exe`),
	chromium("arc", "Arc", "", "", "", DetectionOnly, `Arc\Application\Arc.exe`, `The Browser Company\Arc\Arc.exe`),
	adapter{Browser: Browser{ID: "tor", Name: "Tor Browser", Engine: "gecko", InstallMode: DetectionOnly}, paths: []string{`Tor Browser\Browser\firefox.exe`, `Programs\Tor Browser\Browser\firefox.exe`}},
	gecko("firefox", "Mozilla Firefox", "", `Mozilla Firefox\firefox.exe`, `Programs\Mozilla Firefox\firefox.exe`),
	gecko("firefox-esr", "Mozilla Firefox ESR", "ESR", `Mozilla Firefox ESR\firefox.exe`),
	gecko("firefox-developer", "Firefox Developer Edition", "Developer Edition", `Firefox Developer Edition\firefox.exe`),
	gecko("firefox-nightly", "Firefox Nightly", "Nightly", `Firefox Nightly\firefox.exe`),
	gecko("waterfox", "Waterfox", "", `Waterfox\waterfox.exe`, `Programs\Waterfox\waterfox.exe`),
	gecko("librewolf", "LibreWolf", "", `LibreWolf\librewolf.exe`, `Programs\LibreWolf\librewolf.exe`),
	gecko("floorp", "Floorp", "", `Floorp\floorp.exe`, `Programs\Floorp\floorp.exe`),
	gecko("zen", "Zen Browser", "", `Zen Browser\zen.exe`, `Programs\Zen Browser\zen.exe`, `Programs\Zen Browser\zen-bin.exe`),
}

func findAdapter(id string) (adapter, bool) {
	for _, a := range supported {
		if a.ID == id {
			return a, true
		}
	}
	return adapter{}, false
}

func Info(id string) (Browser, bool) {
	if id == ManualBrowserID {
		return ManualChoice, true
	}
	a, ok := findAdapter(id)
	return a.Browser, ok
}

// ExtensionsPage returns a browser-specific, app-owned management URL.
func ExtensionsPage(id string) (string, error) {
	if a, ok := findAdapter(id); ok && a.SetupURL != "" {
		return a.SetupURL, nil
	}
	return "", errors.New("unsupported browser")
}

// catalogWithDetected keeps recognized browsers discoverable without
// granting any capability or marking an unobserved installation as present.
func catalogWithDetected(detected []Browser) []Browser {
	choices := make([]Browser, 0, len(supported))
	seen := make(map[string]bool, len(detected))
	for _, b := range detected {
		choices = append(choices, b)
		seen[b.ID] = true
	}
	for _, a := range supported {
		if !seen[a.ID] {
			choices = append(choices, a.Browser)
		}
	}
	return choices
}
