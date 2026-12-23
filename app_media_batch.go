package main

import (
	"context"
	"errors"
	"path/filepath"
	"sync"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

type mediaBatchState struct {
	mu      sync.Mutex
	current *media.Batch
	closing bool
}

// StartMediaBatch accepts explicitly chosen links or selected item URLs from
// the current inspected collection. It performs metadata requests only.
func (a *App) StartMediaBatch(links []string, collectionToken string) (media.BatchSnapshot, error) {
	return a.startMediaBatch(links, collectionToken, "", false, "")
}
func (a *App) RetryMediaBatch(token string) (media.BatchSnapshot, error) {
	return a.startMediaBatch(nil, "", token, false, "")
}
func (a *App) RetryMediaBatchItem(token, id string) (media.BatchSnapshot, error) {
	return a.startMediaBatch(nil, "", token, false, id)
}
func (a *App) StartMixedMediaBatch(links []string) (media.BatchSnapshot, error) {
	return a.startMediaBatch(links, "", "", true, "")
}
func (a *App) startMediaBatch(links []string, collectionToken, retryToken string, mixed bool, retryID string) (media.BatchSnapshot, error) {
	if !mixed && retryToken == "" {
		if e := a.mediaNetworkAllowed(); e != nil {
			return media.BatchSnapshot{}, e
		}
	}
	a.mediaBatch.mu.Lock()
	defer a.mediaBatch.mu.Unlock()
	if a.mediaBatch.closing {
		return media.BatchSnapshot{}, errors.New("application is closing")
	}
	prior := a.mediaBatch.current
	if prior != nil {
		switch prior.Snapshot().State {
		case "pending", "resolving", "cancelling", "submitting":
			return media.BatchSnapshot{}, errors.New("finish or cancel the current batch before starting another")
		}
		// A final state is published just before the resolver releases its slot.
		// A deliberate retry should wait for that final bookkeeping rather than fail.
		prior.Wait()
	}
	var batch *media.Batch
	var e error
	if retryToken != "" {
		if prior == nil || prior.Snapshot().Token != retryToken {
			return media.BatchSnapshot{}, errors.New("media batch review is no longer available")
		}
		if retryID != "" {
			batch, e = prior.RetryItem(retryID)
		} else {
			batch, e = prior.Retry()
		}
	} else if mixed {
		batch, e = media.NewMixedBatch(links)
	} else {
		batch, e = media.NewBatch(links)
	}
	if e != nil {
		return media.BatchSnapshot{}, e
	}
	a.media.mu.Lock()
	if a.media.installing || a.media.submitting || a.media.resolving > 0 {
		a.media.mu.Unlock()
		return media.BatchSnapshot{}, errors.New("finish the current media operation first")
	}
	if collectionToken != "" {
		if collectionToken != a.media.token || time.Now().After(a.media.deadline) {
			a.media.mu.Unlock()
			return media.BatchSnapshot{}, errors.New("inspect the collection again before reviewing the selected items")
		}
		if e = media.ValidateBatchCollection(a.media.result, links); e != nil {
			a.media.mu.Unlock()
			return media.BatchSnapshot{}, e
		}
	}
	if collectionToken != "" {
		batch.AttachCollection(a.media.result)
	}
	extractor := a.media.extractor
	a.media.resolving++
	a.media.mu.Unlock()
	release := func() {}
	if extractor == "" {
		if root, e := a.mediaRoot(); e == nil {
			if managed, unlock, e := media.AcquirePinnedExtractor(root); e == nil {
				extractor = managed.Path
				release = unlock
			}
		}
	}
	resolver := media.NewResolver(media.Options{ExtractorPath: extractor, DirectPlanSupported: true, DeferThumbnail: true})
	if prior != nil {
		_ = prior.Cancel()
	}
	a.mediaBatch.current = batch
	batch.Start(context.Background(), func(ctx context.Context, raw string) (media.Result, error) {
		// The app may receive preference changes while the batch is resolving. Check
		// again before each remote request rather than knowingly bypassing routing.
		if err := a.mediaNetworkAllowed(); err != nil {
			return media.Result{}, err
		}
		return resolver.Resolve(ctx, raw)
	}, func() { release(); a.media.mu.Lock(); a.media.resolving--; a.media.mu.Unlock() })
	return batch.Snapshot(), nil
}
func (a *App) mediaBatchByToken(token string) (*media.Batch, error) {
	a.mediaBatch.mu.Lock()
	defer a.mediaBatch.mu.Unlock()
	if a.mediaBatch.closing || token == "" || a.mediaBatch.current == nil || a.mediaBatch.current.Snapshot().Token != token {
		return nil, errors.New("media batch review is no longer available")
	}
	return a.mediaBatch.current, nil
}
func (a *App) MediaBatch(token string) (media.BatchSnapshot, error) {
	b, e := a.mediaBatchByToken(token)
	if e != nil {
		return media.BatchSnapshot{}, e
	}
	return b.Snapshot(), nil
}

// OpenMediaBatchSource opens only the originally reviewed page, never a
// renderer-supplied path or the resolver's temporary representation URL.
func (a *App) OpenMediaBatchSource(token, id string) error {
	b, e := a.mediaBatchByToken(token)
	if e != nil {
		return e
	}
	for _, it := range b.Snapshot().Items {
		if it.ID == id && !it.Direct && media.Classify(it.URL).Kind != media.KindInvalid {
			if a.ctx == nil {
				return errors.New("browser is unavailable")
			}
			wailsruntime.BrowserOpenURL(a.ctx, it.URL)
			return nil
		}
	}
	return errors.New("source item no longer available")
}

// MediaBatchThumbnail is scoped to the current reviewed item and performs no transfer admission.
func (a *App) MediaBatchThumbnail(token, id string) (string, error) {
	b, e := a.mediaBatchByToken(token)
	if e != nil {
		return "", e
	}
	if e = a.mediaNetworkAllowed(); e != nil {
		return "", e
	}
	return b.Thumbnail(id), nil
}

func (a *App) CancelMediaBatch(token string) error {
	b, e := a.mediaBatchByToken(token)
	if e != nil {
		return e
	}
	return b.Cancel()
}
func (a *App) PreviewMediaBatch(token string, preset media.Preset, choices []media.BatchChoice) ([]media.BatchPreview, error) {
	b, e := a.mediaBatchByToken(token)
	if e != nil {
		return nil, e
	}
	return b.Preview(preset, choices)
}
func (a *App) validateMediaBatchQueue(queueID string) error {
	if queueID == "" {
		return nil
	}
	for _, q := range a.engine.Snapshot().Queues {
		if q.ID == queueID {
			return nil
		}
	}
	return errors.New("selected queue no longer exists")
}
func (a *App) PreviewMediaBatchRequest(token string, req media.BatchRequest) ([]media.BatchPreview, error) {
	b, e := a.mediaBatchByToken(token)
	if e != nil {
		return nil, e
	}
	if e = a.waitForEngine(); e != nil {
		return nil, e
	}
	if req.Directory == "" && req.Preset.Directory == "" && req.FolderMode != "category" {
		req.Directory = a.engine.Snapshot().Settings.DownloadDirectory
	}
	if e = a.validateMediaBatchQueue(req.QueueID); e != nil {
		return nil, e
	}
	rows, err := b.PreviewRequest(req)
	if err != nil {
		return nil, err
	}
	paths := make([]string, len(rows))
	for i, r := range rows {
		if r.Eligible {
			paths[i] = r.FinalPath
		}
	}
	targets, messages := a.engine.PreviewBatchTargets(paths, req.DuplicateAction == "keep")
	for i := range rows {
		if messages[i] != "" {
			rows[i].Eligible = false
			rows[i].Message = messages[i]
		} else if targets[i] != "" {
			rows[i].FinalPath = targets[i]
			rows[i].FileName = filepath.Base(targets[i])
		}
	}
	for _, row := range rows {
		if !row.Eligible {
			for i := range rows {
				rows[i].PlanToken = ""
			}
			break
		}
	}
	return rows, nil
}
func (a *App) ConfirmMediaBatch(token string, req media.BatchRequest) ([]media.BatchReceipt, error) {
	if req.PlanToken == "" {
		return nil, errors.New("review the selected output and destination before confirming")
	}

	// Hold the App batch mutex to ensure a concurrent Start cannot discard the
	// exact confirmed review or hide an in-progress receipt. Shutdown also waits
	// for the submission to finish before closing the engine.
	a.mediaBatch.mu.Lock()
	defer a.mediaBatch.mu.Unlock()
	b := a.mediaBatch.current
	if a.mediaBatch.closing || token == "" || b == nil || b.Snapshot().Token != token {
		return nil, errors.New("media batch review is no longer available")
	}
	if e := a.waitForEngine(); e != nil {
		return nil, e
	}
	if req.Directory == "" && req.Preset.Directory == "" && req.FolderMode != "category" {
		req.Directory = a.engine.Snapshot().Settings.DownloadDirectory
	}
	if b.Snapshot().State != "submitted" {
		if e := a.validateMediaBatchQueue(req.QueueID); e != nil {
			return nil, e
		}
	}
	receipts, err := b.Confirm(req, func(adm media.BatchAdmission) (string, error) {
		if adm.Direct {
			return a.Add(downloader.AddRequest{Hold: adm.Hold, OperationID: adm.OperationID, URL: adm.Plan.URL, FileName: adm.Plan.FileName, Directory: adm.Directory, Priority: adm.Priority, QueueID: adm.QueueID, DuplicateAction: adm.DuplicateAction})
		}
		arg := downloader.AddRequest{OperationID: adm.OperationID, URL: adm.Plan.URL, FileName: adm.Plan.FileName, Directory: adm.Directory, PublicMedia: true, Priority: adm.Priority, MediaIdentity: adm.Identity, ExpectedMediaBytes: adm.Plan.SizeBytes, DuplicateAction: adm.DuplicateAction, MediaGroupID: adm.GroupID, MediaGroupName: adm.GroupName, MediaGroupIndex: adm.GroupIndex, MediaGroupTotal: adm.GroupTotal}
		if adm.Hold {
			intent, err := heldMediaIntent(media.Result{Formats: []media.Format{adm.Format}}, adm.Plan, adm.Format.ID)
			if err != nil {
				return "", err
			}
			arg.URL, arg.Hold, arg.DeferredMedia = intent.SourceURL, true, &intent
			arg.MediaIdentity = intent.Identity
		}
		return a.Add(arg)
	})
	if err == nil {
		for i := range receipts {
			if receipts[i].JobID != "" {
				if job, e := a.engine.Get(receipts[i].JobID); e == nil {
					receipts[i].FileName = job.FileName
				}
			}
		}
	}
	return receipts, err
}
func (a *App) cancelMediaBatchOnShutdown() {
	a.mediaBatch.mu.Lock()
	a.mediaBatch.closing = true
	b := a.mediaBatch.current
	a.mediaBatch.mu.Unlock()
	if b != nil {
		_ = b.Cancel()
		b.Wait()
	}
}
