package downloader

import "time"

const (
	verificationNotRequested = "not_requested"
	verificationVerifying    = "verifying"
	verificationMatch        = "match"
	verificationMismatch     = "mismatch"
	verificationUnavailable  = "unavailable"
)

// Legacy records with the existing durable Verified flag still express a
// successful expected digest test. Do not invent a hash or completion time.
func normalizeVerification(j *Job) {
	if j.SHA256 == "" {
		j.VerificationState = verificationNotRequested
		return
	}
	if j.Verified && j.Status == "completed" {
		j.VerificationState = verificationMatch
		return
	}
	if j.VerificationState == verificationMismatch {
		return
	}
	if j.VerificationState == verificationVerifying && j.Status == "downloading" {
		return
	}
	j.VerificationState = verificationUnavailable
}
func unavailableVerification(j *Job) {
	if j.SHA256 == "" {
		j.VerificationState = verificationNotRequested
	} else {
		j.VerificationState = verificationUnavailable
	}
}
func markVerifiedResult(j *Job, actual string) {
	j.ActualSHA256 = actual
	j.Verified = j.SHA256 != "" && actual == j.SHA256
	if j.Verified {
		j.VerificationState = verificationMatch
	} else {
		unavailableVerification(j)
	}
}
func markCompletedAt(j *Job, now time.Time) {
	if j.CompletedAt == "" {
		j.CompletedAt = now.UTC().Format(time.RFC3339Nano)
	}
}
func markFailedAt(j *Job, now time.Time) {
	j.FailedAt = now.UTC().Format(time.RFC3339Nano)
}
