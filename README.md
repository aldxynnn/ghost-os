# GhostOS

Experimental local-first Windows desktop automation agent using the Windows UI Automation (UIA) API, a FastAPI backend, and an Electron HUD.

> **Experimental project.** Built to explore Windows accessibility-tree automation, local LLM planning via Ollama, and human-in-the-loop safety gates for desktop agents. Not a production app.

[![CI](https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml/badge.svg)](https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-38BDF8)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.11%2B-38BDF8)
![Electron](https://img.shields.io/badge/Electron-React%20%2B%20TS-38BDF8)

**Windows `.exe` Releases:** [GitHub Releases](https://github.com/aldxynnn/ghost-os/releases) · **Changelog:** [CHANGELOG.md](CHANGELOG.md)

---

## Overview & Core Design

Rather than streaming full-screen screenshots to cloud models on every click, GhostOS reads the live **Windows UI Automation (UIA)** tree, compresses it into structured JSON, and pairs deterministic local skill replay with local Ollama or BYOK cloud planning:

- **Local-only runtime & IPv4 Ollama diagnostics:** FastAPI binds strictly to loopback (`127.0.0.1`), probes local Ollama on explicit IPv4 (`127.0.0.1:11434/v1` to avoid Windows IPv6 `::1` localhost failures), and provides connection diagnostics for offline daemons or unpulled models.
- **Semantic skill recording & replay:** Saves recurring UIA workflows (`automation_id` → `role+name` → `name` → coordinate fallback) as local JSON in `%APPDATA%\GhostOS\skills\` so repeated tasks run without calling an LLM, with automatic password-field redaction.
- **Human-in-the-loop `SafetyGuard`:** Pauses (`SAFETY_PAUSE`) with single-use approval tokens before destructive actions, financial operations, external sends, password fields, or dangerous terminal commands — never invokes `shell=True`, validates cursor coordinates against virtual desktop bounds, and supports a global `Esc` stop hotkey.
- **Packaged Electron + Python sidecar lifecycle:** Bundles the FastAPI backend via PyInstaller alongside the Electron HUD (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`), using a per-session shutdown token and Win32 parent-PID watchdog so background processes exit cleanly.

---

## Architecture

```mermaid
flowchart LR
    HUD["Electron Desktop HUD\n(Command Bar + Click-Through Overlay)"] <-->|"127.0.0.1 WS / REST"| API["FastAPI Local Backend (Python)"]
    API --> OBS["Windows UIA Observer + Compact Serializer"]
    OBS --> PLAN["Skill Replay / Local Recovery / Ollama or Cloud LLM"]
    PLAN --> SAFE["SafetyGuard (Manual Approval Gate)"]
    SAFE --> EXEC["Bounds-Checked Input Executor"]
    EXEC --> VER["ActionVerifier (Screen Diff)"] --> OBS
```

---

## Repository Structure

```text
ghost-os/
├── .github/workflows/ci.yml      # Ruff + Pytest (Ubuntu & Windows) + Electron typecheck & build
├── scripts/
│   ├── setup.ps1                 # Windows environment bootstrapper
│   ├── dev.ps1                   # Concurrent launcher (FastAPI backend + Electron HUD)
│   └── build-release.ps1         # PyInstaller + electron-builder Windows packaging
├── backend/                      # Python 3.11+ local runtime
│   ├── packaging/                # PyInstaller spec & sidecar entry
│   ├── src/ghost_os/             # api/, observer/, planner/, recovery/, safety/, executor/,
│   │                             # skills/, orchestrator/, bridge/, mesh/, history.py
│   └── tests/                    # Pytest unit & integration tests
├── desktop-hud/                  # Electron + React + TypeScript + Vite + Tailwind CSS
│   ├── electron/                 # main.ts (IPC, DPI scaling, hotkeys), preload.ts, sidecar.ts
│   └── src/                      # HudApp, OverlayApp, CommandBar, SafetyGate, drawers & themes
└── docs/screenshots/             # Desktop UI screenshots
```

---

## Getting Started & Testing (Windows 10 / 11)

Prerequisites: **Python 3.11+**, **Node.js 20+**.

```powershell
git clone https://github.com/aldxynnn/ghost-os.git
cd ghost-os
.\scripts\setup.ps1

# Launch offline mock demo (no API key required)
.\scripts\dev.ps1 -Provider mock

# Or run with local Ollama
ollama pull qwen3:8b
.\scripts\dev.ps1 -Provider ollama
```

Pre-built portable `.exe` and NSIS installer binaries are attached under [GitHub Releases](https://github.com/aldxynnn/ghost-os/releases).

```powershell
# Backend lint & unit tests
backend\.venv\Scripts\python -m ruff check backend\src backend\tests
backend\.venv\Scripts\python -m pytest backend\tests -v

# Desktop HUD typecheck & build
npm --prefix desktop-hud run typecheck
npm --prefix desktop-hud run build
```

---

## Additional Experiments

Exploratory features built alongside the core Windows UIA loop:

- **Click-through visual overlay:** Draws target bounding boxes and cursor trajectories during `AUTO_ACT` or click-free `COPILOT_AR` guidance mode.
- **Session replay drawer:** Saves step timelines to `%APPDATA%\GhostOS\history\` for scrubbing or saving as reusable skills.
- **Voice input & mid-flight replan (`Alt+V`):** Web Speech API command dictation and mid-run redirection with text fallback.
- **Synced HUD themes:** Three selectable light/dark themes synced across the command bar and overlay window (verified at 100%, 125%, and 150% DPI scaling).
- **Cross-device bridge (`GhostOS ↔ DroidPilot`):** Optional loopback WebSocket bridge over `adb forward` to hand off tasks to the companion Android experiment ([DroidPilot](https://github.com/aldxynnn/DroidPilot)) with remote safety confirmation mirroring and dual-device `Esc` stop.

<details>
<summary>Screenshots</summary>

![Command Bar](docs/screenshots/command-bar.png)
![Safety Gate](docs/screenshots/dynamic-pill-safety-gate.png)

</details>

## License

MIT — see [LICENSE](LICENSE).
