package collections

import (
	"errors"
	"strings"
	"time"
)

type namedMembership struct {
	Name   string   `json:"name"`
	JobIDs []string `json:"jobIds"`
}

type NamedView struct {
	Name   string   `json:"name"`
	JobIDs []string `json:"jobIds"`
	Count  int      `json:"count"`
}

// Lists user-defined tags/categories without exposing absent history items.
func (s Store) ListDownloadTags(jobs []Job) ([]NamedView, error) { return s.listNamed(jobs, false) }
func (s Store) ListDownloadCategories(jobs []Job) ([]NamedView, error) {
	return s.listNamed(jobs, true)
}
func (s Store) listNamed(jobs []Job, categories bool) ([]NamedView, error) {
	storeMu.Lock()
	state, err := s.load()
	storeMu.Unlock()
	if err != nil {
		return nil, err
	}
	known := map[string]bool{}
	for _, j := range jobs {
		known[j.ID] = true
	}
	groups := state.Tags
	if categories {
		groups = state.Categories
	}
	out := make([]NamedView, 0, len(groups))
	for _, g := range sortedNames(groups) {
		view := NamedView{Name: g.Name, JobIDs: []string{}}
		for _, id := range g.JobIDs {
			if known[id] {
				view.JobIDs = append(view.JobIDs, id)
			}
		}
		view.Count = len(view.JobIDs)
		out = append(out, view)
	}
	return out, nil
}

func existingMembership(groups []namedMembership, name string) int {
	for i, g := range groups {
		if strings.EqualFold(name, g.Name) {
			return i
		}
	}
	return -1
}
func appendUnique(existing []string, wanted []string) []string {
	seen := make(map[string]bool, len(existing)+len(wanted))
	for _, id := range existing {
		seen[id] = true
	}
	for _, id := range wanted {
		if !seen[id] {
			existing = append(existing, id)
			seen[id] = true
		}
	}
	return existing
}
func withoutIDs(existing []string, ids map[string]bool) []string {
	out := existing[:0]
	for _, id := range existing {
		if !ids[id] {
			out = append(out, id)
		}
	}
	return out
}
func pruneEmpty(groups []namedMembership) []namedMembership {
	out := groups[:0]
	for _, g := range groups {
		if len(g.JobIDs) > 0 {
			out = append(out, g)
		}
	}
	return out
}
func validatedJobs(ids []string, jobs []Job) ([]string, error) {
	ids, err := normalizeIDs(ids, maxMemberships)
	if err != nil {
		return nil, err
	}
	if len(ids) == 0 {
		return nil, errors.New("select at least one download")
	}
	known := make(map[string]bool, len(jobs))
	for _, j := range jobs {
		known[j.ID] = true
	}
	for _, id := range ids {
		if !known[id] {
			return nil, errors.New("one or more selected downloads no longer exist")
		}
	}
	return ids, nil
}

// SetDownloadTags adds or removes tag references only, never touches jobs.
// Tags are case-insensitively unique and may coexist on the same job.
func (s Store) SetDownloadTags(jobIDs, tags []string, include bool, jobs []Job) error {
	ids, err := validatedJobs(jobIDs, jobs)
	if err != nil {
		return err
	}
	tags, err = normalizeLabels(tags, 32, false)
	if err != nil {
		return err
	}
	if len(tags) == 0 {
		return errors.New("enter at least one tag")
	}
	storeMu.Lock()
	defer storeMu.Unlock()
	release, err := s.mutationLock()
	if err != nil {
		return err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return err
	}
	idSet := map[string]bool{}
	for _, id := range ids {
		idSet[id] = true
	}
	for _, tag := range tags {
		at := existingMembership(state.Tags, tag)
		if include {
			if at < 0 {
				state.Tags = append(state.Tags, namedMembership{Name: tag, JobIDs: ids})
			} else {
				state.Tags[at].JobIDs = appendUnique(state.Tags[at].JobIDs, ids)
			}
		} else if at >= 0 {
			state.Tags[at].JobIDs = withoutIDs(state.Tags[at].JobIDs, idSet)
		}
	}
	state.Tags = pruneEmpty(state.Tags)
	return s.save(state)
}

// SetDownloadCategory assigns one optional category label per job. Category is
// organization metadata, not the physical file type or folder.
func (s Store) SetDownloadCategory(jobIDs []string, category string, jobs []Job) error {
	ids, err := validatedJobs(jobIDs, jobs)
	if err != nil {
		return err
	}
	category, err = normalizeNamed(category, 80)
	if err != nil {
		return err
	}
	storeMu.Lock()
	defer storeMu.Unlock()
	release, err := s.mutationLock()
	if err != nil {
		return err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return err
	}
	setCategory(&state, ids, category)
	return s.save(state)
}
func setCategory(state *diskState, ids []string, name string) {
	idSet := map[string]bool{}
	for _, id := range ids {
		idSet[id] = true
	}
	for i := range state.Categories {
		if !strings.EqualFold(state.Categories[i].Name, name) {
			state.Categories[i].JobIDs = withoutIDs(state.Categories[i].JobIDs, idSet)
		}
	}
	if name != "" {
		i := existingMembership(state.Categories, name)
		if i < 0 {
			state.Categories = append(state.Categories, namedMembership{Name: name, JobIDs: ids})
		} else {
			state.Categories[i].JobIDs = appendUnique(state.Categories[i].JobIDs, ids)
		}
	}
	state.Categories = pruneEmpty(state.Categories)
}

// ApplyRuleMetadata commits collection, tag and category actions together for
// the created job. The engine is authoritative about creation and this method
// must only run after Add returns a real ID. If this sidecar transaction fails,
// the caller should report an organization warning, not retry the download.
func (s Store) ApplyRuleMetadata(jobID string, d RuleDecision, jobs []Job) error {
	if len(d.CollectionIDs)+len(d.TagNames) == 0 && d.Category == "" {
		return nil
	}
	ids, err := validatedJobs([]string{jobID}, jobs)
	if err != nil {
		return err
	}
	collIDs, err := normalizeIDs(d.CollectionIDs, 64)
	if err != nil {
		return err
	}
	tags, err := normalizeLabels(d.TagNames, 32, false)
	if err != nil {
		return err
	}
	category, err := normalizeNamed(d.Category, 80)
	if err != nil {
		return err
	}
	storeMu.Lock()
	defer storeMu.Unlock()
	release, err := s.mutationLock()
	if err != nil {
		return err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return err
	}
	for _, id := range collIDs {
		if !manualExists(state, id) {
			return errors.New("rule collection no longer exists; organization metadata was not applied")
		}
	}
	for i := range state.Collections {
		if contains(collIDs, state.Collections[i].ID) {
			state.Collections[i].JobIDs = appendUnique(state.Collections[i].JobIDs, ids)
		}
	}
	for _, tag := range tags {
		i := existingMembership(state.Tags, tag)
		if i < 0 {
			state.Tags = append(state.Tags, namedMembership{Name: tag, JobIDs: ids})
		} else {
			state.Tags[i].JobIDs = appendUnique(state.Tags[i].JobIDs, ids)
		}
	}
	if category != "" {
		setCategory(&state, ids, category)
	}
	return s.save(state)
}

const LargeFileBytes int64 = 1 << 30

type VirtualView struct {
	ID           string   `json:"id"`
	Name         string   `json:"name"`
	Kind         string   `json:"kind"`
	Explanation  string   `json:"explanation"`
	JobIDs       []string `json:"jobIds"`
	Count        int      `json:"count"`
	UnknownDates int      `json:"unknownDates"`
	UnknownSizes int      `json:"unknownSizes"`
}

// VirtualCollections uses real terminal timestamps, never guesses a legacy
// completed or failed date from the creation timestamp. Now determines the
// user's local day/week boundary; recently completed means preceding 7 days.
func VirtualCollections(jobs []Job, now time.Time) []VirtualView {
	definitions := []VirtualView{
		{ID: "virtual:large", Name: "Large files", Explanation: "Known total size of 1 GiB or more"},
		{ID: "virtual:today", Name: "Downloaded today", Explanation: "Completed during your local calendar day"},
		{ID: "virtual:recent", Name: "Recently completed", Explanation: "Completed in the preceding 7 days"},
		{ID: "virtual:failed-week", Name: "Failed this week", Explanation: "Failed during your current local Monday–Sunday week"},
		{ID: "virtual:music", Name: "Music", Explanation: "Existing recognized audio file types"},
	}
	for i := range definitions {
		definitions[i].Kind = "virtual"
		definitions[i].JobIDs = []string{}
	}
	local := now.Location()
	y, m, d := now.Date()
	today := time.Date(y, m, d, 0, 0, 0, 0, local)
	week := today.AddDate(0, 0, -((int(today.Weekday()) + 6) % 7))
	recent := now.AddDate(0, 0, -7)
	seen := map[string]bool{}
	for _, j := range jobs {
		if j.ID == "" || seen[j.ID] {
			continue
		}
		seen[j.ID] = true
		if j.Total == nil {
			definitions[0].UnknownSizes++
		} else if *j.Total >= LargeFileBytes {
			definitions[0].JobIDs = append(definitions[0].JobIDs, j.ID)
		}
		if j.Status == "completed" {
			at, err := time.Parse(time.RFC3339, j.CompletedAt)
			if err != nil {
				definitions[1].UnknownDates++
				definitions[2].UnknownDates++
			} else if !at.After(now) {
				if !at.Before(today) {
					definitions[1].JobIDs = append(definitions[1].JobIDs, j.ID)
				}
				if !at.Before(recent) {
					definitions[2].JobIDs = append(definitions[2].JobIDs, j.ID)
				}
			}
		}
		if j.Status == "error" {
			at, err := time.Parse(time.RFC3339, j.FailedAt)
			if err != nil {
				definitions[3].UnknownDates++
			} else if !at.Before(week) && !at.After(now) {
				definitions[3].JobIDs = append(definitions[3].JobIDs, j.ID)
			}
		}
		if FileType(j.FileName) == "music" {
			definitions[4].JobIDs = append(definitions[4].JobIDs, j.ID)
		}
	}
	for i := range definitions {
		definitions[i].Count = len(definitions[i].JobIDs)
	}
	return definitions
}
