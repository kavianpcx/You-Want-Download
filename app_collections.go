package main

import (
	"errors"
	"path/filepath"
	"runtime"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"

	"github.com/kavianpcx/You-Want-Download/internal/collections"
)

func (a *App) collectionStore() (collections.Store, error) {
	if err := a.waitForEngine(); err != nil {
		return collections.Store{}, err
	}
	if a.startupConfig == "" {
		return collections.Store{}, errors.New("collection storage not ready")
	}
	return collections.Store{Path: filepath.Join(a.startupConfig, "YouWantDownload", "collections.json")}, nil
}

// A processed media output is a virtual library record only. Its synthetic
// namespace is never passed to the transfer engine. Manager.List supplies
// child state only for verified ownership; corroborate the raw snapshot
// before suppressing a child. Ordinary jobs remain visible if the media
// journal is unavailable; potentially owned source rows fail closed.
const mediaOutputPrefix = "media-output:"

func sameCollectionPath(a, b string) bool {
	a, b = filepath.Clean(a), filepath.Clean(b)
	return a == b || runtime.GOOS == "windows" && strings.EqualFold(a, b)
}

// A parent child must live under its application-owned work directory.
// When the store cannot be loaded, keep independently placed direct media
// records (as well as ordinary files) available, but not possible sources.
func possibleProtectedCollectionSource(item *downloader.Job, root string) bool {
	if !item.PublicMedia {
		return false
	}
	if root == "" {
		return true
	}
	work := filepath.Join(root, "work")
	for _, path := range []string{item.Directory, item.Target} {
		if path == "" {
			continue
		}
		rel, err := filepath.Rel(work, path)
		if err == nil && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator)) && !filepath.IsAbs(rel) {
			return true
		}
	}
	return false
}

func collectionJobs(items []*downloader.Job, parents []MediaJob, mediaAvailable bool, mediaRoot string) []collections.Job {
	var owned map[string]bool
	if mediaAvailable && len(parents) > 0 {
		raw := make(map[string]*downloader.Job, len(items))
		for _, item := range items {
			if item != nil {
				raw[item.ID] = item
			}
		}
		owned = make(map[string]bool)
		for _, parent := range parents {
			for _, child := range parent.Children {
				item := raw[child.ID]
				if child.ID != "" && child.State != "" && item != nil && item.PublicMedia && item.MediaIdentity == child.Identity && item.ExpectedMediaBytes == child.ExpectedBytes && sameCollectionPath(item.Directory, parent.SourceDirectory) && sameCollectionPath(item.Target, filepath.Join(parent.SourceDirectory, child.Name)) {
					owned[item.ID] = true
				}
			}
		}
	}
	jobs := make([]collections.Job, 0, len(items)+len(parents))
	for _, item := range items {
		if item == nil || owned[item.ID] || !mediaAvailable && possibleProtectedCollectionSource(item, mediaRoot) || strings.HasPrefix(item.ID, mediaOutputPrefix) {
			continue
		}
		jobs = append(jobs, collections.Job{ID: item.ID, FileName: item.FileName, URL: item.URL, Status: item.Status, Held: item.QueueHeld, Total: item.Total, CreatedAt: item.CreatedAt, CompletedAt: item.CompletedAt, FailedAt: item.FailedAt})
	}
	if !mediaAvailable {
		return jobs
	}
	for _, parent := range parents {
		// IDs and journal state come from the validated media manager, not UI input.
		var total *int64
		status := "downloading"
		completedAt, failedAt := "", ""
		switch parent.State {
		case "completed":
			if parent.Receipt != nil {
				status = "completed"
				size := parent.Receipt.SizeBytes
				total = &size
				completedAt = parent.UpdatedAt
			} else {
				status = "error"
			}
		case "cancelled":
			status = "cancelled"
		case "failed", "interrupted":
			status = "error"
			failedAt = parent.UpdatedAt
		case "paused":
			status = "paused"
		case "waiting":
			status = "queued"
		}
		jobs = append(jobs, collections.Job{ID: mediaOutputPrefix + parent.ID, FileName: filepath.Base(parent.Destination), Title: parent.Title, URL: parent.Source, Status: status, Total: total, CreatedAt: parent.CreatedAt, CompletedAt: completedAt, FailedAt: failedAt})
	}
	return jobs
}

func (a *App) collectionSnapshot() []collections.Job {
	items := a.engine.Snapshot().Items
	parents, err := a.ListMediaJobs()
	root, _ := a.mediaJobsRoot()
	return collectionJobs(items, parents, err == nil, root)
}

// The generic SetItems removal path permits stale ordinary references. A
// synthetic reference must always refer to a currently validated parent; do
// not accept invented or unavailable synthetic IDs even on removal.
func validateMediaCollectionReferences(ids []string, jobs []collections.Job) error {
	known := map[string]bool{}
	for _, j := range jobs {
		if strings.HasPrefix(j.ID, mediaOutputPrefix) {
			known[j.ID] = true
		}
	}
	for _, id := range ids {
		if strings.HasPrefix(id, mediaOutputPrefix) && !known[id] {
			return errors.New("media output not available for organization")
		}
	}
	return nil
}

// ListCollections returns a real snapshot of collection membership at call time.
func (a *App) ListCollections() ([]collections.Definition, error) {
	s, err := a.collectionStore()
	if err != nil {
		return nil, err
	}
	return s.List(a.collectionSnapshot())
}

// SaveCollection creates or edits collection metadata without changing jobs.
func (a *App) SaveCollection(input collections.Input) (string, error) {
	s, err := a.collectionStore()
	if err != nil {
		return "", err
	}
	return s.Save(input)
}

// SetCollectionItems adds or removes references to existing downloads only.
func (a *App) SetCollectionItems(id string, jobIDs []string, include bool) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	jobs := a.collectionSnapshot()
	if err = validateMediaCollectionReferences(jobIDs, jobs); err != nil {
		return err
	}
	return s.SetItems(id, jobIDs, include, jobs)
}

// DeleteCollection removes a collection, not the underlying downloads.
func (a *App) DeleteCollection(id string) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	return s.Delete(id)
}
