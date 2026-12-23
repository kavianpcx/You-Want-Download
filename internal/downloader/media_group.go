package downloader

import (
	"encoding/hex"
	"strings"
	"unicode"
	"unicode/utf8"
)

func validMediaGroup(public bool, id, name string, index, total int) bool {
	if id == "" {
		return name == "" && index == 0 && total == 0
	}
	if !public || len(id) != 32 || strings.ToLower(id) != id || strings.TrimSpace(name) != name || name == "" || len(name) > 1024 || !utf8.ValidString(name) || strings.IndexFunc(name, unicode.IsControl) >= 0 || index < 1 || index > 1000 || total < 1 || total > 1000 {
		return false
	}
	_, err := hex.DecodeString(id)
	return err == nil
}

func mediaGroupCompatible(jobs []*Job, id, name string, index, total int) bool {
	count := 0
	for _, j := range jobs {
		if j == nil || j.MediaGroupID != id {
			continue
		}
		if j.MediaGroupName != name || j.MediaGroupTotal != total || j.MediaGroupIndex == index {
			return false
		}
		count++
	}
	return count < total
}

func validStoredMediaGroup(j *Job, earlier []*Job) bool {
	return validMediaGroup(j.PublicMedia, j.MediaGroupID, j.MediaGroupName, j.MediaGroupIndex, j.MediaGroupTotal) &&
		(j.MediaGroupID == "" || mediaGroupCompatible(earlier, j.MediaGroupID, j.MediaGroupName, j.MediaGroupIndex, j.MediaGroupTotal))
}
