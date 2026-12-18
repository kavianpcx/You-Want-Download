//go:build !windows

package browsersetup

func IdentifyNativeHandoffPeer() (NativeHandoffPeer, bool) {
	return NativeHandoffPeer{}, false
}

func IsLiveNativeHandoffPeer(_ NativeHandoffPeer) bool { return false }
