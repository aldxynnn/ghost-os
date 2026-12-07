import React, { useEffect, useState } from 'react';
import { ArOverlayCanvas } from '@/components/ArOverlayCanvas';
import type { HighlightPayload } from '@/types/protocol';

const EMPTY_HIGHLIGHT: HighlightPayload = {
  visible: false,
  rect: null,
  label: '',
  instruction: '',
  step_index: 0,
  total_steps: null,
  variant: 'active',
  target_ref: null,
  action: null,
  window_title: '',
};

export const OverlayApp: React.FC = () => {
  const [highlight, setHighlight] = useState<HighlightPayload>(EMPTY_HIGHLIGHT);

  useEffect(() => {
    const api = window.ghostAPI;
    if (!api) return;
    return api.onOverlayRender((payload) => {
      setHighlight(payload ?? EMPTY_HIGHLIGHT);
    });
  }, []);

  return <ArOverlayCanvas highlight={highlight} />;
};
