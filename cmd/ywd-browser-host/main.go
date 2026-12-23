// ywd-browser-host handles explicitly selected browser links or a no-op connection check.
package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
	"github.com/kavianpcx/You-Want-Download/internal/startup"
)

const name = "com.you_want_download.browser"
const origin = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"
const firefoxID = "browser-extension@you-want-download.kavianpcx.github.io"

func firefoxManifest(root string) string {
	return filepath.Join(root, "YouWantDownload", "browser-setup", name+"-firefox.json")
}

func browserArgument(args []string, manifest string) bool {
	if len(args) == 1 || len(args) == 2 {
		if len(args) > 0 && args[0] == origin {
			return true
		}
	}
	if len(args) != 2 || args[1] != firefoxID || !filepath.IsAbs(args[0]) || manifest == "" {
		return false
	}
	if runtime.GOOS == "windows" {
		return strings.EqualFold(filepath.Clean(args[0]), manifest)
	}
	return filepath.Clean(args[0]) == manifest
}

type request struct {
	Capture     json.RawMessage `json:"capture"`
	Links       []string        `json:"links"`
	Check       string          `json:"check"`
	RequestID   string          `json:"requestId"`
	Reservation json.RawMessage `json:"handoffReservation"`
	Offer       json.RawMessage `json:"handoffOfferClaim"`
	Intake      json.RawMessage `json:"handoffIntake"`
	Replay      json.RawMessage `json:"handoffReplayEvidence"`
}
type response struct {
	captureCreated bool   `json:"-"`
	CaptureState   string `json:"captureState,omitempty"`
	CaptureID      string `json:"captureId,omitempty"`
	CaptureJobID   string `json:"captureJobId,omitempty"`
	OK             bool   `json:"ok"`
	Check          string `json:"check,omitempty"`
	Reservation    string `json:"handoffReservation,omitempty"`
	Offer          string `json:"handoffOffer,omitempty"`
	Intake         string `json:"handoffIntake,omitempty"`
	Replay         string `json:"handoffReplay,omitempty"`
}

func receive(input io.Reader, destination func(string, []string) error, reserve ...func(browserinbox.HandoffReservation) (string, error)) (response, error) {
	return receiveWithOffer(input, destination, nil, reserve...)
}

func receiveWithOffer(input io.Reader, destination func(string, []string) error, offer func(browserinbox.HandoffOfferClaim) bool, reserve ...func(browserinbox.HandoffReservation) (string, error)) (response, error) {
	return receiveWithBrowserFlows(input, destination, offer, nil, reserve...)
}

func receiveWithBrowserFlows(input io.Reader, destination func(string, []string) error, offer func(browserinbox.HandoffOfferClaim) bool, intake func(browserinbox.HandoffIntake) error, reserve ...func(browserinbox.HandoffReservation) (string, error)) (response, error) {
	return receiveWithCaptureFlows(input, destination, offer, intake, nil, reserve...)
}

func receiveWithCaptureFlows(input io.Reader, destination func(string, []string) error, offer func(browserinbox.HandoffOfferClaim) bool, intake func(browserinbox.HandoffIntake) error, capture func(browserinbox.CaptureRequest) (browserinbox.CaptureResult, error), reserve ...func(browserinbox.HandoffReservation) (string, error)) (response, error) {

	var size uint32
	if err := binary.Read(input, binary.LittleEndian, &size); err != nil {
		return response{}, err
	}
	if size == 0 || size > browserinbox.MaxBytes {
		return response{}, errors.New("invalid message size")
	}
	data := make([]byte, size)
	if _, err := io.ReadFull(input, data); err != nil {
		return response{}, err
	}
	var req request
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil {
		return response{}, err
	}
	if decoder.Decode(new(any)) != io.EOF {
		return response{}, errors.New("invalid browser message")
	}
	if req.Capture != nil {
		var fields map[string]json.RawMessage
		if capture == nil || json.Unmarshal(data, &fields) != nil || len(fields) != 1 {
			return response{}, errors.New("invalid or unsupported capture request")
		}
		var packet *browserinbox.CaptureRequest
		decoder := json.NewDecoder(bytes.NewReader(req.Capture))
		decoder.DisallowUnknownFields()
		if decoder.Decode(&packet) != nil || packet == nil || decoder.Decode(new(any)) != io.EOF {
			return response{}, errors.New("invalid capture request")
		}
		result, err := capture(*packet)
		id := packet.ID
		if result.ID != "" {
			id = result.ID
		}
		return response{OK: err == nil, CaptureState: result.State, CaptureID: id, CaptureJobID: result.JobID, captureCreated: result.Created}, err
	}
	if req.Replay != nil {
		var replayHandler func(browserinbox.BrowserReplayMessage) error
		if intake != nil {
			replayHandler = recordLiveReplayEvidence
		}
		return acceptReplayEvidence(data, req.Replay, replayHandler)
	}
	if req.Intake != nil {
		return acceptIntakeFrame(data, req.Intake, intake)
	}
	if req.Offer != nil {
		return acceptOfferClaim(data, req.Offer, offer)
	}
	if req.Reservation != nil {
		// Require exactly one top-level field for this distinct protocol.
		// Nil legacy values or an empty check do not permit mixed frames.
		var fields map[string]json.RawMessage
		if json.Unmarshal(data, &fields) != nil || len(fields) != 1 || len(reserve) != 1 {
			return response{}, errors.New("invalid handoff reservation")
		}
		var payload *browserinbox.HandoffReservation
		check := json.NewDecoder(bytes.NewReader(req.Reservation))
		check.DisallowUnknownFields()
		if check.Decode(&payload) != nil || payload == nil {
			return response{}, errors.New("invalid handoff reservation")
		}
		state, err := reserve[0](*payload)
		return response{OK: err == nil, Reservation: state}, err
	}
	if req.Check == "handoff-intake-v1" {
		return acceptIntakeReadiness(data, intake != nil)
	}
	if req.Check != "" {
		if req.Check != "native-host-v1" || req.Links != nil || req.RequestID != "" {
			return response{}, errors.New("invalid connection check")
		}
		return response{OK: true, Check: req.Check}, nil
	}
	err := destination(req.RequestID, req.Links)
	return response{OK: err == nil}, err
}

func reply(w io.Writer, result response) error {
	data, err := json.Marshal(result)
	if err != nil {
		return err
	}
	if err := binary.Write(w, binary.LittleEndian, uint32(len(data))); err != nil {
		return err
	}
	_, err = w.Write(data)
	return err
}

func main() {
	if (len(os.Args) == 2 || len(os.Args) == 3) && (os.Args[1] == "--manifest" || os.Args[1] == "--manifest-firefox") {
		exe, err := os.Executable()
		if err != nil {
			os.Exit(1)
		}
		exe, err = filepath.Abs(exe)
		if err != nil {
			os.Exit(1)
		}
		manifest := map[string]any{
			"name": name, "description": "Optional You Want Download browser handoff",
			"path": exe, "type": "stdio",
		}
		if os.Args[1] == "--manifest-firefox" {
			manifest["allowed_extensions"] = []string{firefoxID}
		} else {
			manifest["allowed_origins"] = []string{origin}
		}
		data, err := json.Marshal(manifest)
		if err != nil {
			os.Exit(1)
		}
		data = append(data, '\n')
		if len(os.Args) == 3 {
			if err := os.WriteFile(os.Args[2], data, 0600); err != nil {
				os.Exit(1)
			}
		} else if _, err := os.Stdout.Write(data); err != nil {
			os.Exit(1)
		}
		return
	}
	var allowedManifest string
	if root, err := os.UserConfigDir(); err == nil && filepath.IsAbs(root) {
		allowedManifest = firefoxManifest(root)
	}
	// Firefox on Linux looks up per-user native manifests in its own
	// directory rather than the Windows-registry destination.
	if runtime.GOOS == "linux" {
		if home, err := os.UserHomeDir(); err == nil && filepath.IsAbs(home) {
			allowedManifest = filepath.Join(home, ".mozilla", "native-messaging-hosts", name+".json")
		}
	}
	if !browserArgument(os.Args[1:], allowedManifest) {
		os.Exit(1)
	}
	var reservationHandler []func(browserinbox.HandoffReservation) (string, error)
	var offerHandler func(browserinbox.HandoffOfferClaim) bool
	var intakeHandler func(browserinbox.HandoffIntake) error
	var captureHandler func(browserinbox.CaptureRequest) (browserinbox.CaptureResult, error)
	if os.Args[1] == origin {
		reservationHandler = append(reservationHandler, browserinbox.HandleHandoffReservation)
		offerHandler = verifyLiveOfferClaim
		intakeHandler = recordLiveIntake
		captureHandler = browserinbox.HandleCaptureRequest
	}
	result, err := receiveWithCaptureFlows(os.Stdin, browserinbox.PutRequest, offerHandler, intakeHandler, captureHandler, reservationHandler...)
	if err == nil && result.OK && result.Check != "" && os.Args[1] == origin {
		// Record while the parent and its one-shot launch bridge still exist.
		// The message contains no browser ID or profile assertion to trust.
		browsersetup.RecordNativeConnection()
	}
	// Only a genuinely new durable pending capture may wake/start the
	// previously validated primary application. Status/retry/cancel frames
	// never launch a process. Browser-supplied paths/arguments are not used.
	if err == nil && result.OK && result.captureCreated && result.CaptureState == "pending" && os.Args[1] == origin {
		startup.WakeOrLaunchBrowserReview()
	}
	if reply(os.Stdout, result) != nil {
		os.Exit(1)
	}
}
