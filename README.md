<p align="center">
  <img src="docs/banner.svg" alt="GhostOS — Autonomous Windows OS Operator &amp; Visual Co-Pilot" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/aldxynnn/ghost-os/releases/tag/v1.0.0">
    <img src="https://img.shields.io/badge/release-v1.0.0-38BDF8?style=flat&amp;labelColor=0B0D11" alt="Release v1.0.0" />
  </a>
  <a href="https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml">
    <img src="https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml/badge.svg" alt="CI Status" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-38BDF8?style=flat&amp;labelColor=0B0D11" alt="MIT License" />
  </a>
  <img src="https://img.shields.io/badge/python-3.11%2B-38BDF8?style=flat&amp;labelColor=0B0D11" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/electron-react%20%2B%20ts-38BDF8?style=flat&amp;labelColor=0B0D11" alt="Electron React TypeScript" />
  <img src="https://img.shields.io/badge/bind-127.0.0.1%20only-10B981?style=flat&amp;labelColor=0B0D11" alt="Local-Only Loopback" />
  <img src="https://img.shields.io/badge/safety-HITL%20Gate-F59E0B?style=flat&amp;labelColor=0B0D11" alt="Human-in-the-Loop Safety Gate" />
</p>

<p align="center">
  <a href="https://github.com/aldxynnn/ghost-os/releases/download/v1.0.0/GhostOS-1.0.0-win-x64.exe">
    <img src="https://img.shields.io/badge/Download_Windows_x64-GhostOS--1.0.0--win--x64.exe-38BDF8?style=for-the-badge&amp;logo=windows11&amp;logoColor=0B0D11&amp;labelColor=141821" alt="Download GhostOS v1.0.0 for Windows x64" />
  </a>
  &nbsp;
  <a href="https://github.com/aldxynnn/ghost-os/releases/tag/v1.0.0">
    <img src="https://img.shields.io/badge/All_Assets_%26_Checksums-GitHub_Releases-9CA8BC?style=for-the-badge&amp;logo=github&amp;logoColor=F1F5F9&amp;labelColor=141821" alt="View GitHub Release v1.0.0" />
  </a>
</p>

---

**GhostOS** is a local-first **Autonomous Windows OS Operator & Visual Co-Pilot** engineered for deterministic reliability, minimal LLM token overhead, and strict Human-in-the-Loop safety.

Instead of blindly streaming raw full-screen screenshots to cloud models on every click, GhostOS reads the live **Windows UI Automation (UIA)** Accessibility Tree, compresses it into a deterministic token-lean JSON representation, handles common start-state & pop-up clutter at **zero LLM tokens**, auto-detects locally installed **Ollama** models with zero configuration, pauses before every sensitive or destructive step via an amber **Safety Gate**, and projects precision corner brackets onto your screen through a click-through **Stealth Obsidian** HUD.

---

## Visual Showcase (*Stealth Obsidian*)

> Every screenshot below is captured directly from the compiled Electron production renderer (`Inter Variable` + `JetBrains Mono Variable`, `#0B0D11` / `#141821` obsidian surfaces, `#272E40` hairline borders, `#38BDF8` ice-cyan accent — zero generic neon/purple gradients).

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Floating Command Bar (<code>Alt+Space</code>)</strong><br />
      <sub>Spotlight-style launcher with instant <code>Auto-Act</code> / <code>Co-Pilot AR</code> toggle, live loopback status, active provider chip, and 1-click Quick Presets.</sub>
      <br /><br />
      <img src="docs/screenshots/command-bar.png" alt="GhostOS Floating Command Bar" width="100%" />
    </td>
    <td width="50%" valign="top">
      <strong>Dynamic Pill + Safety Gate Card</strong><br />
      <sub>Auto-shrinks to top-edge telemetry pill with <code>-940t</code> zero-token savings, crimson <code>Esc</code> kill switch, and amber Human-in-the-Loop confirmation (<code>Izinkan</code> / <code>Tolak</code>).</sub>
      <br /><br />
      <img src="docs/screenshots/dynamic-pill-safety-gate.png" alt="GhostOS Dynamic Pill and Safety Gate Card" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Click-Through AR Highlight Overlay</strong><br />
      <sub>Full-screen transparent overlay (<code>setIgnoreMouseEvents</code>) drawing precision corner brackets, crosshair reticle, coordinate readout, and edge-clamped guidance tooltip.</sub>
      <br /><br />
      <img src="docs/screenshots/ar-highlight-overlay.png" alt="GhostOS Click-Through AR Highlight Overlay" width="100%" />
    </td>
    <td width="50%" valign="top">
      <strong>Smart Local Ollama Auto-Detect</strong><br />
      <sub>Probes <code>GET /api/tags</code> automatically, filters embedding models, recommends the best chat model (<code>qwen3:8b ★</code>), and never leaks <code>ghost-mock-v1</code>.</sub>
      <br /><br />
      <img src="docs/screenshots/settings-ollama-autodetect.png" alt="GhostOS Smart Ollama Auto-Detect Settings" width="100%" />
    </td>
  </tr>
</table>

---

## Download `v1.0.0` (Windows One-Click Executable)

No Python or Node.js installation required — the packaged release bundles the Electron **Stealth Obsidian HUD** together with the standalone **PyInstaller `ghost-os-backend.exe` sidecar** (automatically started on launch and terminated cleanly on exit via signed local shutdown token + parent PID watchdog).

1. Open [**GitHub Releases · v1.0.0**](https://github.com/aldxynnn/ghost-os/releases/tag/v1.0.0).
2. Download one of the Windows x64 binaries:
   - **Portable (Single `.exe`, no install)**: [`GhostOS-1.0.0-win-x64.exe`](https://github.com/aldxynnn/ghost-os/releases/download/v1.0.0/GhostOS-1.0.0-win-x64.exe)
   - **Installer (Start Menu & Desktop shortcuts)**: [`GhostOS-1.0.0-Setup-x64.exe`](https://github.com/aldxynnn/ghost-os/releases/download/v1.0.0/GhostOS-1.0.0-Setup-x64.exe) *(check `SHA256SUMS.txt` on the release page)*
3. Double-click to launch. On first run, the compact **Quick Setup** lets you pick **Mock Demo** (offline, 0 quota), **Ollama Lokal** (auto-detected), or **BYOK API Key** (Gemini / OpenAI) — or click **Skip**.

> **Note on Windows SmartScreen**: Unsigned open-source binaries may trigger a SmartScreen warning on first run. Click **More info → Run anyway**, verify against `SHA256SUMS.txt`, or build from source in one command via `.\scripts\build-release.ps1`.

---

## Architecture

```mermaid
flowchart LR
    subgraph HUD["Electron Desktop HUD · Stealth Obsidian"]
        W1["Window 1: Command Bar & Dynamic Pill\n(Alt+Space · Esc Kill Switch · Safety Gate · First-Run Setup)"]
        W2["Window 2: Click-Through AR Overlay\n(setIgnoreMouseEvents · DPI-Mapped Corner Brackets)"]
        SC["SidecarManager\n(Auto-Start · Token Shutdown · Parent Watchdog)"]
        W1 -->|IPC · screenToDipRect| W2
    end

    subgraph API["FastAPI Local Runtime · 127.0.0.1 ONLY (ghost-os-backend.exe)"]
        WS_HUD["/ws/hud\n(Pydantic Discriminated Union)"]
        WS_BR["/ws/bridge\n(DroidPilot Android Protocol)"]
        REST["/health · /api/config · /api/ollama/models"]
    end

    subgraph CORE["Orchestrator Loop · AUTO_ACT & COPILOT_AR"]
        OBS["Observer\nUIA + CompactSerializer + SHA-256 Hash"]
        VIS["Vision Fallback\nmss + Pillow JPEG/WebP"]
        FAST["Zero-Token Reliability Engine\nNormalizer + Popup Interceptor"]
        PLAN["Planner\nMock AI · Local Ollama (Auto-Detect) · Gemini · OpenAI"]
        SAFE["SafetyGuard\nHITL SAFETY_PAUSE + Single-Use Tokens"]
        EXEC["ActionExecutor\nBounds-Checked SendInput (No shell=True)"]
        VER["ActionVerifier\nScreen Diff + Selective Recovery"]

        OBS -->|sparse / canvas / stalled| VIS
        OBS --> FAST
        FAST -->|0-token action| SAFE
        FAST -->|needs reasoning| PLAN
        VIS --> PLAN
        PLAN --> SAFE
        SAFE -->|AUTO_ACT approved| EXEC
        SAFE -->|COPILOT_AR · 0 clicks| WS_HUD
        EXEC --> VER
        VER -->|retry / refocus / scroll / vision| OBS
    end

    ANDROID["DroidPilot Android\n(Future Cross-Device Peer)"]

    SC -.->|Spawn & Lifecycle| API
    W1 <-->|Local WebSocket & REST| API
    API <--> CORE
    WS_BR <-->|Paired Handshake + Sub-Tasks| ANDROID
```

---

## Key Capabilities

| Layer | Capability | Details |
| :--- | :--- | :--- |
| **Dual Modes** | `AUTO_ACT` & `COPILOT_AR` | Autonomous multi-step execution (`Observe → Fast Local → Plan → Safety → Act → Verify`) or pure visual AR guidance with **zero automatic clicks**. |
| **Smart Ollama** | Live `/api/tags` Auto-Detect | Automatically probes `http://localhost:11434/api/tags`, filters out embedding models (`nomic-embed-text`, `bert`), ranks & selects the best installed chat model (`qwen3`, `qwen2.5`, `llama3.x`, etc.), and guards against falling back to `ghost-mock-v1`. |
| **Token Efficiency** | `CompactSerializer` | Compresses Windows UIA trees to minified short-key JSON (`r`, `t`, `b`, `n`), prunes invisible/offscreen noise, masks password values, and computes 4px jitter-tolerant SHA-256 screen & structure hashes. |
| **Vision Fallback** | `mss` + `Pillow` | Captures & downscales compressed JPEG/WebP frames **only** when UIA is empty, canvas/WebView-backed (`Chrome_RenderWidgetHostHWND`), or stalled across repeated diffs. |
| **Zero-Token Engine** | `recovery/` | **Start-State Normalizer** focuses/opens target apps locally (EN + ID aliases, foreground-aware); **Local Popup Interceptor** auto-dismisses benign update/cookie/tip/survey clutter while strictly vetoing sensitive dialogs; **ActionVerifier** runs semantic diffing, cycle detection (`A→B→A→B`), and selective recovery. |
| **Stealth Obsidian UI** | DPI-Resilient Dual HUD | Bundled `Inter Variable` + `JetBrains Mono Variable` fonts, `ResizeObserver`-driven bounds safe at **100%, 125%, and 150% Windows scaling**, skippable **First-Run Quick Setup**, smooth Command Bar ↔ Dynamic Pill morph, subtle AR bracket pulse. |
| **One-Click Packaging** | PyInstaller + `electron-builder` | Standalone `ghost-os-backend.exe` bundled via `extraResources` into `GhostOS-1.0.0-win-x64.exe` (portable) and `GhostOS-1.0.0-Setup-x64.exe` (NSIS installer). |
| **Cross-Device Ready** | `DroidPilotBridgeRouter` | Strictly validated WebSocket schema (`/ws/bridge`) supporting handshake auth, heartbeats, replay-protected sub-task dispatch/progress/result/cancel, and sensitive handoff blocking for future Android delegation. |

---

## Repository Structure

```text
ghost-os/
├── .github/workflows/ci.yml        # Ruff + Pytest (Ubuntu & Windows) + Electron Typecheck & Build
├── .env.example                    # Safe environment template (no real secrets)
├── LICENSE                         # MIT License
├── Makefile                        # Convenience targets
├── package.json                    # Root monorepo & release scripts
├── docs/
│   ├── banner.svg                  # Stealth Obsidian header banner
│   └── screenshots/                # HiDPI PNG showcase gallery (4 states)
├── scripts/
│   ├── setup.ps1                   # One-click Windows environment bootstrapper
│   ├── dev.ps1                     # One-click concurrent launcher (backend + Electron HUD)
│   └── build-release.ps1           # Full PyInstaller + electron-builder Windows release script
├── backend/                        # Python 3.11+ local runtime
│   ├── packaging/                  # PyInstaller spec (`ghost-os-backend.spec`), sidecar entry, version info
│   ├── pyproject.toml
│   ├── src/ghost_os/
│   │   ├── api/server.py           # Local-only FastAPI + /ws/hud + /ws/bridge + /api/ollama/models
│   │   ├── bridge/                 # droidpilot_bridge.py cross-device protocol
│   │   ├── executor/               # action_executor.py (bounds-checked input + shell guard)
│   │   ├── observer/               # uia_observer.py, compact_serializer.py, vision_capture.py
│   │   ├── orchestrator/           # agent_orchestrator.py (AUTO_ACT & COPILOT_AR)
│   │   ├── planner/                # llm_planner.py, mock_planner.py, ollama_discovery.py
│   │   ├── recovery/               # start_state_normalizer, local_popup_interceptor, action_verifier
│   │   ├── safety/                 # safety_guard.py (HITL gate + single-use tokens)
│   │   ├── __main__.py             # Sidecar entry, --self-check, Windows parent-PID watchdog
│   │   ├── config.py               # Loopback enforcement, SecretStr, anti-mock-leak guard
│   │   ├── logging_utils.py        # Automatic credential redaction filter
│   │   └── schemas.py              # Strict Pydantic v2 contracts
│   └── tests/                      # 115 pytest unit & integration tests
└── desktop-hud/                    # Electron + React + TypeScript + Vite + Tailwind CSS
    ├── assets/                     # Multi-resolution Stealth Obsidian icon.ico & icon.png
    ├── electron/                   # main.ts, preload.ts, sidecar.ts (lifecycle & graceful shutdown)
    ├── electron-builder.yml        # Windows portable + NSIS packaging config with extraResources
    ├── index.html                  # Window 1: Floating Command Bar & Dynamic Status Pill
    ├── overlay.html                # Window 2: Full-Screen Click-Through AR Overlay
    └── src/
        ├── components/             # CommandBar, DynamicPill, FirstRunSetup, SafetyGateCard, SettingsPanel, ArOverlayCanvas
        ├── lib/wsClient.ts         # Auto-reconnecting WS client + Ollama discovery helper
        ├── types/protocol.ts       # TypeScript mirrors of backend Pydantic schemas
        └── windows/                # HudApp.tsx & OverlayApp.tsx
```

---

## Run from Source (Windows · Offline Mock Mode — Zero API Key)

### Prerequisites

- **Windows 10 / 11** (64-bit) for live UIA & Electron HUD
- **Python 3.11+**
- **Node.js 20+** (`npm`)

### 1. Clone & Bootstrap

```powershell
git clone https://github.com/aldxynnn/ghost-os.git
cd ghost-os
.\scripts\setup.ps1
```

### 2. Launch Offline Demo (No API Key Required)

```powershell
.\scripts\dev.ps1 -Provider mock
# or: npm run dev:mock
```

Try the 4 built-in **Quick Presets** inside the Command Bar:
1. **Draft Release Notes (`AUTO_ACT`)** — zero-token benign update pop-up interception, Notepad drafting, saving, hash diff verification, and live AR corner brackets.
2. **Guide Settings & Draft (`COPILOT_AR`)** — full click-through AR bounding-box guidance with **zero automatic clicks** (click `Lanjut` in the Dynamic Pill to step forward).
3. **Safety Gate · Delete (`AUTO_ACT`)** — triggers the amber **Safety Gate** confirmation card (`Izinkan` / `Tolak`) before touching `Delete Permanently`.
4. **Safety Gate · Shell (`AUTO_ACT`)** — intercepts `powershell.exe -Command rm -rf ...` and requires explicit approval with a single-use token.

### Build Windows Installer & Portable `.exe` Locally

```powershell
# Ensure PyInstaller is installed (`pip install -e "backend[dev,packaging]"`)
.\scripts\build-release.ps1
# Outputs -> desktop-hud/release/GhostOS-1.0.0-win-x64.exe, GhostOS-1.0.0-Setup-x64.exe, SHA256SUMS.txt
```

### Global Hotkeys

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| **`Alt + Space`** | Global | Toggle centered Spotlight Command Bar (`Ctrl+Shift+Space` fallback if taken) |
| **`Tab`** | Command Bar | Switch between `Auto-Act` and `Co-Pilot AR` |
| **`Enter`** | Command Bar | Execute command or start guided AR session |
| **`Esc`** | **Global while running** | **Emergency Kill Switch** — instantly aborts execution & clears pending approvals |

---

## Local Ollama (Auto-Detected, Keyless) & BYOK Cloud Models

Switch providers live inside **First-Run Quick Setup** or **Settings** (or via `.env`):

- **Ollama Lokal** (no API key required):
  ```powershell
  ollama pull qwen3:8b
  .\scripts\dev.ps1 -Provider ollama
  ```
  Selecting **Ollama Lokal** probes `GET http://localhost:11434/api/tags`, displays all installed chat models with parameter size & quantization in a dropdown, selects the best match automatically, and omits the `Authorization` header.
- **Google Gemini (BYOK)**: `provider=gemini`, `https://generativelanguage.googleapis.com/v1beta/openai`, `gemini-2.5-flash`.
- **OpenAI (BYOK)**: `provider=openai`, `https://api.openai.com/v1`, `gpt-4o-mini`.

> API keys are held in `pydantic.SecretStr` memory only, scrubbed automatically by `SecretRedactingFilter` across all logs and HTTP errors, and **never returned in plaintext** over REST or WebSocket responses.

---

## Safety & Security Model

1. **Local-Only Loopback Binding**: `validate_loopback_host()` strictly permits `127.0.0.1`, `localhost`, or `::1`. Non-loopback bindings (`0.0.0.0`, LAN IPs) raise a fatal startup `ValueError`.
2. **Human-in-the-Loop `SafetyGuard` (`SAFETY_PAUSE`)**: Halts before destructive actions (`delete`, `hapus`, `remove`, `format`, `wipe`), financial transactions (`pay`, `bayar`, `transfer`, `checkout`, `submit order`), external sends (`send`, `kirim`, messaging `Ctrl+Enter`), credentials (`password`, `OTP`, `PIN`, `2FA`, UIA `IsPassword=True`), and dangerous terminal commands (`rm -rf`, `del /f`, `Remove-Item -Recurse`, `format C:`, `diskpart`, `reg delete`, `shutdown`, `curl | bash`, `powershell -EncodedCommand`, `git push --force`, `DROP TABLE`, `Shift+Delete`, `Win+R`).
3. **No Unapproved Raw Shell Execution**: `ActionExecutor` never uses `shell=True`, rejects shell chaining metacharacters (`&&`, `||`, `;`, `|`, `` ` ``, `$(`), and requires a **single-use cryptographic approval token** (`SafetyApprovalRegistry`) issued only after explicit user approval at the Safety Gate.
4. **Safe Coordinate Bounds**: Every mouse click targets the bounding-box center and is validated against active multi-monitor virtual desktop bounds before moving the cursor.
5. **Sensitive Pop-Up Veto**: `LocalPopupInterceptor` refuses to auto-dismiss dialogs referencing deletion, unsaved changes, passwords, payments, UAC elevation, security warnings, or crashes.
6. **Hardened Electron & Sidecar Isolation**: Both HUD windows enforce `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict `Content-Security-Policy` headers. Packaged sidecar shutdown requires a per-session random `X-Ghost-Sidecar-Token` (verified via `hmac.compare_digest`), backed by a Win32 parent-PID watchdog to prevent orphaned processes.
7. **Strict WebSocket Validation**: Every inbound `/ws/hud` and `/ws/bridge` frame is validated via Pydantic v2 discriminated unions; `/ws/bridge` adds constant-time shared-token checks and `message_id` replay protection.

---

## Development & Verification

```powershell
# Backend lint + unit tests (115 tests)
backend\.venv\Scripts\python -m ruff check backend\src backend\tests
backend\.venv\Scripts\python -m pytest backend\tests -v

# Desktop HUD typecheck + production build
npm --prefix desktop-hud run typecheck
npm --prefix desktop-hud run build
```

---

## License

Released under the [MIT License](LICENSE).
