package main

import (
	"errors"
	"path/filepath"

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

func (a *App) collectionSnapshot() []collections.Job {
	items := a.engine.Snapshot().Items
	jobs := make([]collections.Job, 0, len(items))
	for _, item := range items {
		if item != nil {
			jobs = append(jobs, collections.Job{ID: item.ID, FileName: item.FileName, URL: item.URL, Status: item.Status, Held: item.QueueHeld, Total: item.Total, CreatedAt: item.CreatedAt, CompletedAt: item.CompletedAt, FailedAt: item.FailedAt})
		}
	}
	return jobs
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
	return s.SetItems(id, jobIDs, include, a.collectionSnapshot())
}

// DeleteCollection removes a collection, not the underlying downloads.
func (a *App) DeleteCollection(id string) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	return s.Delete(id)
}
