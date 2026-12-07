<p align="center">
  <img src="docs/banner.svg" alt="GhostOS — Autonomous Windows OS Operator &amp; Visual Co-Pilot" width="100%" />
</p>

<p align="center">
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

---

**GhostOS** is a local-first **Autonomous Windows OS Operator & Visual Co-Pilot** engineered for deterministic reliability, minimal LLM token overhead, and strict Human-in-the-Loop safety.

Instead of blindly streaming raw full-screen screenshots to cloud models on every click, GhostOS reads the live **Windows UI Automation (UIA)** Accessibility Tree, compresses it into a deterministic token-lean JSON representation, handles common start-state & pop-up clutter at **zero LLM tokens**, pauses before every sensitive or destructive step via an amber **Safety Gate**, and projects crisp precision corner brackets onto your screen through a click-through **Stealth Obsidian** HUD.

---

## Architecture

```mermaid
flowchart LR
    subgraph HUD["Electron Desktop HUD · Stealth Obsidian"]
        W1["Window 1: Command Bar & Dynamic Pill\n(Alt+Space · Esc Kill Switch · Safety Gate)"]
        W2["Window 2: Click-Through AR Overlay\n(setIgnoreMouseEvents · Corner Brackets)"]
        W1 -->|IPC · DPI-Mapped Rect| W2
    end

    subgraph API["FastAPI Local Runtime · 127.0.0.1:8765 ONLY"]
        WS_HUD["/ws/hud\n(Pydantic Discriminated Union)"]
        WS_BR["/ws/bridge\n(DroidPilot Android Protocol)"]
    end

    subgraph CORE["Orchestrator Loop · AUTO_ACT & COPILOT_AR"]
        OBS["Observer\nUIA + CompactSerializer + SHA-256 Hash"]
        VIS["Vision Fallback\nmss + Pillow JPEG/WebP"]
        FAST["Zero-Token Reliability Engine\nNormalizer + Popup Interceptor"]
        PLAN["Planner\nMock AI · Local Ollama · Gemini · OpenAI"]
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

    W1 <-->|Local WebSocket| WS_HUD
    WS_HUD <--> CORE
    WS_BR <-->|Paired Handshake + Sub-Tasks| ANDROID
```

---

## Key Capabilities

| Layer | Capability | Details |
| :--- | :--- | :--- |
| **Dual Modes** | `AUTO_ACT` & `COPILOT_AR` | Autonomous multi-step execution (`Observe → Fast Local → Plan → Safety → Act → Verify`) or pure visual AR guidance with **zero automatic clicks**. |
| **Token Efficiency** | `CompactSerializer` | Compresses Windows UIA trees to minified short-key JSON (`r`, `t`, `b`, `n`), prunes invisible/offscreen noise, masks password values, and computes 4px jitter-tolerant SHA-256 screen & structure hashes. |
| **Vision Fallback** | `mss` + `Pillow` | Captures & downscales compressed JPEG/WebP frames **only** when UIA is empty, canvas/WebView-backed (`Chrome_RenderWidgetHostHWND`), or stalled across repeated diffs. |
| **Zero-Token Engine** | `recovery/` | **Start-State Normalizer** focuses/opens target apps locally (EN + ID aliases); **Local Popup Interceptor** auto-dismisses benign update/cookie/tip/survey clutter while strictly vetoing sensitive dialogs; **ActionVerifier** runs semantic diffing, cycle detection (`A→B→A→B`), and selective recovery. |
| **Flexible Planners** | OpenAI-Compatible + Mock | Built-in **Mock AI** (100% offline, 0 quota), **Ollama Lokal** (`http://localhost:11434/v1`, **no API key required**), **Gemini**, and **OpenAI** (BYOK). |
| **Stealth Obsidian UI** | Dual-Window Electron HUD | Obsidian `#0B0D11` / `#141821` surfaces, `#252B3B` hairline borders, single ice-cyan `#38BDF8` accent, amber `#F59E0B` Safety Pause card, crimson `#EF4444` Kill Switch. Zero gaudy purple/neon gradients. |
| **Cross-Device Ready** | `DroidPilotBridgeRouter` | Strictly validated WebSocket schema (`/ws/bridge`) supporting handshake auth, heartbeats, replay-protected sub-task dispatch/progress/result/cancel, and sensitive handoff blocking for future Android delegation. |

---

## Repository Structure

```text
ghost-os/
├── .github/workflows/ci.yml        # Ruff + Pytest (Ubuntu & Windows) + Electron Typecheck & Build
├── .env.example                    # Safe environment template (no real secrets)
├── LICENSE                         # MIT License
├── Makefile                        # Optional convenience targets
├── package.json                    # Root monorepo scripts
├── docs/banner.svg                 # Stealth Obsidian header banner
├── scripts/
│   ├── setup.ps1                   # One-click Windows environment bootstrapper
│   └── dev.ps1                     # One-click concurrent launcher (backend + Electron HUD)
├── backend/                        # Python 3.11+ local runtime
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── src/ghost_os/
│   │   ├── api/server.py           # Local-only FastAPI + /ws/hud + /ws/bridge
│   │   ├── bridge/                 # droidpilot_bridge.py cross-device protocol
│   │   ├── executor/               # action_executor.py (bounds-checked input + shell guard)
│   │   ├── observer/               # uia_observer.py, compact_serializer.py, vision_capture.py
│   │   ├── orchestrator/           # agent_orchestrator.py (AUTO_ACT & COPILOT_AR)
│   │   ├── planner/                # llm_planner.py & mock_planner.py
│   │   ├── recovery/               # start_state_normalizer, local_popup_interceptor, action_verifier
│   │   ├── safety/                 # safety_guard.py (HITL gate + single-use tokens)
│   │   ├── config.py               # Loopback enforcement + SecretStr protection
│   │   ├── logging_utils.py        # Automatic credential redaction filter
│   │   └── schemas.py              # Strict Pydantic v2 contracts
│   └── tests/                      # Complete pytest unit & integration test suite
└── desktop-hud/                    # Electron + React + TypeScript + Vite + Tailwind CSS
    ├── electron/                   # main.ts (dual windows, global hotkeys, DPI mapping) & preload.ts
    ├── index.html                  # Window 1: Floating Command Bar & Dynamic Status Pill
    ├── overlay.html                # Window 2: Full-Screen Click-Through AR Overlay
    └── src/
        ├── components/             # CommandBar, DynamicPill, SafetyGateCard, SettingsPanel, ArOverlayCanvas
        ├── lib/wsClient.ts         # Auto-reconnecting local WebSocket client
        ├── types/protocol.ts       # TypeScript mirrors of backend Pydantic schemas
        └── windows/                # HudApp.tsx & OverlayApp.tsx
```

---

## Quick Start (Windows · Offline Mock Mode — Zero API Key)

### Prerequisites

- **Windows 10 / 11** (64-bit) for live UIA & Electron HUD
- **Python 3.11+**
- **Node.js 20+** (`npm`)

### 1. Clone & Bootstrap (One Command)

```powershell
git clone https://github.com/aldxynnn/ghost-os.git
cd ghost-os
.\scripts\setup.ps1
```

### 2. Run Offline Demo (No API Key Required)

```powershell
.\scripts\dev.ps1 -Provider mock
```

Or via npm from the repository root:

```powershell
npm run dev:mock
```

What you can try immediately with the 1-click **Quick Presets** inside the Command Bar:
1. **Draft Release Notes (`AUTO_ACT`)** — demonstrates zero-token benign update pop-up interception, Notepad drafting, saving, hash diff verification, and live AR corner brackets.
2. **Guide Settings & Draft (`COPILOT_AR`)** — demonstrates full click-through AR bounding-box guidance with **zero automatic clicks** (click `Lanjut` in the Dynamic Pill to step forward).
3. **Safety Gate · Delete (`AUTO_ACT`)** — triggers the amber **Safety Gate** confirmation card (`Izinkan` / `Tolak`) before touching `Delete Permanently`.
4. **Safety Gate · Shell (`AUTO_ACT`)** — intercepts `powershell.exe -Command rm -rf ...` and proves execution is blocked unless explicitly approved with a single-use token.

### Global Hotkeys

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| **`Alt + Space`** | Global | Toggle centered Spotlight Command Bar (`Ctrl+Shift+Space` fallback if taken) |
| **`Tab`** | Command Bar | Switch between `Auto-Act` and `Co-Pilot AR` |
| **`Enter`** | Command Bar | Execute command or start guided AR session |
| **`Esc`** | **Global while running** | **Emergency Kill Switch** — instantly aborts execution & clears pending approvals |

---

## Using Local Ollama (Free, Keyless) or BYOK Cloud Models

Switch providers live from the **Settings** button inside the Command Bar (or edit `.env` from `.env.example`):

- **Ollama Lokal** (no API key required):
  ```powershell
  ollama pull qwen2.5:7b-instruct
  .\scripts\dev.ps1 -Provider ollama
  ```
  Endpoint defaults to `http://localhost:11434/v1` and omits the `Authorization` header when `GHOST_API_KEY` is blank.
- **Google Gemini (BYOK)**: `provider=gemini`, endpoint `https://generativelanguage.googleapis.com/v1beta/openai`, model `gemini-2.5-flash`.
- **OpenAI (BYOK)**: `provider=openai`, endpoint `https://api.openai.com/v1`, model `gpt-4o-mini`.

> API keys are held in `pydantic.SecretStr` memory only, scrubbed automatically by `SecretRedactingFilter` across all logs and HTTP errors, and **never returned in plaintext** over REST or WebSocket responses.

---

## Safety & Security Model

GhostOS treats desktop automation as a privileged capability and enforces defense-in-depth at every boundary:

1. **Local-Only Loopback Binding**: `validate_loopback_host()` strictly permits `127.0.0.1`, `localhost`, or `::1`. Any attempt to bind `0.0.0.0` or a LAN IP raises a fatal startup `ValueError`.
2. **Human-in-the-Loop `SafetyGuard` (`SAFETY_PAUSE`)**: Halts execution before:
   - **Destructive UI & data actions**: `delete`, `hapus`, `remove`, `uninstall`, `format`, `wipe`, `reset`, and confirming `Yes`/`OK` inside destructive dialogs.
   - **Financial operations**: `pay`, `bayar`, `transfer`, `checkout`, `submit order`, `place order`, `buy now`.
   - **External communication**: `send`, `kirim`, `reply all`, `publish`, plus `Ctrl+Enter` inside email/chat windows.
   - **Credentials & secrets**: `password`, `kata sandi`, `OTP`, `PIN`, `2FA`, `CVV`, `API key`, and any control marked `IsPassword=True` by Windows UIA.
   - **Dangerous terminal & shell commands**: `rm -rf`, `del /f`, `Remove-Item -Recurse`, `format C:`, `diskpart`, `reg delete`, `shutdown`, `curl | bash`, `powershell -EncodedCommand`, `git push --force`, `DROP TABLE`, `Shift+Delete`, `Win+R`.
3. **No Unapproved Raw Shell Execution**: `ActionExecutor` never uses `shell=True`, rejects shell chaining metacharacters (`&&`, `||`, `;`, `|`, `` ` ``, `$(`), and requires a **single-use cryptographic approval token** (`SafetyApprovalRegistry`) issued only after explicit user approval at the Safety Gate.
4. **Safe Coordinate Bounds**: Every mouse click targets the bounding-box center and is validated against active virtual multi-monitor bounds before moving the cursor.
5. **Sensitive Pop-Up Veto**: `LocalPopupInterceptor` explicitly refuses to auto-dismiss dialogs referencing deletion, unsaved changes, passwords, payments, UAC elevation, security warnings, or crashes.
6. **Hardened Electron Sandbox**: Both HUD windows enforce `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict `Content-Security-Policy` headers. Window 2 applies `setIgnoreMouseEvents(true, { forward: true })`.
7. **Strict WebSocket Validation**: Every inbound `/ws/hud` and `/ws/bridge` frame is validated through Pydantic v2 discriminated unions; `/ws/bridge` adds constant-time shared-token checks and `message_id` replay protection.

---

## Development & Verification

```powershell
# Backend lint + unit tests
backend\.venv\Scripts\python -m ruff check backend\src backend\tests
backend\.venv\Scripts\python -m pytest backend\tests -v

# Desktop HUD typecheck + production build
npm --prefix desktop-hud run typecheck
npm --prefix desktop-hud run build
```

---

## License

Released under the [MIT License](LICENSE).
