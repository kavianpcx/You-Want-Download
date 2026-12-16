package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestInterfaceDesignPreferenceDefaultsAndAtomicallySwitches(t *testing.T) {
	p := filepath.Join(t.TempDir(), "settings", "interface-design")
	if got := readInterfaceDesign(p); got != originalDesign {
		t.Fatal(got)
	}
	for _, want := range []string{designV2, originalDesign, designV2} {
		if err := saveInterfaceDesign(p, want); err != nil {
			t.Fatal(err)
		}
		if got := readInterfaceDesign(p); got != want {
			t.Fatalf("got %s; want %s", got, want)
		}
	}
	if err := os.WriteFile(p, []byte("corrupt"), 0600); err != nil {
		t.Fatal(err)
	}
	if got := readInterfaceDesign(p); got != originalDesign {
		t.Fatal(got)
	}
}

func TestInterfaceDesignReadyOnlyForV2Boot(t *testing.T) {
	a := NewApp()
	a.ConfirmInterfaceDesignReady()
	if a.interfaceDesign.ready {
		t.Fatal("confirmed readiness for Original")
	}
	a.interfaceDesign.launchedV2 = true
	a.ConfirmInterfaceDesignReady()
	if !a.interfaceDesign.ready {
		t.Fatal("failed to confirm V2")
	}
	if err := a.ApplyInterfaceDesign("invalid"); err == nil {
		t.Fatal("accepted invalid interface")
	}
}
