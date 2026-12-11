package updater

import (
	"sync"
	"time"
)

const minimumCheckInterval = 15 * time.Second

// CheckGate shares an in-flight check and its recent result across UI and
// background callers. It never schedules a download or an installation.
type CheckGate struct {
	mu      sync.Mutex
	checked time.Time
	recent  Info
}

func (g *CheckGate) Do(fetch func() Info) Info {
	return g.do(time.Now, fetch)
}

func (g *CheckGate) do(now func() time.Time, fetch func() Info) Info {
	g.mu.Lock()
	defer g.mu.Unlock()
	if !g.checked.IsZero() && now().Sub(g.checked) < minimumCheckInterval {
		return g.recent
	}
	g.recent = fetch()
	g.checked = now()
	return g.recent
}
