import {
  app,
  BrowserWindow,
  globalShortcut,
  ipcMain,
  Menu,
  nativeImage,
  screen,
  Tray,
  type Rectangle,
} from 'electron';
import path from 'node:path';
import { SidecarManager } from './sidecar';

interface ScreenRect {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

interface HighlightUpdate {
  visible: boolean;
  rect: ScreenRect | null;
  label: string;
  instruction: string;
  step_index: number;
  total_steps: number | null;
  variant: 'active' | 'guide' | 'safety' | 'verified' | 'error';
  target_ref: string | null;
  action: string | null;
  window_title: string;
  mode?: 'AUTO_ACT' | 'COPILOT_AR';
}

type HudLayoutMode =
  | 'onboarding'
  | 'command'
  | 'command_settings'
  | 'pill'
  | 'pill_trace'
  | 'pill_safety';

const DEV_SERVER_URL = process.env.VITE_DEV_SERVER_URL;
const DIST_DIR = path.join(__dirname, '..', 'dist');
const sidecar = new SidecarManager();

let hudWindow: BrowserWindow | null = null;
let overlayWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let isAgentActive = false;
let isKillSwitchRegistered = false;
let currentLayout: HudLayoutMode = 'command';
let overlayOrigin = { x: 0, y: 0, width: 1920, height: 1080 };
let isQuitting = false;
let shutdownComplete = false;

const LAYOUT_DIMENSIONS: Record<
  HudLayoutMode,
  { width: number; height: number; anchor: 'center' | 'top' }
> = {
  onboarding: { width: 700, height: 390, anchor: 'center' },
  command: { width: 700, height: 396, anchor: 'center' },
  command_settings: { width: 700, height: 580, anchor: 'center' },
  pill: { width: 668, height: 70, anchor: 'top' },
  pill_trace: { width: 668, height: 356, anchor: 'top' },
  pill_safety: { width: 668, height: 390, anchor: 'top' },
};

function computeVirtualDesktopBounds(): Rectangle {
  const displays = screen.getAllDisplays();
  if (displays.length === 0) {
    return { x: 0, y: 0, width: 1920, height: 1080 };
  }
  let minX = Number.POSITIVE_INFINITY;
  let minY = Number.POSITIVE_INFINITY;
  let maxX = Number.NEGATIVE_INFINITY;
  let maxY = Number.NEGATIVE_INFINITY;
  for (const d of displays) {
    minX = Math.min(minX, d.bounds.x);
    minY = Math.min(minY, d.bounds.y);
    maxX = Math.max(maxX, d.bounds.x + d.bounds.width);
    maxY = Math.max(maxY, d.bounds.y + d.bounds.height);
  }
  return {
    x: minX,
    y: minY,
    width: Math.max(320, maxX - minX),
    height: Math.max(240, maxY - minY),
  };
}

function positionHudWindow(layout: HudLayoutMode, customHeight?: number): void {
  if (!hudWindow || hudWindow.isDestroyed()) return;
  currentLayout = layout;
  const spec = LAYOUT_DIMENSIONS[layout];
  const cursorPoint = screen.getCursorScreenPoint();
  const display = layout.startsWith('pill')
    ? screen.getPrimaryDisplay()
    : screen.getDisplayNearestPoint(cursorPoint);
  const work = display.workArea;

  // Clamp cleanly for Windows 100%, 125%, and 150% DPI scaling
  const marginX = 24;
  const marginY = 20;
  const width = Math.max(360, Math.min(spec.width, work.width - marginX));
  const maxAllowedHeight = Math.max(220, work.height - marginY);
  const desiredHeight = customHeight ? Math.round(customHeight) : spec.height;
  const targetHeight = Math.max(60, Math.min(desiredHeight, maxAllowedHeight));

  const x = Math.round(work.x + (work.width - width) / 2);
  let y: number;
  if (spec.anchor === 'top') {
    y = Math.round(work.y + 10);
  } else {
    const freeSpace = work.height - targetHeight;
    const topBias = freeSpace > 120 ? freeSpace * 0.28 : freeSpace * 0.5;
    y = Math.round(work.y + Math.max(10, Math.min(topBias, freeSpace - 10)));
  }

  const prev = hudWindow.getBounds();
  if (
    prev.x !== x ||
    prev.y !== y ||
    prev.width !== width ||
    prev.height !== targetHeight
  ) {
    hudWindow.setBounds({ x, y, width, height: targetHeight }, false);
  }
}

function mapPhysicalRectToOverlayDip(rect: ScreenRect): ScreenRect {
  const rawWidth = Math.max(2, rect.right - rect.left);
  const rawHeight = Math.max(2, rect.bottom - rect.top);
  let dip: Rectangle = {
    x: rect.left,
    y: rect.top,
    width: rawWidth,
    height: rawHeight,
  };

  if (process.platform === 'win32' && overlayWindow && !overlayWindow.isDestroyed()) {
    try {
      dip = screen.screenToDipRect(overlayWindow, dip);
    } catch {
      const nearest = screen.getDisplayNearestPoint({ x: rect.left, y: rect.top });
      const sf = nearest.scaleFactor || 1;
      dip = {
        x: Math.round(rect.left / sf),
        y: Math.round(rect.top / sf),
        width: Math.round(rawWidth / sf),
        height: Math.round(rawHeight / sf),
      };
    }
  }

  const localLeft = dip.x - overlayOrigin.x;
  const localTop = dip.y - overlayOrigin.y;
  return {
    left: localLeft,
    top: localTop,
    right: localLeft + dip.width,
    bottom: localTop + dip.height,
  };
}

function createHudWindow(): BrowserWindow {
  const win = new BrowserWindow({
    width: LAYOUT_DIMENSIONS.command.width,
    height: LAYOUT_DIMENSIONS.command.height,
    frame: false,
    transparent: true,
    resizable: false,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    hasShadow: false,
    alwaysOnTop: true,
    skipTaskbar: false,
    backgroundColor: '#00000000',
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      devTools: Boolean(DEV_SERVER_URL),
    },
  });

  win.setAlwaysOnTop(true, 'floating');
  win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

  win.once('ready-to-show', () => {
    positionHudWindow(currentLayout);
    win.show();
    win.focus();
  });

  win.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault();
      if (!isAgentActive) {
        win.hide();
      }
    }
  });

  if (DEV_SERVER_URL) {
    void win.loadURL(`${DEV_SERVER_URL}/index.html`);
  } else {
    void win.loadFile(path.join(DIST_DIR, 'index.html'));
  }

  return win;
}

function createOverlayWindow(): BrowserWindow {
  const virtualBounds = computeVirtualDesktopBounds();
  overlayOrigin = virtualBounds;

  const win = new BrowserWindow({
    x: virtualBounds.x,
    y: virtualBounds.y,
    width: virtualBounds.width,
    height: virtualBounds.height,
    frame: false,
    transparent: true,
    resizable: false,
    movable: false,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    focusable: false,
    hasShadow: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    enableLargerThanScreen: true,
    backgroundColor: '#00000000',
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      devTools: false,
    },
  });

  // Strict click-through guarantee: every mouse click/scroll passes straight to Windows below
  win.setIgnoreMouseEvents(true, { forward: true });
  win.setAlwaysOnTop(true, 'screen-saver');
  win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

  if (DEV_SERVER_URL) {
    void win.loadURL(`${DEV_SERVER_URL}/overlay.html`);
  } else {
    void win.loadFile(path.join(DIST_DIR, 'overlay.html'));
  }

  return win;
}

function syncDisplayBounds(): void {
  if (overlayWindow && !overlayWindow.isDestroyed()) {
    const virtualBounds = computeVirtualDesktopBounds();
    overlayOrigin = virtualBounds;
    overlayWindow.setBounds(virtualBounds, false);
    overlayWindow.setIgnoreMouseEvents(true, { forward: true });
  }
  positionHudWindow(currentLayout);
}

function setEmergencyKillSwitchEnabled(enabled: boolean): void {
  if (enabled === isKillSwitchRegistered) return;
  if (enabled) {
    const ok = globalShortcut.register('Escape', () => {
      if (hudWindow && !hudWindow.isDestroyed()) {
        hudWindow.webContents.send('ghost:emergency-stop', 'global_hotkey_esc');
      }
    });
    if (!ok) {
      globalShortcut.register('Alt+Shift+Escape', () => {
        if (hudWindow && !hudWindow.isDestroyed()) {
          hudWindow.webContents.send('ghost:emergency-stop', 'global_hotkey_alt_shift_esc');
        }
      });
    }
    isKillSwitchRegistered = true;
  } else {
    globalShortcut.unregister('Escape');
    globalShortcut.unregister('Alt+Shift+Escape');
    isKillSwitchRegistered = false;
  }
}

function toggleCommandBar(): void {
  if (!hudWindow || hudWindow.isDestroyed()) return;
  if (isAgentActive) {
    if (!hudWindow.isVisible()) hudWindow.showInactive();
    hudWindow.focus();
    return;
  }
  if (hudWindow.isVisible() && hudWindow.isFocused()) {
    hudWindow.hide();
  } else {
    const nextLayout: HudLayoutMode =
      currentLayout === 'onboarding' || currentLayout.startsWith('command')
        ? currentLayout
        : 'command';
    positionHudWindow(nextLayout);
    hudWindow.show();
    hudWindow.focus();
    hudWindow.webContents.send('ghost:focus-input');
  }
}

function buildStealthTrayIcon(): Electron.NativeImage {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">
    <rect x="2" y="2" width="28" height="28" rx="6" fill="#0B0D11" stroke="#2A3246" stroke-width="2"/>
    <path d="M9 13V9h4M19 9h4v4M23 19v4h-4M13 23H9v-4" stroke="#38BDF8" stroke-width="2.4" fill="none" stroke-linecap="square"/>
    <rect x="14" y="14" width="4" height="4" fill="#38BDF8"/>
  </svg>`;
  return nativeImage.createFromDataURL(
    `data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}`
  );
}

function setupTray(): void {
  tray = new Tray(buildStealthTrayIcon());
  tray.setToolTip(`GhostOS v${app.getVersion()} — Alt+Space to open Command Bar`);
  const menu = Menu.buildFromTemplate([
    { label: 'Toggle Command Bar (Alt+Space)', click: () => toggleCommandBar() },
    {
      label: 'Emergency Stop (Esc)',
      click: () => {
        hudWindow?.webContents.send('ghost:emergency-stop', 'tray_menu');
      },
    },
    { type: 'separator' },
    {
      label: 'Quit GhostOS',
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
  tray.on('click', () => toggleCommandBar());
}

function registerIpcHandlers(): void {
  ipcMain.handle('ghost:get-backend-config', () => sidecar.endpoints);

  ipcMain.on(
    'ghost:set-hud-layout',
    (_event, payload: { mode: HudLayoutMode; height?: number }) => {
      if (!payload || !(payload.mode in LAYOUT_DIMENSIONS)) return;
      positionHudWindow(payload.mode, payload.height);
    }
  );

  ipcMain.on('ghost:set-agent-active', (_event, active: boolean) => {
    isAgentActive = Boolean(active);
    setEmergencyKillSwitchEnabled(isAgentActive);
    if (isAgentActive && hudWindow && !hudWindow.isDestroyed() && !hudWindow.isVisible()) {
      hudWindow.showInactive();
    }
  });

  ipcMain.on('ghost:hide-hud', () => {
    if (!isAgentActive && hudWindow && !hudWindow.isDestroyed()) {
      hudWindow.hide();
    }
  });

  ipcMain.on('ghost:update-highlight', (_event, payload: HighlightUpdate) => {
    if (!overlayWindow || overlayWindow.isDestroyed()) return;
    if (!payload || !payload.visible || !payload.rect) {
      overlayWindow.webContents.send('ghost:overlay-render', {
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
      });
      if (overlayWindow.isVisible()) {
        overlayWindow.hide();
      }
      return;
    }

    const mappedRect = mapPhysicalRectToOverlayDip(payload.rect);
    overlayWindow.setIgnoreMouseEvents(true, { forward: true });
    if (!overlayWindow.isVisible()) {
      overlayWindow.showInactive();
    }
    overlayWindow.webContents.send('ghost:overlay-render', {
      ...payload,
      rect: mappedRect,
      viewport: { width: overlayOrigin.width, height: overlayOrigin.height },
    });
  });

  ipcMain.on('ghost:quit', () => {
    isQuitting = true;
    app.quit();
  });
}

const gotSingleInstanceLock = app.requestSingleInstanceLock();
if (!gotSingleInstanceLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (hudWindow && !hudWindow.isDestroyed()) {
      hudWindow.show();
      hudWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    registerIpcHandlers();
    // In production packaged mode, spin up the local-only ghost-os-backend.exe sidecar first
    await sidecar.start();

    hudWindow = createHudWindow();
    overlayWindow = createOverlayWindow();
    setupTray();

    const registered = globalShortcut.register('Alt+Space', () => {
      toggleCommandBar();
    });
    if (!registered) {
      globalShortcut.register('CommandOrControl+Shift+Space', () => {
        toggleCommandBar();
      });
    }

    screen.on('display-added', syncDisplayBounds);
    screen.on('display-removed', syncDisplayBounds);
    screen.on('display-metrics-changed', syncDisplayBounds);
  });

  app.on('before-quit', (event) => {
    isQuitting = true;
    if (shutdownComplete) return;
    event.preventDefault();
    globalShortcut.unregisterAll();
    void sidecar.stop().finally(() => {
      shutdownComplete = true;
      app.quit();
    });
  });

  app.on('will-quit', () => {
    globalShortcut.unregisterAll();
  });

  app.on('window-all-closed', () => {
    if (process.platform !== 'darwin') {
      app.quit();
    }
  });
}
