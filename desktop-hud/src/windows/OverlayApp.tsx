import React, { useEffect, useState } from 'react';
import { ArOverlayCanvas } from '@/components/ArOverlayCanvas';
import {
  THEME_STORAGE_KEY,
  applyThemeToDocument,
  isThemeId,
  loadSavedTheme,
} from '@/lib/themes';
import type { HighlightPayload, ThemeId } from '@/types/protocol';

const EMPTY_HIGHLIGHT: HighlightPayload = {
  visible: false,
  rect: null,
  prev_rect: null,
  label: '',
  instruction: '',
  step_index: 0,
  total_steps: null,
  variant: 'active',
  target_ref: null,
  action: null,
  action_badge: '',
  action_seq: 0,
  is_skill_replay: false,
  window_title: '',
};

export const OverlayApp: React.FC = () => {
  const [highlight, setHighlight] = useState<HighlightPayload>(EMPTY_HIGHLIGHT);
  const [theme, setTheme] = useState<ThemeId>(() => loadSavedTheme());

  useEffect(() => {
    applyThemeToDocument(theme);
  }, [theme]);

  useEffect(() => {
    const api = window.ghostAPI;
    if (api?.getTheme) {
      void api.getTheme().then((active) => {
        if (isThemeId(active)) setTheme(active);
      });
    }
    const unsubTheme = api?.onThemeChanged?.((next) => {
      if (isThemeId(next)) setTheme(next);
    });
    const unsubRender = api?.onOverlayRender((payload) => {
      const next = payload ?? EMPTY_HIGHLIGHT;
      if (next.theme && isThemeId(next.theme)) {
        setTheme(next.theme);
      }
      setHighlight(next);
    });
    const onStorage = (e: StorageEvent) => {
      if (e.key === THEME_STORAGE_KEY && isThemeId(e.newValue)) {
        setTheme(e.newValue);
      }
    };
    window.addEventListener('storage', onStorage);
    return () => {
      unsubTheme?.();
      unsubRender?.();
      window.removeEventListener('storage', onStorage);
    };
  }, []);

  return <ArOverlayCanvas highlight={highlight} theme={theme} />;
};
