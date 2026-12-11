# GhostOS

An experimental Windows desktop agent using UI Automation and a local LLM.

> **Experimental project.** An exploration of AI agents that operate Windows apps through the Windows UI Automation (UIA) API and a local LLM (Ollama) or BYOK API. Built to learn; not a production app.

[![CI](https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml/badge.svg)](https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-38BDF8)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.11%2B-38BDF8)
![Electron](https://img.shields.io/badge/Electron-React%20%2B%20TS-38BDF8)

**Links:** [Windows `.exe` Releases](https://github.com/aldxynnn/ghost-os/releases) · [Changelog](CHANGELOG.md)

---

**What:** A local-only Windows desktop assistant (Python FastAPI backend + Electron HUD) that reads the active Windows UI Automation tree, plans actions with an LLM (or replays saved steps), and pauses for user confirmation before sensitive actions.

**Why I built it:** To explore how desktop UI automation works on Windows using accessibility trees instead of sending full screenshots on every click, and to test running agents with local models via Ollama.

**Core idea**
- **Read screen → Plan → Act:** Serializes the Windows UIA tree into compact JSON, plans the next click/type/hotkey action via Ollama (`127.0.0.1:11434`) or a cloud API, and verifies the result.
- **Reuse recorded steps without LLM calls:** Records UIA selectors into local JSON skills (`%APPDATA%\GhostOS\skills\`) so repeated tasks run deterministically without calling an LLM.
- **Safety confirmation before risky actions:** Binds strictly to `127.0.0.1`, never uses `shell=True`, and pauses (`SAFETY_PAUSE`) before destructive clicks, financial actions, passwords, or dangerous terminal commands — plus a global `Esc` stop hotkey.

**What I learned**
- Windows DPI scaling (100% / 125% / 150%) and IPv6 `localhost` (`::1`) quirks with local Ollama both cause subtle bugs that only show up on real Windows setups.
- Packaging a Python FastAPI sidecar inside an Electron `.exe` requires clean process-lifecycle handling (shutdown token + parent-PID watchdog) so background processes don't leak.

**How I built this:** AI-assisted development; I designed the local-first architecture, safety checks, and Windows packaging, and tested on Windows 11.

---

## Architecture

```mermaid
flowchart LR
    HUD["Electron Desktop HUD\n(Command Bar + Click-Through Overlay)"] <-->|"127.0.0.1 WS/REST"| API["FastAPI Local Backend (Python)"]
    API --> OBS["Windows UIA Observer"]
    OBS --> PLAN["Skill Replay / Ollama / Cloud LLM"]
    PLAN --> SAFE["SafetyGuard (Manual Approval Gate)"]
    SAFE --> EXEC["Bounds-Checked Input Executor"]
    EXEC --> OBS
```

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Pydantic v2, Windows UI Automation, `mss` / Pillow, PyInstaller
- **Desktop UI:** Electron, React, TypeScript, Vite, Tailwind CSS, `electron-builder`
- **Testing & CI:** Pytest, Ruff, TypeScript checks, GitHub Actions

---

## Getting Started (Windows 10 / 11)

Prerequisites: Python 3.11+, Node.js 20+.

```powershell
git clone https://github.com/aldxynnn/ghost-os.git
cd ghost-os
.\scripts\setup.ps1

# Run offline demo mode (no API key needed)
.\scripts\dev.ps1 -Provider mock

# Or run with local Ollama
ollama pull qwen3:8b
.\scripts\dev.ps1 -Provider ollama
```

Pre-built Windows `.exe` binaries are also attached under [GitHub Releases](https://github.com/aldxynnn/ghost-os/releases).

---

## Testing

```powershell
backend\.venv\Scripts\python -m ruff check backend\src backend\tests
backend\.venv\Scripts\python -m pytest backend\tests -v
npm --prefix desktop-hud run typecheck
npm --prefix desktop-hud run build
```

---

## Extras / Experimental Features

Additional experiments included in this repo beyond the core UIA agent loop:

- **Click-through visual overlay:** Highlights target controls and draws cursor paths during `AUTO_ACT` or click-free `COPILOT_AR` guidance mode.
- **Session replay drawer:** Saves step timelines to `%APPDATA%\GhostOS\history\` so past runs can be scrubbed or saved as skills.
- **Voice input & mid-flight replan (`Alt+V`):** Web Speech API dictation and mid-run steering with text fallback.
- **Multiple HUD themes:** Three switchable themes synced between the command bar and overlay window.
- **Cross-device bridge (`GhostOS ↔ DroidPilot`):** Optional loopback WebSocket bridge over `adb forward` to hand off tasks to the companion Android experiment ([DroidPilot](https://github.com/aldxynnn/DroidPilot)) with remote safety confirmation mirroring.

<details>
<summary>Screenshots</summary>

![Command Bar](docs/screenshots/command-bar.png)
![Safety Gate](docs/screenshots/dynamic-pill-safety-gate.png)

</details>

---

## License

MIT — see [LICENSE](LICENSE).
