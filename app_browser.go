package main

import (
	"embed"
	"errors"
	"io/fs"
	"os"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
	"github.com/kavianpcx/You-Want-Download/internal/startup"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

// TakeBrowserLinks consumes a single optional browser handoff for review only.
func (a *App) TakeBrowserLinks() ([]string, error) {
	return takeBrowserReviewLinks()
}

// ShowBrowserReview is called only when a browser request opens its review UI.
// Polling an empty inbox does not change window focus or visibility.
func (a *App) ShowBrowserReview() {
	if a.ctx == nil {
		return
	}
	if wailsruntime.WindowIsMinimised(a.ctx) {
		wailsruntime.WindowUnminimise(a.ctx)
	}
	a.windowInTray.Store(false)
	wailsruntime.WindowShow(a.ctx)
}

func (a *App) OpenBrowserExtensionGuide() {
	wailsruntime.BrowserOpenURL(a.ctx, "https://github.com/kavianpcx/You-Want-Download/blob/main/docs/browser-extension.md")
}

//go:embed browser-extension/*.js browser-extension/*.css browser-extension/*.html browser-extension/*.png browser-extension/manifest.json browser-setup-payload/*
var browserSetupAssets embed.FS

// Refresh files only in the package the user previously prepared. Chromium
// still owns the installed extension and may need a one-time Reload.
func refreshPreparedBrowserExtension() {
	root, err := os.UserConfigDir()
	if err != nil {
		return
	}
	source, err := fs.Sub(browserSetupAssets, "browser-extension")
	if err != nil {
		return
	}
	if browsersetup.VerifyBundledChromiumIdentity(source) != nil {
		return
	}
	helper, _ := browserSetupAssets.ReadFile("browser-setup-payload/ywd-browser-host.exe")
	_, _ = browsersetup.RefreshPrepared(root, source, helper)
	if _, err := browsersetup.VerifyChromiumHost(root); err == nil {
		_ = startup.RecordBrowserLaunch(Version)
	}
}

func (a *App) BrowserSetupChoices() []browsersetup.Browser {
	return append(browsersetup.Choices(), browsersetup.ManualChoice)
}

func (a *App) PrepareBrowserExtension(browser string) (browsersetup.Prepared, error) {
	var result browsersetup.Prepared
	var exe, page string
	if browser != browsersetup.ManualBrowserID {
		info, ok := browsersetup.Info(browser)
		if !ok || info.InstallMode != browsersetup.GuidedLocal {
			return result, errors.New("extension setup is not available for the selected browser")
		}
		var err error
		exe, page, err = browsersetup.Locate(browser)
		if err != nil {
			return result, err
		}
	}
	root, err := os.UserConfigDir()
	if err != nil {
		return result, err
	}
	source, err := fs.Sub(browserSetupAssets, "browser-extension")
	if err != nil {
		return result, err
	}
	if err := browsersetup.VerifyBundledChromiumIdentity(source); err != nil {
		return result, err
	}
	version, err := browsersetup.PackageVersion(source)
	if err != nil {
		return result, err
	}
	var helper []byte
	if exe != "" {
		helper, _ = browserSetupAssets.ReadFile("browser-setup-payload/ywd-browser-host.exe")
	}
	directory, manifest, err := browsersetup.Prepare(root, source, helper)
	if err != nil {
		return result, err
	}
	result.Directory, result.Page, result.Version = directory, page, version
	if manifest != "" {
		result.NativeHandoff = browsersetup.Register(browser, manifest) == nil
		if result.NativeHandoff {
			_ = startup.RecordBrowserLaunch(Version)
		}
	}
	return result, nil
}

// InspectPortableBrowser uses a file picker, never a renderer-supplied path.
func (a *App) InspectPortableBrowser() (browsersetup.Browser, error) {
	if a.ctx == nil {
		return browsersetup.Browser{}, errors.New("browser selection is unavailable")
	}
	path, err := wailsruntime.OpenFileDialog(a.ctx, wailsruntime.OpenDialogOptions{
		Title:   "Select a portable browser",
		Filters: []wailsruntime.FileFilter{{DisplayName: "Browser executable", Pattern: "*.exe"}},
	})
	if err != nil {
		return browsersetup.Browser{}, err
	}
	if path == "" {
		return browsersetup.Browser{}, nil
	}
	return browsersetup.IdentifyPortable(path)
}

// BrowserSetupStatus reports only what the app has checked. A registration,
// even backed by an executable, says nothing about a particular browser profile.
func (a *App) BrowserSetupStatus(browser string) browsersetup.Status {
	info, ok := browsersetup.Info(browser)
	if !ok {
		return browsersetup.Status{State: "unsupported"}
	}
	if browser == browsersetup.ManualBrowserID {
		return browsersetup.Status{State: "manual-required"}
	}
	image, _, err := browsersetup.Locate(browser)
	if err != nil {
		return browsersetup.Status{State: "setup-required", Message: "Browser not found."}
	}
	switch info.InstallMode {
	case browsersetup.SignedXPIUnavailable:
		return browsersetup.Status{State: "unsupported", Message: "The signed Firefox extension is not available in this build."}
	case browsersetup.DetectionOnly:
		return browsersetup.Status{State: "unsupported", Message: "This browser was found, but native messaging setup has not been verified."}
	}
	root, err := os.UserConfigDir()
	if err != nil {
		return browsersetup.Status{State: "repair-required"}
	}
	manifest, err := browsersetup.VerifyChromiumHost(root)
	if err == nil && browsersetup.Registered(browser, manifest) {
		if browsersetup.HasRecentNativeConnection(root, browser, image) {
			return browsersetup.Status{Connected: true, Registered: true, State: "connected"}
		}
		return browsersetup.Status{Registered: true, State: "native-ready"}
	}
	if browsersetup.Registered(browser, browsersetup.HostManifestPath(root)) {
		return browsersetup.Status{State: "repair-required", Message: "Native host files are missing or invalid."}
	}
	return browsersetup.Status{State: "setup-required"}
}

// SetupBrowserExtension prepares bundled files and opens the selected browser
// for legitimate local installation without changing profiles or browser policy.
func (a *App) SetupBrowserExtension(browser string) (browsersetup.Prepared, error) {
	info, ok := browsersetup.Info(browser)
	if !ok {
		return browsersetup.Prepared{State: "unsupported"}, nil
	}
	if info.InstallMode == browsersetup.DetectionOnly || info.InstallMode == browsersetup.SignedXPIUnavailable {
		status := a.BrowserSetupStatus(browser)
		return browsersetup.Prepared{Page: info.SetupURL, State: status.State, Message: status.Message}, nil
	}
	result, err := a.PrepareBrowserExtension(browser)
	if err != nil {
		return result, err
	}
	result.State = "manual-required"
	if browser == browsersetup.ManualBrowserID {
		return result, nil
	}
	if !result.NativeHandoff {
		result.State = "repair-required"
		result.Message = "The extension files are ready, but the native host could not be registered."
		return result, nil
	}
	result.State = "native-ready"
	if a.ctx == nil || a.OpenBrowserForExtensionSetup(browser) != nil {
		result.Message = "Native host registered. Open the browser’s Extensions page to complete or verify setup."
		return result, nil
	}
	result.Opened = true
	return result, nil
}

func (a *App) CopyBrowserSetupPath(value string) error {
	// This method is confined to the fixed app-owned destination.
	root, err := os.UserConfigDir()
	if err != nil {
		return err
	}
	path, err := browsersetup.VerifyDirectory(root)
	if err != nil {
		return err
	}
	if value != path {
		return errors.New("invalid browser setup path")
	}
	return wailsruntime.ClipboardSetText(a.ctx, path)
}

// CopyBrowserExtensionsAddress copies only the management address of a
// supported browser, not arbitrary renderer-provided clipboard text.
func (a *App) CopyBrowserExtensionsAddress(browser string) error {
	page, err := browsersetup.ExtensionsPage(browser)
	if err != nil {
		return err
	}
	return wailsruntime.ClipboardSetText(a.ctx, page)
}

// OpenBrowserForExtensionSetup opens the selected browser and copies only
// its verified internal address. The user completes the privileged navigation
// in the browser's own omnibox; no settings, policies, or profiles are changed.
func (a *App) OpenBrowserForExtensionSetup(browser string) error {
	exe, page, err := browsersetup.Locate(browser)
	if err != nil {
		return err
	}
	if err = wailsruntime.ClipboardSetText(a.ctx, page); err != nil {
		return err
	}
	if !browsersetup.Open(exe) {
		return errors.New("could not open the selected browser")
	}
	return nil
}

func (a *App) RevealBrowserExtensionFolder() error {
	root, err := os.UserConfigDir()
	if err != nil {
		return err
	}
	directory, err := browsersetup.VerifyDirectory(root)
	if err != nil {
		return err
	}
	if !browsersetup.Reveal(directory) {
		return errors.New("could not open the extension folder")
	}
	return nil
}
