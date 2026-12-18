package browsersetup

// NativeHandoffPeer contains evidence obtained from the OS process tree and
// installed native-host registration, not from an extension message.
type NativeHandoffPeer struct {
	Browser string `json:"browser"`
	PID     uint32 `json:"pid"`
	Started int64  `json:"started"`
}

func (p NativeHandoffPeer) Valid() bool {
	return p.Browser != "" && p.PID > 0 && p.Started > 0
}
