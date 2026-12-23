package downloader

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// PreviewBatchTargets is read-only. It predicts filenames using the same
// sanitization as Add and uniqueTargetLocked and accounts for earlier selected
// siblings. Add still performs its atomic, authoritative collision check.
func (e *Engine) PreviewBatchTargets(paths []string, keep bool) ([]string, []string) {
	e.mu.Lock()
	defer e.mu.Unlock()
	names := make([]string, len(paths))
	messages := make([]string, len(paths))
	used := map[string]bool{}
	for _, j := range e.jobs {
		used[strings.ToLower(filepath.Clean(j.Target))] = true
	}
	for i, raw := range paths {
		if raw == "" {
			continue
		}
		dir := filepath.Dir(raw)
		name := cleanName(filepath.Base(raw))
		ext := filepath.Ext(name)
		base := strings.TrimSuffix(name, ext)
		for n := 0; n < 10000; n++ {
			candidate := filepath.Join(dir, name)
			if n > 0 {
				candidate = filepath.Join(dir, fmt.Sprintf("%s (%d)%s", base, n, ext))
			}
			key := strings.ToLower(filepath.Clean(candidate))
			_, err := os.Lstat(candidate)
			if used[key] || err == nil {
				if !keep {
					messages[i] = "Filename already exists or conflicts with another selected item. Choose keep both or exclude this item."
					break
				}
				continue
			}
			if !os.IsNotExist(err) {
				messages[i] = "Cannot inspect destination filename."
				break
			}
			names[i] = candidate
			used[key] = true
			break
		}
		if names[i] == "" && messages[i] == "" {
			messages[i] = "Destination filename exhausted."
		}
	}
	return names, messages
}
