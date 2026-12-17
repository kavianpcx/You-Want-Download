package main

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestCompletedPropertiesTargetUsesOnlyExistingRegularRecordedFile(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "Project - گزارش.pdf")
	data := []byte("fixture")
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
	size := int64(len(data))
	valid := downloader.Job{FileName: filepath.Base(path), Directory: dir, Target: path, Status: "completed", Total: &size}
	if got, err := completedPropertiesTarget(&valid); err != nil || got != path {
		t.Fatalf("valid unicode file: %q, %v", got, err)
	}

	small := int64(1)
	for name, edit := range map[string]func(*downloader.Job){
		"incomplete": func(j *downloader.Job) { j.Status = "paused" },
		"wrong-size": func(j *downloader.Job) { j.Total = &small },
		"directory": func(j *downloader.Job) {
			j.FileName, j.Target, j.Directory = filepath.Base(dir), dir, filepath.Dir(dir)
		},
		"mismatched-record": func(j *downloader.Job) { j.Directory = t.TempDir() },
		"missing": func(j *downloader.Job) {
			j.FileName, j.Target = "absent.txt", filepath.Join(dir, "absent.txt")
		},
		"alternate-stream": func(j *downloader.Job) {
			j.FileName += ":hidden"
			j.Target = filepath.Join(dir, j.FileName)
		},
		"relative": func(j *downloader.Job) { j.Target = j.FileName },
	} {
		t.Run(name, func(t *testing.T) {
			job := valid
			edit(&job)
			if got, err := completedPropertiesTarget(&job); err == nil || got != "" {
				t.Fatalf("could hand unsafe/unavailable target to the Shell: %q, %v", got, err)
			}
		})
	}
	t.Run("symlink", func(t *testing.T) {
		link := filepath.Join(dir, "alias.pdf")
		if err := os.Symlink(path, link); err != nil {
			t.Skip("symlink creation unavailable")
		}
		job := valid
		job.Target, job.FileName = link, filepath.Base(link)
		if got, err := completedPropertiesTarget(&job); err == nil || got != "" {
			t.Fatalf("could hand symlink to the Shell: %q, %v", got, err)
		}
	})
}
