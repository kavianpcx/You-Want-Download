//go:build linux || windows

package collections

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

func TestCollectionConcurrentProcessWorker(t *testing.T) {
	path := os.Getenv("YWD_COLLECTION_LOCK_TEST_PATH")
	if path == "" {
		return
	}
	if ready := os.Getenv("YWD_COLLECTION_LOCK_TEST_READY"); ready != "" {
		if err := os.WriteFile(ready, []byte("ready"), 0600); err != nil {
			t.Fatal(err)
		}
	}
	s := Store{Path: path}
	if _, err := s.Save(Input{Name: "Worker " + os.Getenv("YWD_COLLECTION_LOCK_TEST_INDEX"), Kind: Manual}); err != nil {
		t.Fatalf("worker %s: %v", os.Getenv("YWD_COLLECTION_LOCK_TEST_INDEX"), err)
	}
}

func newCollectionWorker(ctx context.Context, s Store, index int, ready string) (*exec.Cmd, *bytes.Buffer) {
	cmd := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestCollectionConcurrentProcessWorker$", "-test.v")
	cmd.Env = append(os.Environ(), "YWD_COLLECTION_LOCK_TEST_PATH="+s.Path, "YWD_COLLECTION_LOCK_TEST_INDEX="+strconv.Itoa(index), "YWD_COLLECTION_LOCK_TEST_READY="+ready)
	output := new(bytes.Buffer)
	cmd.Stdout, cmd.Stderr = output, output
	return cmd, output
}

func TestConcurrentProcessesKeepAllDefinitions(t *testing.T) {
	s := storeFixture(t)
	addCollection(t, s, Input{Name: "Original", Kind: Manual})
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	const workers = 5
	cmds := make([]*exec.Cmd, 0, workers)
	outputs := make([]*bytes.Buffer, 0, workers)
	for i := 0; i < workers; i++ {
		cmd, output := newCollectionWorker(ctx, s, i, "")
		if err := cmd.Start(); err != nil {
			cancel()
			for _, started := range cmds {
				_ = started.Wait()
			}
			t.Fatal(err)
		}
		cmds = append(cmds, cmd)
		outputs = append(outputs, output)
	}
	// Read snapshots while independent processes replace the state. Every
	// successful read must remain valid, with the original definition retained.
	readDone := make(chan error, 1)
	stopRead := make(chan struct{})
	go func() {
		ticker := time.NewTicker(5 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-stopRead:
				readDone <- nil
				return
			case <-ticker.C:
				defs, err := s.List(nil)
				if err != nil {
					readDone <- err
					return
				}
				if len(defs) == 0 || defs[0].Name != "Original" {
					readDone <- fmt.Errorf("partial read: %+v", defs)
					return
				}
			}
		}
	}()
	for i, cmd := range cmds {
		if err := cmd.Wait(); err != nil {
			t.Errorf("worker %d failed: %v\n%s", i, err, outputs[i].String())
		}
	}
	close(stopRead)
	if err := <-readDone; err != nil {
		t.Errorf("concurrent read: %v", err)
	}
	defs := listCollections(t, s, nil)
	if len(defs) != len(cmds)+1 {
		t.Fatalf("cross-process transaction lost updates: %+v", defs)
	}
}

func TestCollectionProcessWaitsForContendedLock(t *testing.T) {
	s := storeFixture(t)
	original := addCollection(t, s, Input{Name: "Original", Kind: Manual})
	unlock, err := s.mutationLock()
	if err != nil {
		t.Fatal(err)
	}
	locked := true
	defer func() {
		if locked {
			unlock()
		}
	}()
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	ready := filepath.Join(t.TempDir(), "ready")
	cmd, output := newCollectionWorker(ctx, s, 0, ready)
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	// Synchronize from the child, then hold beyond the old 1.185s timeout.
	deadline := time.Now().Add(5 * time.Second)
	for {
		if _, err := os.Stat(ready); err == nil {
			break
		}
		if time.Now().After(deadline) {
			cancel()
			_ = cmd.Wait()
			t.Fatalf("worker not ready: %s", output.String())
		}
		time.Sleep(10 * time.Millisecond)
	}
	time.Sleep(1600 * time.Millisecond)
	defs := listCollections(t, s, nil)
	if len(defs) != 1 || defs[0].ID != original {
		t.Fatal("child mutated state without acquiring lock")
	}
	unlock()
	locked = false
	if err := cmd.Wait(); err != nil {
		t.Fatalf("worker failed while waiting for lock: %v\n%s", err, output.String())
	}
	defs = listCollections(t, s, nil)
	if len(defs) != 2 || defs[0].ID != original || defs[1].Name != "Worker 0" {
		t.Fatalf("contention lost definitions: %+v", defs)
	}
}
