import { contextBridge, ipcRenderer } from 'electron';

export type ThemeId = 'obsidian' | 'carbon' | 'alabaster';

export type HudLayoutMode =
  | 'onboarding'
  | 'command'
  | 'command_settings'
  | 'command_skills'
  | 'command_history'
  | 'pill'
  | 'pill_trace'
  | 'pill_interrupt'
  | 'pill_safety';

export interface RuntimeEndpoints {
  wsUrl: string;
  apiUrl: string;
  port: number;
  packaged: boolean;
}

export interface GhostPreloadAPI {
  setHudLayout: (mode: HudLayoutMode, height?: number) => void;
  setAgentActive: (active: boolean) => void;
  hideHud: () => void;
  updateHighlight: (payload: unknown) => void;
  setTheme: (theme: ThemeId) => void;
  getTheme: () => Promise<ThemeId>;
  quitApp: () => void;
  getBackendConfig: () => Promise<RuntimeEndpoints>;
  onEmergencyStop: (callback: (reason: string) => void) => () => void;
  onFocusInput: (callback: () => void) => () => void;
  onVoiceToggle: (callback: () => void) => () => void;
  onThemeChanged: (callback: (theme: ThemeId) => void) => () => void;
  onOverlayRender: (callback: (payload: unknown) => void) => () => void;
  platform: NodeJS.Platform;
}

const api: GhostPreloadAPI = {
  setHudLayout(mode, height) {
    ipcRenderer.send('ghost:set-hud-layout', { mode, height });
  },
  setAgentActive(active) {
    ipcRenderer.send('ghost:set-agent-active', Boolean(active));
  },
  hideHud() {
    ipcRenderer.send('ghost:hide-hud');
  },
  updateHighlight(payload) {
    ipcRenderer.send('ghost:update-highlight', payload);
  },
  setTheme(theme) {
    ipcRenderer.send('ghost:set-theme', theme);
  },
  getTheme() {
    return ipcRenderer.invoke('ghost:get-theme') as Promise<ThemeId>;
  },
  quitApp() {
    ipcRenderer.send('ghost:quit');
  },
  getBackendConfig() {
    return ipcRenderer.invoke('ghost:get-backend-config') as Promise<RuntimeEndpoints>;
  },
  onEmergencyStop(callback) {
    const listener = (_event: Electron.IpcRendererEvent, reason: string) => {
      callback(String(reason || 'global_hotkey_esc'));
    };
    ipcRenderer.on('ghost:emergency-stop', listener);
    return () => ipcRenderer.removeListener('ghost:emergency-stop', listener);
  },
  onFocusInput(callback) {
    const listener = () => callback();
    ipcRenderer.on('ghost:focus-input', listener);
    return () => ipcRenderer.removeListener('ghost:focus-input', listener);
  },
  onVoiceToggle(callback) {
    const listener = () => callback();
    ipcRenderer.on('ghost:voice-toggle', listener);
    return () => ipcRenderer.removeListener('ghost:voice-toggle', listener);
  },
  onThemeChanged(callback) {
    const listener = (_event: Electron.IpcRendererEvent, theme: ThemeId) => {
      if (theme === 'obsidian' || theme === 'carbon' || theme === 'alabaster') {
        callback(theme);
      }
    };
    ipcRenderer.on('ghost:theme-changed', listener);
    return () => ipcRenderer.removeListener('ghost:theme-changed', listener);
  },
  onOverlayRender(callback) {
    const listener = (_event: Electron.IpcRendererEvent, payload: unknown) => {
      callback(payload);
    };
    ipcRenderer.on('ghost:overlay-render', listener);
    return () => ipcRenderer.removeListener('ghost:overlay-render', listener);
  },
  platform: process.platform,
};

contextBridge.exposeInMainWorld('ghostAPI', api);
