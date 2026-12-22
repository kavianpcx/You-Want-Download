'use strict';

(() => {
  const themes = new Set(['classic', 'cinema', 'light', 'cute', 'black', 'matrix']);
  const languages = new Set(['en', 'fa', 'es', 'tr', 'ar', 'fr', 'de', 'ja', 'ko', 'zh-Hans']);
  const prefKey = 'ywd.appearance.v1';
  const root = document.documentElement;
  let stored;
  try { stored = JSON.parse(localStorage.getItem(prefKey) || '{}'); } catch { stored = {}; }
  const prefs = {
    theme: themes.has(stored?.theme) ? stored.theme : 'classic',
    language: languages.has(stored?.language) ? stored.language : 'en'
  };

  let saved = {...prefs};

  function showTheme() {
    if (prefs.theme === 'classic') delete root.dataset.theme;
    else root.dataset.theme = prefs.theme;
  }

  function showLanguage() {
    root.lang = prefs.language;
    root.dir = 'ltr';
    window.ywdSetLanguage?.(prefs.language);
  }

  function setFields(panel) {
    for (const [name, value] of [['app-theme', prefs.theme], ['app-language', prefs.language]]) {
      const field = panel?.querySelector(`input[name="${name}"][value="${value}"]`);
      if (field) field.checked = true;
    }
  }

  window.ywdAppearance = {
    syncNative: (api) => Promise.all([api?.SetCompanionTheme?.(saved.theme),api?.SetDownloadNoticeLanguage?.(saved.language),api?.SetCompanionLanguage?.(saved.language)]),
    dirty: () => prefs.theme !== saved.theme || prefs.language !== saved.language,
    themeDirty: () => prefs.theme !== saved.theme,
    languageDirty: () => prefs.language !== saved.language,
    committedTheme: () => saved.theme,
    commit: (scope='all') => {
      const next = {...saved};
      if(scope==='all'||scope==='theme')next.theme=prefs.theme;
      if(scope==='all'||scope==='language')next.language=prefs.language;
      if(next.theme===saved.theme&&next.language===saved.language)return;
      localStorage.setItem(prefKey, JSON.stringify(next));
      saved = next;
      window.dispatchEvent(new Event('ywd-appearance-state'));
    },
    discardTheme: () => {
      prefs.theme=saved.theme;
      setFields(document.getElementById('appearance-settings'));
      showTheme();
      window.dispatchEvent(new Event('ywd-appearance-state'));
    },
    discard: () => {
      if (!window.ywdAppearance.dirty()) return;
      Object.assign(prefs, saved);
      setFields(document.getElementById('appearance-settings'));
      showTheme();
      showLanguage();
      window.dispatchEvent(new Event('ywd-appearance-state'));
    }
  };

  // Set the theme before paint to avoid a flash of the default desktop colors.
  showTheme();
  document.addEventListener('DOMContentLoaded', () => {
    const panel = document.getElementById('appearance-settings');
    if (!panel) return;
    setFields(panel);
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
      window.dispatchEvent(new Event('ywd-settings-draft'));
      window.dispatchEvent(new Event('ywd-appearance-state'));
    });
  }, { once: true });
})();
