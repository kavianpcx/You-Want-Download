//go:build linux || windows

package collections

import (
	"os"
	"os/exec"
	"strconv"
	"testing"
)

func TestCollectionConcurrentProcessWorker(t *testing.T) {
	path := os.Getenv("YWD_COLLECTION_LOCK_TEST_PATH")
	if path == "" {
		return
	}
	s := Store{Path: path}
	if _, err := s.Save(Input{Name: "Worker " + os.Getenv("YWD_COLLECTION_LOCK_TEST_INDEX"), Kind: Manual}); err != nil {
		t.Fatal(err)
	}
}

func TestConcurrentProcessesKeepAllDefinitions(t *testing.T) {
	s := storeFixture(t)
	addCollection(t, s, Input{Name: "Original", Kind: Manual})
	cmds := make([]*exec.Cmd, 5)
	for i := range cmds {
		cmd := exec.Command(os.Args[0], "-test.run=^TestCollectionConcurrentProcessWorker$")
		cmd.Env = append(os.Environ(), "YWD_COLLECTION_LOCK_TEST_PATH="+s.Path, "YWD_COLLECTION_LOCK_TEST_INDEX="+strconv.Itoa(i))
		cmds[i] = cmd
		if err := cmd.Start(); err != nil {
			t.Fatal(err)
		}
	}
	for _, cmd := range cmds {
		if err := cmd.Wait(); err != nil {
			t.Fatal(err)
		}
	}
	defs := listCollections(t, s, nil)
	if len(defs) != len(cmds)+1 {
		t.Fatalf("cross-process transaction lost updates: %+v", defs)
	}
}
