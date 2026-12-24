package media

import (
	"context"
	"errors"
	"os/exec"
	"strings"
)

// Never expose the child's command line, stderr, or source URL to diagnostics.
type inspectionFailure struct {
	code string
	exit int
}

func (e inspectionFailure) Error() string { return e.code }
func classifyFailure(err error, stderr string) error {
	exit := -1
	var child *exec.ExitError
	if errors.As(err, &child) {
		exit = child.ExitCode()
	}
	d := strings.ToLower(stderr)
	has := func(patterns ...string) bool {
		for _, p := range patterns {
			if strings.Contains(d, p) {
				return true
			}
		}
		return false
	}
	code := "resolver-failed"
	switch {
	case has("login required", "sign in", "private video", "paywall", "drm protected", "http error 401", "http error 403", "not available in your country"):
		return errAccess
	case has("http error 429", "too many requests"):
		return errRateLimited
	case has("unsupported url"):
		return errUnsupportedSource
	case has("certificate_verify_failed", "certificate verify failed", "ssl:", "tls handshake"):
		code = "tls"
	case has("getaddrinfo failed", "name or service not known", "temporary failure in name resolution", "failed to resolve"):
		code = "dns"
	case has("proxyerror", "proxy error", "tunnel connection failed", "unable to connect to proxy"):
		code = "proxy"
	case has("timed out", "timeout error"):
		code = "timeout"
	case has("no such option", "unrecognized arguments"):
		code = "incompatible"
	case has("requested format is not available", "no video formats found"):
		code = "no-formats"
	case has("javascript runtime", "challenge solving failed"):
		code = "runtime"
	case exit < 0 && stderr == "":
		code = "launch"
	}
	return inspectionFailure{code, exit}
}
func inspectionError(res Result, err error) Result {
	res.Status = StatusUnavailable
	code := "resolver-failed"
	var f inspectionFailure
	switch {
	case errors.Is(err, errAccess):
		res.Status = StatusRestricted
		res.Kind = KindRestricted
		code = "access"
	case errors.Is(err, errRateLimited):
		code = "rate"
	case errors.Is(err, errUnsupportedSource):
		res.Status = StatusUnsupported
		code = "unsupported"
	case errors.Is(err, context.DeadlineExceeded):
		code = "timeout"
	case errors.As(err, &f):
		code = f.code
		if f.exit > 0 {
			res.ExitCode = f.exit
		}
	}
	res.Diagnostic = code
	res.Message = map[string]string{
		"access":          "Access is restricted. Open the original source to check availability.",
		"rate":            "The source is rate limiting requests. Wait before retrying.",
		"unsupported":     "This source is not supported by the configured resolver. Open the source instead.",
		"timeout":         "Media inspection timed out. Check your connection and retry.",
		"dns":             "A host name could not be resolved. Check DNS and retry.",
		"tls":             "Secure connection failed. Check your system clock and certificate trust.",
		"proxy":           "Media proxy connection failed. Check your network settings.",
		"incompatible":    "The selected yt-dlp does not recognize required options. Review the verified version.",
		"no-formats":      "No suitable formats were reported. Open the original source.",
		"runtime":         "The extractor reported a runtime or challenge problem. JavaScript runtimes and remote components are disabled.",
		"launch":          "Could not start yt-dlp. Check executable permissions and architecture or review setup.",
		"resolver-failed": "yt-dlp could not inspect this link. Check the source or retry later.",
	}[code]
	return res
}
