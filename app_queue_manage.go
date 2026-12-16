package main


func (a *App) RenameQueue(id, name string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.RenameQueue(id, name)
}

func (a *App) DeleteQueue(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.DeleteQueue(id)
}
