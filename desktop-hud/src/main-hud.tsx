import React from 'react';
import ReactDOM from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource-variable/jetbrains-mono';
import '@/styles/globals.css';
import { HudApp } from '@/windows/HudApp';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <HudApp />
  </React.StrictMode>
);
