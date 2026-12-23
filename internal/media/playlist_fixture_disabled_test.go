//go:build !ywd_playlist_qa

package media

import (
	"context"
	"net/http"
	"testing"
)

func TestPlaylistQAFixtureAbsentFromOrdinaryBuild(t *testing.T) {
	t.Setenv("YWD_PLAYLIST_QA", "deterministic-v1")
	t.Setenv("GITHUB_ACTIONS", "true")
	t.Setenv("RUNNER_ENVIRONMENT", "github-hosted")
	for _, raw := range []string{"https://www.youtube.com/watch?v=YWDQA000002", "https://www.youtube.com/playlist?list=YWDQAPL000010"} {
		if _, ok := playlistFixtureResolve(context.Background(), Classify(raw), true); ok {
			t.Fatal("ordinary build exposed test-only provider")
		}
	}
	base := &http.Transport{}
	if playlistFixtureTransport(base) != base {
		t.Fatal("ordinary build changed genuine transport")
	}
}
