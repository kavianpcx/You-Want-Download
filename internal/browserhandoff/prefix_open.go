package browserhandoff

import (
	"os"
	"path/filepath"
	"time"
)

// ReadVerifiedStage exposes no path. Scope is native-validated; callers must
// independently rehash the exact stream before recording ownership.
func (v VerifiedHeldPrefix) ReadVerifiedStage(now time.Time, browser BrowserIdentity, id int64, source Candidate, consume func(*os.File) error) error {
	if consume == nil || v.stageFile == "" || v.sealedPin.PrefixSize != v.Size || v.sealedPin.PrefixSHA256 != v.SHA256 || !v.scope.PreparedFor(now, browser, id) || !source.PreparedFor(now, browser, id) ||
		v.scope.URL != source.URL || v.scope.ETag != source.ETag || v.scope.Size != source.Size || v.scope.SHA256 != source.SHA256 {
		return errPrefixUnsupported
	}
	unlock, err := lockPrefixParents(filepath.Dir(v.stageFile))
	if err != nil {
		return err
	}
	defer unlock()
	f, err := openStableBrowserPrefix(v.stageFile)
	if err != nil {
		return err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || info.Size() != v.Size {
		return errPrefixUnsupported
	}
	return consume(f)
}
