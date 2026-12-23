package media

import (
	"errors"
	"golang.org/x/sys/windows"
	"os/exec"
	"syscall"
	"time"
	"unsafe"
)

// Create a suspended, hidden process; it cannot start a child before it is in
// the kill-on-close job. Failure to attach fails closed (for example a host
// with restrictive enclosing-job policy), rather than running uncontained.
func configureCommand(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: windows.CREATE_NO_WINDOW | windows.CREATE_SUSPENDED}
	cmd.WaitDelay = time.Second
}
func startConfigured(cmd *exec.Cmd) (func(), error) {
	job, e := windows.CreateJobObject(nil, nil)
	if e != nil {
		return nil, e
	}
	limits := windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION{}
	limits.BasicLimitInformation.LimitFlags = windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
	if _, e = windows.SetInformationJobObject(job, windows.JobObjectExtendedLimitInformation, uintptr(unsafe.Pointer(&limits)), uint32(unsafe.Sizeof(limits))); e != nil {
		windows.CloseHandle(job)
		return nil, e
	}
	if e = cmd.Start(); e != nil {
		windows.CloseHandle(job)
		return nil, e
	}
	fail := func(e error) (func(), error) {
		cmd.Process.Kill()
		windows.CloseHandle(job)
		_ = cmd.Wait()
		return nil, e
	}
	process, e := windows.OpenProcess(windows.PROCESS_SET_QUOTA|windows.PROCESS_TERMINATE, false, uint32(cmd.Process.Pid))
	if e != nil {
		return fail(e)
	}
	e = windows.AssignProcessToJobObject(job, process)
	windows.CloseHandle(process)
	if e != nil {
		return fail(errors.New("media tool process isolation unavailable"))
	}
	if e = resumeOnlyInitialThread(uint32(cmd.Process.Pid)); e != nil {
		return fail(e)
	}
	return func() { windows.CloseHandle(job) }, nil
}
func resumeOnlyInitialThread(pid uint32) error {
	snap, e := windows.CreateToolhelp32Snapshot(windows.TH32CS_SNAPTHREAD, 0)
	if e != nil {
		return e
	}
	defer windows.CloseHandle(snap)
	entry := windows.ThreadEntry32{Size: uint32(unsafe.Sizeof(windows.ThreadEntry32{}))}
	e = windows.Thread32First(snap, &entry)
	var tid uint32
	for e == nil {
		if entry.OwnerProcessID == pid {
			if tid != 0 {
				return errors.New("unexpected additional media process thread")
			}
			tid = entry.ThreadID
		}
		e = windows.Thread32Next(snap, &entry)
	}
	if !errors.Is(e, windows.ERROR_NO_MORE_FILES) {
		return e
	}
	if tid == 0 {
		return errors.New("suspended media process thread unavailable")
	}
	thread, e := windows.OpenThread(windows.THREAD_SUSPEND_RESUME, false, tid)
	if e != nil {
		return e
	}
	defer windows.CloseHandle(thread)
	count, e := windows.ResumeThread(thread)
	if e != nil || count != 1 {
		return errors.New("could not resume isolated media tool")
	}
	return nil
}
