//go:build !windows

package main

func tryQueueSchedulerMode() bool                                   { return false }
func (a *App) OpenQueueScheduler(_ string, _ string, _ string) bool { return false }
func (a *App) stopQueueScheduler()                                  {}

func (a *App) OpenPropertiesWindow(_, _, _, _ string) bool { return false }
