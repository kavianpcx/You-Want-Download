package collections

import (
	"errors"
	"fmt"
	"net"
	"net/url"
	"path"
	"path/filepath"
	"sort"
	"strings"
	"unicode/utf8"
)

const maxSmartRules = 200

// A rule ANDs its non-empty fields, using OR within each list. Unknown size,
// source or metadata never satisfies a condition that needs that information.
// A domain matches the exact host and its DNS subdomains, not URL substrings.
type SmartRuleMatch struct {
	Extensions       []string `json:"extensions"`
	MediaTypes       []string `json:"mediaTypes"`
	Domains          []string `json:"domains"`
	FilenameContains string   `json:"filenameContains"`
	MinBytes         *int64   `json:"minBytes"`
	MaxBytes         *int64   `json:"maxBytes"`
	Sources          []string `json:"sources"`
	Statuses         []string `json:"statuses"`
	MetadataContains string   `json:"metadataContains"`
}

// SmartRuleAction is data, never a shell or executable command. Presets need
// an actual applying component; unavailable preset actions are warned about,
// never silently presented as applied.
type SmartRuleAction struct {
	Destination   string   `json:"destination"`
	Category      string   `json:"category"`
	TagNames      []string `json:"tagNames"`
	CollectionIDs []string `json:"collectionIds"`
	QueueID       string   `json:"queueId"`
	Priority      string   `json:"priority"`
	PresetID      string   `json:"presetId"`
}

type SmartRule struct {
	ID      string          `json:"id"`
	Name    string          `json:"name"`
	Enabled bool            `json:"enabled"`
	Match   SmartRuleMatch  `json:"match"`
	Action  SmartRuleAction `json:"action"`
}

// RuleContext describes a proposed job. It makes no network requests and
// never persists source URLs, metadata or explicit path values used in preview.
// ExplicitQueue distinguishes 'start now' (empty ID) from no queue preference.
type RuleContext struct {
	URL                 string `json:"url"`
	FileName            string `json:"fileName"`
	Size                *int64 `json:"size"`
	MediaType           string `json:"mediaType"`
	Source              string `json:"source"`
	Status              string `json:"status"`
	Metadata            string `json:"metadata"`
	ExplicitDestination string `json:"explicitDestination"`
	ExplicitQueue       bool   `json:"explicitQueue"`
	QueueID             string `json:"queueId"`
	ExplicitPriority    bool   `json:"explicitPriority"`
	Priority            string `json:"priority"`
}

// RuleDecision shows precisely which ordered rules matched and which rule
// supplied each single-valued field. Collections/tags are unions in rule
// order. Explicit user choices win before rules are evaluated.
type RuleDecision struct {
	MatchedRuleIDs   []string          `json:"matchedRuleIds"`
	MatchedRuleNames []string          `json:"matchedRuleNames"`
	Destination      string            `json:"destination"`
	Category         string            `json:"category"`
	TagNames         []string          `json:"tagNames"`
	CollectionIDs    []string          `json:"collectionIds"`
	QueueID          string            `json:"queueId"`
	Priority         string            `json:"priority"`
	PresetID         string            `json:"presetId"`
	AppliedFields    map[string]string `json:"appliedFields"`
	Warnings         []string          `json:"warnings"`
	Fingerprint      string            `json:"fingerprint"`
	BlockingReason   string            `json:"blockingReason"`
}

func normalizeNamed(s string, max int) (string, error) {
	s = strings.TrimSpace(s)
	if !cleanString(s, max) {
		return "", errors.New("invalid text")
	}
	return s, nil
}
func normalizeLabels(values []string, max int, lower bool) ([]string, error) {
	if len(values) > max {
		return nil, errors.New("too many values")
	}
	out := make([]string, 0, len(values))
	for _, v := range values {
		v, err := normalizeNamed(v, 80)
		if err != nil || v == "" {
			return nil, errors.New("invalid empty or long value")
		}
		if lower {
			v = strings.ToLower(v)
		}
		if !containsFold(out, v) {
			out = append(out, v)
		}
	}
	return out, nil
}
func containsFold(values []string, v string) bool {
	for _, prev := range values {
		if strings.EqualFold(prev, v) {
			return true
		}
	}
	return false
}
func normalizeIDs(ids []string, max int) ([]string, error) {
	if len(ids) > max {
		return nil, errors.New("too many references")
	}
	out := make([]string, 0, len(ids))
	seen := make(map[string]bool, len(ids))
	for _, id := range ids {
		if id == "" || id != strings.TrimSpace(id) || !cleanString(id, 256) {
			return nil, errors.New("invalid reference ID")
		}
		if !seen[id] {
			out = append(out, id)
			seen[id] = true
		}
	}
	return out, nil
}

func normalizeExtensions(in []string) ([]string, error) {
	if len(in) > 64 {
		return nil, errors.New("too many extensions")
	}
	out := []string{}
	for _, v := range in {
		v = strings.TrimPrefix(strings.ToLower(strings.TrimSpace(v)), ".")
		if v == "" || len(v) > 32 || strings.HasPrefix(v, ".") || strings.HasSuffix(v, ".") || strings.Contains(v, "..") {
			return nil, errors.New("invalid filename extension")
		}
		for _, r := range v {
			if !(r >= 'a' && r <= 'z' || r >= '0' && r <= '9' || r == '.' || r == '-' || r == '_') {
				return nil, errors.New("invalid filename extension")
			}
		}
		if !contains(out, v) {
			out = append(out, v)
		}
	}
	return out, nil
}
func normalizeDomains(in []string) ([]string, error) {
	if len(in) > 64 {
		return nil, errors.New("too many domains")
	}
	out := []string{}
	for _, v := range in {
		v = strings.TrimSuffix(strings.ToLower(strings.TrimSpace(v)), ".")
		v = strings.TrimPrefix(v, "*.")
		if v == "" || len(v) > 253 {
			return nil, errors.New("invalid domain")
		}
		if net.ParseIP(v) == nil {
			for _, part := range strings.Split(v, ".") {
				if part == "" || len(part) > 63 || part[0] == '-' || part[len(part)-1] == '-' {
					return nil, errors.New("invalid domain")
				}
				for _, r := range part {
					if !(r >= 'a' && r <= 'z' || r >= '0' && r <= '9' || r == '-') {
						return nil, errors.New("domain must be an ASCII hostname; use its punycode form for international labels")
					}
				}
			}
		}
		if !contains(out, v) {
			out = append(out, v)
		}
	}
	return out, nil
}
func validPriority(v string) bool    { return v == "high" || v == "normal" || v == "low" }
func validDestination(v string) bool { return cleanString(v, 4096) && filepath.IsAbs(v) }

func normalizeSmartRule(r SmartRule) (SmartRule, error) {
	var err error
	r.Name, err = normalizeNamed(r.Name, 80)
	if err != nil || r.Name == "" {
		return SmartRule{}, errors.New("enter a rule name (1–80 characters)")
	}
	m := &r.Match
	m.Extensions, err = normalizeExtensions(m.Extensions)
	if err != nil {
		return SmartRule{}, err
	}
	m.Domains, err = normalizeDomains(m.Domains)
	if err != nil {
		return SmartRule{}, err
	}
	m.MediaTypes, err = normalizeLabels(m.MediaTypes, 32, true)
	if err != nil {
		return SmartRule{}, err
	}
	m.Sources, err = normalizeLabels(m.Sources, 32, true)
	if err != nil {
		return SmartRule{}, err
	}
	m.Statuses, err = normalizeValues(m.Statuses, []string{"new", "queued", "held", "downloading", "paused", "completed", "error", "waiting"})
	if err != nil {
		return SmartRule{}, err
	}
	m.FilenameContains, err = normalizeNamed(m.FilenameContains, 256)
	if err != nil {
		return SmartRule{}, err
	}
	m.MetadataContains, err = normalizeNamed(m.MetadataContains, 256)
	if err != nil {
		return SmartRule{}, err
	}
	if m.MinBytes != nil && *m.MinBytes < 0 || m.MaxBytes != nil && *m.MaxBytes < 0 || m.MinBytes != nil && m.MaxBytes != nil && *m.MinBytes > *m.MaxBytes {
		return SmartRule{}, errors.New("invalid file-size interval")
	}
	if len(m.Extensions)+len(m.Domains)+len(m.MediaTypes)+len(m.Sources)+len(m.Statuses) == 0 && m.FilenameContains == "" && m.MetadataContains == "" && m.MinBytes == nil && m.MaxBytes == nil {
		return SmartRule{}, errors.New("choose at least one match condition")
	}
	a := &r.Action
	if a.Destination != "" && !validDestination(a.Destination) {
		return SmartRule{}, errors.New("rule destination must be an absolute folder")
	}
	a.Category, err = normalizeNamed(a.Category, 80)
	if err != nil {
		return SmartRule{}, err
	}
	a.TagNames, err = normalizeLabels(a.TagNames, 32, false)
	if err != nil {
		return SmartRule{}, err
	}
	a.CollectionIDs, err = normalizeIDs(a.CollectionIDs, 64)
	if err != nil {
		return SmartRule{}, err
	}
	for _, id := range []string{a.QueueID, a.PresetID} {
		if id != "" && (id != strings.TrimSpace(id) || !cleanString(id, 256)) {
			return SmartRule{}, errors.New("invalid action reference")
		}
	}
	if a.Priority != "" && !validPriority(a.Priority) {
		return SmartRule{}, errors.New("unknown priority")
	}
	if a.Destination == "" && a.Category == "" && len(a.TagNames)+len(a.CollectionIDs) == 0 && a.QueueID == "" && a.Priority == "" && a.PresetID == "" {
		return SmartRule{}, errors.New("choose at least one rule action")
	}
	return r, nil
}

func (s Store) ListSmartRules() ([]SmartRule, error) {
	storeMu.Lock()
	defer storeMu.Unlock()
	state, err := s.load()
	if err != nil {
		return nil, err
	}
	out := make([]SmartRule, 0, len(state.SmartRules))
	for _, r := range state.SmartRules {
		r, err = normalizeSmartRule(r)
		if err != nil {
			return nil, err
		}
		out = append(out, r)
	}
	return out, nil
}

func (s Store) SaveSmartRule(input SmartRule) (string, error) {
	r, err := normalizeSmartRule(input)
	if err != nil {
		return "", err
	}
	storeMu.Lock()
	defer storeMu.Unlock()
	release, err := s.mutationLock()
	if err != nil {
		return "", err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return "", err
	}
	for _, id := range r.Action.CollectionIDs {
		if !manualExists(state, id) {
			return "", errors.New("choose existing manual collections")
		}
	}
	at := -1
	for i, old := range state.SmartRules {
		if old.ID == r.ID {
			at = i
		}
		if old.ID != r.ID && strings.EqualFold(old.Name, r.Name) {
			return "", errors.New("a rule with that name already exists")
		}
	}
	if r.ID == "" {
		if len(state.SmartRules) >= maxSmartRules {
			return "", errors.New("smart rule limit reached")
		}
		r.ID, err = newID()
		if err != nil {
			return "", err
		}
		state.SmartRules = append(state.SmartRules, r)
	} else {
		if at < 0 {
			return "", errors.New("smart rule not found")
		}
		state.SmartRules[at] = r
	}
	if err = s.save(state); err != nil {
		return "", err
	}
	return r.ID, nil
}
func (s Store) DeleteSmartRule(id string) error {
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
	for i, r := range state.SmartRules {
		if r.ID == id {
			state.SmartRules = append(state.SmartRules[:i], state.SmartRules[i+1:]...)
			return s.save(state)
		}
	}
	return errors.New("smart rule not found")
}
func (s Store) MoveSmartRule(id string, position int) error {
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
	if position < 0 || position >= len(state.SmartRules) {
		return errors.New("invalid smart-rule position")
	}
	for i, r := range state.SmartRules {
		if r.ID != id {
			continue
		}
		if i == position {
			return nil
		}
		if i < position {
			copy(state.SmartRules[i:position], state.SmartRules[i+1:position+1])
		} else {
			copy(state.SmartRules[position+1:i+1], state.SmartRules[position:i])
		}
		state.SmartRules[position] = r
		return s.save(state)
	}
	return errors.New("smart rule not found")
}

func validateRuleContext(c RuleContext) (RuleContext, string, error) {
	if len(c.URL) > 8192 || !cleanString(c.URL, 8192) {
		return c, "", errors.New("invalid proposed URL")
	}
	u, err := url.Parse(c.URL)
	if err != nil || u.Hostname() == "" || u.User != nil || (u.Scheme != "https" && u.Scheme != "http") {
		return c, "", errors.New("enter a direct HTTP(S) URL")
	}
	if !cleanString(c.FileName, 4096) || !cleanString(c.MediaType, 80) || !cleanString(c.Source, 80) || !cleanString(c.Status, 80) || (!utf8.ValidString(c.Metadata) || utf8.RuneCountInString(c.Metadata) > 32768 || strings.ContainsRune(c.Metadata, 0)) {
		return c, "", errors.New("invalid proposed metadata")
	}
	if c.Size != nil && *c.Size < 0 {
		return c, "", errors.New("invalid proposed file size")
	}
	if c.ExplicitDestination != "" && !validDestination(c.ExplicitDestination) {
		return c, "", errors.New("choose an absolute download folder")
	}
	if c.ExplicitQueue && c.QueueID != "" && !cleanString(c.QueueID, 256) {
		return c, "", errors.New("invalid queue")
	}
	if c.ExplicitPriority && !validPriority(c.Priority) {
		return c, "", errors.New("invalid priority")
	}
	if c.FileName == "" && u.Path != "" {
		c.FileName = path.Base(u.Path)
		if c.FileName == "/" || c.FileName == "." {
			c.FileName = ""
		}
	}
	c.Status = strings.ToLower(strings.TrimSpace(c.Status))
	if c.Status == "" {
		c.Status = "new"
	}
	if c.Status == "failed" {
		c.Status = "error"
	}
	c.MediaType = strings.ToLower(strings.TrimSpace(c.MediaType))
	c.Source = strings.ToLower(strings.TrimSpace(c.Source))
	c.Status = strings.ToLower(strings.TrimSpace(c.Status))
	return c, strings.TrimSuffix(strings.ToLower(u.Hostname()), "."), nil
}
func matchesSmart(m SmartRuleMatch, c RuleContext, host string) bool {
	if len(m.Extensions) > 0 {
		match := false
		name := strings.ToLower(c.FileName)
		for _, v := range m.Extensions {
			if strings.HasSuffix(name, "."+v) {
				match = true
				break
			}
		}
		if !match {
			return false
		}
	}
	if len(m.Domains) > 0 {
		match := false
		for _, v := range m.Domains {
			if host == v || net.ParseIP(v) == nil && strings.HasSuffix(host, "."+v) {
				match = true
				break
			}
		}
		if !match {
			return false
		}
	}
	if len(m.MediaTypes) > 0 && !contains(m.MediaTypes, c.MediaType) || len(m.Sources) > 0 && !contains(m.Sources, c.Source) {
		return false
	}
	if len(m.Statuses) > 0 && !contains(m.Statuses, c.Status) && !(contains(m.Statuses, "waiting") && (c.Status == "held" || c.Status == "queued" || c.Status == "paused")) {
		return false
	}
	if m.FilenameContains != "" && !strings.Contains(strings.ToLower(c.FileName), strings.ToLower(m.FilenameContains)) {
		return false
	}
	if m.MetadataContains != "" && !strings.Contains(strings.ToLower(c.Metadata), strings.ToLower(m.MetadataContains)) {
		return false
	}
	if m.MinBytes != nil && (c.Size == nil || *c.Size < *m.MinBytes) || m.MaxBytes != nil && (c.Size == nil || *c.Size > *m.MaxBytes) {
		return false
	}
	return true
}

// PreviewSmartRules evaluates in persisted order, no files created and no jobs
// modified. The caller supplies existing queue IDs and supported preset IDs;
// stale/unsupported destinations are not silently applied. Preview is also the
// rule tester: proposed sample metadata can be passed without adding a job.
func (s Store) PreviewSmartRules(context RuleContext, queueIDs, presetIDs []string) (RuleDecision, error) {
	c, host, err := validateRuleContext(context)
	if err != nil {
		return RuleDecision{}, err
	}
	storeMu.Lock()
	state, err := s.load()
	storeMu.Unlock()
	if err != nil {
		return RuleDecision{}, err
	}
	d := RuleDecision{MatchedRuleIDs: []string{}, MatchedRuleNames: []string{}, TagNames: []string{}, CollectionIDs: []string{}, AppliedFields: map[string]string{}, Warnings: []string{}}
	if c.ExplicitDestination != "" {
		d.Destination = c.ExplicitDestination
		d.AppliedFields["destination"] = "explicit"
	}
	if c.ExplicitQueue {
		if c.QueueID != "" && !contains(queueIDs, c.QueueID) {
			return RuleDecision{}, errors.New("selected queue no longer exists")
		}
		d.QueueID = c.QueueID
		d.AppliedFields["queueId"] = "explicit"
	}
	if c.ExplicitPriority {
		d.Priority = c.Priority
		d.AppliedFields["priority"] = "explicit"
	}
	set := func(key, value string, dst *string, id string) {
		if value != "" && d.AppliedFields[key] == "" {
			*dst = value
			d.AppliedFields[key] = id
		}
	}
	for _, raw := range state.SmartRules {
		r, err := normalizeSmartRule(raw)
		if err != nil {
			return RuleDecision{}, err
		}
		if !r.Enabled || !matchesSmart(r.Match, c, host) {
			continue
		}
		d.MatchedRuleIDs = append(d.MatchedRuleIDs, r.ID)
		d.MatchedRuleNames = append(d.MatchedRuleNames, r.Name)
		a := r.Action
		set("destination", a.Destination, &d.Destination, r.ID)
		set("category", a.Category, &d.Category, r.ID)
		set("priority", a.Priority, &d.Priority, r.ID)
		if a.QueueID != "" && d.AppliedFields["queueId"] == "" {
			if contains(queueIDs, a.QueueID) {
				set("queueId", a.QueueID, &d.QueueID, r.ID)
			} else {
				d.Warnings = append(d.Warnings, fmt.Sprintf("Rule %q refers to a queue that no longer exists; no queue assigned by that rule", r.Name))
				d.AppliedFields["queueId"] = "unavailable"
			}
		}
		if a.PresetID != "" && d.AppliedFields["presetId"] == "" {
			if contains(presetIDs, a.PresetID) {
				set("presetId", a.PresetID, &d.PresetID, r.ID)
			} else {
				d.Warnings = append(d.Warnings, fmt.Sprintf("Rule %q refers to an unavailable preset; no preset applied", r.Name))
				d.AppliedFields["presetId"] = "unavailable"
			}
		}
		for _, tag := range a.TagNames {
			if !containsFold(d.TagNames, tag) {
				d.TagNames = append(d.TagNames, tag)
			}
		}
		for _, id := range a.CollectionIDs {
			if !manualExists(state, id) {
				d.Warnings = append(d.Warnings, fmt.Sprintf("Rule %q refers to a missing manual collection", r.Name))
				continue
			}
			if !contains(d.CollectionIDs, id) {
				d.CollectionIDs = append(d.CollectionIDs, id)
			}
		}
	}
	return d, nil
}
func manualExists(state diskState, id string) bool {
	for _, c := range state.Collections {
		if c.ID == id && c.Kind == Manual {
			return true
		}
	}
	return false
}

// validateAutomationState also protects the original collection mutations
// from overwriting malformed rule/tag data loaded from the same atomic file.
func validateAutomationState(state diskState, count int) error {
	if len(state.SmartRules) > maxSmartRules {
		return errors.New("too many smart rules")
	}
	ids := map[string]bool{}
	for i, r := range state.SmartRules {
		if r.ID == "" || !cleanString(r.ID, 256) || ids[r.ID] {
			return errors.New("invalid or duplicate smart-rule ID")
		}
		ids[r.ID] = true
		if normalized, err := normalizeSmartRule(r); err != nil || normalized.Name != r.Name {
			return errors.New("invalid stored smart rule")
		}
		for _, prev := range state.SmartRules[:i] {
			if strings.EqualFold(prev.Name, r.Name) {
				return errors.New("duplicate smart-rule name")
			}
		}
	}
	categoryOwners := map[string]bool{}
	for kind, groups := range [][]namedMembership{state.Tags, state.Categories} {
		if len(groups) > maxCollections {
			return errors.New("too many tags or categories")
		}
		for i, g := range groups {
			n, err := normalizeNamed(g.Name, 80)
			if err != nil || n == "" || n != g.Name {
				return errors.New("invalid stored tag/category")
			}
			for _, prev := range groups[:i] {
				if strings.EqualFold(prev.Name, g.Name) {
					return errors.New("duplicate stored tag/category")
				}
			}
			ids, err := normalizeIDs(g.JobIDs, maxMemberships)
			if err != nil || len(ids) != len(g.JobIDs) {
				return errors.New("invalid tag/category membership")
			}
			if kind == 1 {
				for _, id := range ids {
					if categoryOwners[id] {
						return errors.New("one download cannot have multiple category labels")
					}
					categoryOwners[id] = true
				}
			}
			count += len(ids)
			if count > maxMemberships {
				return errors.New("too many stored memberships")
			}
		}
	}
	return nil
}

// sortedNames provides stable display order independently of persisted
// membership insertion order.
func sortedNames(groups []namedMembership) []namedMembership {
	out := append([]namedMembership(nil), groups...)
	sort.SliceStable(out, func(i, j int) bool { return strings.ToLower(out[i].Name) < strings.ToLower(out[j].Name) })
	return out
}
