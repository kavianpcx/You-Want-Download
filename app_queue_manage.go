package main

import "errors"

func (a *App) RenameQueue(id, name string) error {
	if a.engine == nil {
		return errors.New("engine not ready")
	}
	return a.engine.RenameQueue(id, name)
}

func (a *App) DeleteQueue(id string) error {
	if a.engine == nil {
		return errors.New("engine not ready")
	}
	return a.engine.DeleteQueue(id)
}
