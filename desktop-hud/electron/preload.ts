import { contextBridge, ipcRenderer } from 'electron';

export type HudLayoutMode =
  | 'onboarding'
  | 'command'
  | 'command_settings'
  | 'pill'
  | 'pill_trace'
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
  quitApp: () => void;
  getBackendConfig: () => Promise<RuntimeEndpoints>;
  onEmergencyStop: (callback: (reason: string) => void) => () => void;
  onFocusInput: (callback: () => void) => () => void;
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
