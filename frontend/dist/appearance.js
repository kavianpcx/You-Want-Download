'use strict';

(() => {
  const themes = new Set(['classic', 'cinema', 'light', 'cute']);
  const languages = new Set(['en', 'fa']);
  const prefKey = 'ywd.appearance.v1';
  const root = document.documentElement;
  let stored;
  try { stored = JSON.parse(localStorage.getItem(prefKey) || '{}'); } catch { stored = {}; }
  const prefs = {
    theme: themes.has(stored?.theme) ? stored.theme : 'classic',
    language: languages.has(stored?.language) ? stored.language : 'en'
  };

  function showTheme() {
    if (prefs.theme === 'classic') delete root.dataset.theme;
    else root.dataset.theme = prefs.theme;
  }

  function showLanguage() {
    root.lang = prefs.language;
    root.dir = 'ltr';
    window.ywdSetLanguage?.(prefs.language);
  }

  function save() {
    try { localStorage.setItem(prefKey, JSON.stringify(prefs)); } catch {}
  }

  // Set the theme before paint to avoid a flash of the default desktop colors.
  showTheme();
  document.addEventListener('DOMContentLoaded', () => {
    const panel = document.getElementById('appearance-settings');
    if (!panel) return;
    for (const [name, value] of [['app-theme', prefs.theme], ['app-language', prefs.language]]) {
      const field = panel.querySelector(`input[name="${name}"][value="${value}"]`);
      if (field) field.checked = true;
    }
    showLanguage();
    panel.addEventListener('change', event => {
      const field = event.target;
      if (!(field instanceof HTMLInputElement) || field.type !== 'radio' || !field.checked) return;
      if (field.name === 'app-theme' && themes.has(field.value)) {
        prefs.theme = field.value;
        showTheme();
      } else if (field.name === 'app-language' && languages.has(field.value)) {
        prefs.language = field.value;
        showLanguage();
      } else return;
      save();
    });
  }, { once: true });
})();
