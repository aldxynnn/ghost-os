<p align="center">
  <img src="docs/banner.svg" alt="GhostOS — Autonomous Windows OS Operator &amp; Visual Co-Pilot" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/aldxynnn/ghost-os/releases/tag/v2.5.0">
    <img src="https://img.shields.io/badge/release-v2.5.0-38BDF8?style=flat&amp;labelColor=0B0D11" alt="Release v2.5.0" />
  </a>
  <a href="https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml">
    <img src="https://github.com/aldxynnn/ghost-os/actions/workflows/ci.yml/badge.svg" alt="CI Status" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-38BDF8?style=flat&amp;labelColor=0B0D11" alt="MIT License" />
  </a>
  <img src="https://img.shields.io/badge/python-3.11%2B-38BDF8?style=flat&amp;labelColor=0B0D11" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/electron-react%20%2B%20ts-38BDF8?style=flat&amp;labelColor=0B0D11" alt="Electron React TypeScript" />
  <img src="https://img.shields.io/badge/tests-161%20passed-10B981?style=flat&amp;labelColor=0B0D11" alt="161 Pytest Passed" />
  <img src="https://img.shields.io/badge/mesh-DroidPilot%20v3.1-38BDF8?style=flat&amp;labelColor=0B0D11" alt="DroidPilot Mesh Protocol v3.1" />
  <img src="https://img.shields.io/badge/bind-127.0.0.1%20only-10B981?style=flat&amp;labelColor=0B0D11" alt="Local-Only Loopback" />
  <img src="https://img.shields.io/badge/safety-HITL%20Gate-F59E0B?style=flat&amp;labelColor=0B0D11" alt="Human-in-the-Loop Safety Gate" />
</p>

<p align="center">
  <a href="https://github.com/aldxynnn/ghost-os/releases/download/v2.5.0/GhostOS-2.5.0-win-x64.exe">
    <img src="https://img.shields.io/badge/Download_Windows_x64-GhostOS--2.5.0--win--x64.exe-38BDF8?style=for-the-badge&amp;logo=windows11&amp;logoColor=0B0D11&amp;labelColor=141821" alt="Download GhostOS v2.5.0 Portable for Windows x64" />
  </a>
  &nbsp;
  <a href="https://github.com/aldxynnn/ghost-os/releases/tag/v2.5.0">
    <img src="https://img.shields.io/badge/Installer_%26_SHA256SUMS-GitHub_Releases-9CA8BC?style=for-the-badge&amp;logo=github&amp;logoColor=F1F5F9&amp;labelColor=141821" alt="View GitHub Release v2.5.0" />
  </a>
</p>

---

**GhostOS v2.5.0** is a local-first **Autonomous Windows OS Operator & Visual Co-Pilot** with **Cross-Device Autonomous AI Mesh (`GhostOS ↔ DroidPilot v3.1`)**, engineered for deterministic reliability, zero-token skill automation, real-time voice steering, and strict Human-in-the-Loop safety.

Instead of blindly streaming raw full-screen screenshots to cloud models on every click, GhostOS reads the live **Windows UI Automation (UIA)** Accessibility Tree, compresses it into a deterministic token-lean JSON representation, replays recorded **Semantic Skills (`/nama-skill`)** at **zero LLM tokens**, resolves local **Ollama** over hardened IPv4 (`127.0.0.1:11434/v1`) with actionable connection diagnostics, supports **Mid-Flight Voice Interrupt (`Alt+V`)** to steer active runs without restarting, pauses before every sensitive step via an amber **Safety Gate**, and renders **Ghost Cursor** vector telemetry across **3 synchronized precision instrument themes**.

---

## What's New in `v2.5.0` (Cross-Device Mesh)

- **Hardened Ollama IPv4 (`127.0.0.1:11434/v1`) + Test Connection Diagnostics** — Eliminates Windows IPv6 `::1` `localhost` resolution failures across backend & HUD. Includes an actionable **Test Connection** panel (`POST /api/ollama/test`) distinguishing daemon offline (`connection_refused` + `localhost` IPv6 warning), timeout, missing models (`no_models_installed`), unpulled model (`model_not_pulled` with 1-click recommended switch), and embedding-only models, with latency readout.
- **Semantic Skill Recorder & Replay (`ghost_os.skills`)** — Record workflows into human-readable JSON stored locally in `%APPDATA%\GhostOS\skills\` with UIA selector resolution (`automation_id` → `role+name` → `name` → fuzzy) and coordinate fallback. Supports `{{args}}` templates, automatic password field redaction, instant `/nama-skill` slash autocomplete in the Command Bar, and 1-click **Save Skill** from any past session — while **still enforcing SafetyGuard**.
- **Ghost Cursor & Visual Telemetry (Window 2 AR Overlay)** — During `AUTO_ACT`, draws smooth curved SVG quadratic Bézier trajectories from the previous action (`Δ px` readout), dual expanding concentric target ripples, a lock-on Ghost Cursor pointer, and non-overlapping mini action badges (`CLICK`, `TYPE`, `HOTKEY`, `SCROLL`, `· SKILL`) in a strictly click-through overlay (`setIgnoreMouseEvents`).
- **Time-Travel Replay Drawer** — Automatically persists session timelines, phase transitions, token savings, coordinates, and optional vision thumbnails to `%APPDATA%\GhostOS\history\`. Scrub step-by-step with play/pause, clickable phase ticks, a vector coordinate mini-map, live AR overlay preview, and 1-click **Save Skill**.
- **Voice Command & Mid-Flight Interrupt (`Alt+V`)** — Dictate commands in the Command Bar or interrupt an active session in the Dynamic Pill (`replan_task` / `POST /api/replan`) using Web Speech API (`ID` / `EN`) with automatic Web Audio RMS monitor + fast text fallback. Immediately wakes `COPILOT_AR` guidance waits and `SAFETY_PAUSE` prompts to adapt mid-flight without restarting.
- **Multi-Theme Precision Instrument UI (Synced W1 ↔ W2)** — Instant, persistent Theme Switcher with 3 flat high-craft hardware themes (zero generic purple/neon gradients):
  1. **`Stealth Obsidian`** — Default `#0B0D11` matte dark + Ice Cyan `#38BDF8`
  2. **`Carbon Motorsport`** — Matte graphite `#0E1014` + Electric Blue `#2563EB` + Crimson `#E11D48` dual-segment hairline
  3. **`Alabaster Daylight`** — Precision light `#F6F7F9` + high-contrast graphite ink + `#0284C7` cerulean
- **Cross-Device Autonomous AI Mesh (`GhostOS ↔ DroidPilot v3.1`)** — Live loopback WebSocket bridge (`ws://127.0.0.1:8765`), automatic cross-platform `adb forward`, `MeshCoordinator` sequential handoff (`Windows → Android → MESH_ARTIFACT → SharedMeshContext → Windows`), **Global `Esc` Dual-Device Kill Switch**, **Remote Android Safety Gate Mirroring** (`SAFETY_PAUSE` / `GUARDIAN_ALERT` → `APPROVE_SAFETY` / `STOP`), and built-in loopback `MockDroidPilotServer` simulation.

---

## Visual Showcase (*v2.0.0 HiDPI · 1830×1140*)

> Captured directly from the compiled Electron React renderer (`Inter Variable` + `JetBrains Mono Variable`, verified across **100%, 125%, and 150% Windows DPI scaling** on all 3 themes — 54/54 layout checks passed).

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Floating Command Bar + <code>/skill</code> Autocomplete</strong><br />
      <sub>Spotlight launcher (<code>Alt+Space</code>) with <code>Auto-Act</code> / <code>Co-Pilot AR</code> switch, voice mic (<code>Alt+V</code>), Skills &amp; Replay toolbar, and instant <code>/nama-skill</code> filtering.</sub>
      <br /><br />
      <img src="docs/screenshots/command-bar.png" alt="GhostOS v2.0.0 Floating Command Bar with slash skill autocomplete" width="100%" />
    </td>
    <td width="50%" valign="top">
      <strong>Ghost Cursor &amp; Visual Telemetry (<code>AUTO_ACT</code>)</strong><br />
      <sub>Click-through Window 2 overlay rendering curved Bézier vector trail (<code>Δ px</code>), concentric ripples, Ghost Cursor lock-on, <code>CLICK · SKILL</code> badge, and DPI-mapped corner brackets.</sub>
      <br /><br />
      <img src="docs/screenshots/ar-highlight-overlay.png" alt="GhostOS v2.0.0 Ghost Cursor vector trail, ripples, and action badge" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Semantic Skill Recorder &amp; Replay Drawer</strong><br />
      <sub>Live recording (<code>REC</code>) with Windows UIA click capture, manual step composer, selector inspection (<code>#RichEditD2DPT</code>, <code>#btnSaveDraft</code> + coord fallback), and local JSON storage.</sub>
      <br /><br />
      <img src="docs/screenshots/skill-recorder-drawer.png" alt="GhostOS v2.0.0 Semantic Skill Recorder Drawer" width="100%" />
    </td>
    <td width="50%" valign="top">
      <strong>Ollama <code>127.0.0.1</code> Diagnostics &amp; Theme Switcher</strong><br />
      <sub>Real-time 3-theme switcher, IPv4 <code>http://127.0.0.1:11434/v1</code> default, auto-detected chat model dropdown (<code>qwen3:8b ★</code>), and actionable <strong>Test Connection</strong> latency readout.</sub>
      <br /><br />
      <img src="docs/screenshots/settings-ollama-autodetect.png" alt="GhostOS v2.0.0 Settings with Ollama 127.0.0.1 Test Connection and 3-Theme Switcher" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Carbon Motorsport + Time-Travel Replay Drawer</strong><br />
      <sub><code>#0E1014</code> matte graphite with <code>#2563EB</code> Electric Blue &amp; <code>#E11D48</code> Crimson stripe. Scrub saved sessions with play/pause, phase ticks, coordinate vector mini-map, and 1-click <strong>Save Skill</strong>.</sub>
      <br /><br />
      <img src="docs/screenshots/theme-carbon-motorsport.png" alt="GhostOS v2.0.0 Carbon Motorsport theme with Time-Travel Replay Drawer" width="100%" />
    </td>
    <td width="50%" valign="top">
      <strong>Alabaster Daylight · Synced W1 + W2 + Voice Replan</strong><br />
      <sub>Precision light mode (<code>#F6F7F9</code>) synchronized between Window 1 Dynamic Pill (with expanded <code>Alt+V</code> mid-flight replan bar) and Window 2 click-through Ghost Cursor overlay.</sub>
      <br /><br />
      <img src="docs/screenshots/theme-alabaster-daylight.png" alt="GhostOS v2.0.0 Alabaster Daylight theme with synced AR Overlay and Voice Replan bar" width="100%" />
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <strong>Dynamic Pill + Human-in-the-Loop Safety Gate</strong><br />
      <sub>Amber confirmation card (<code>Izinkan</code> / <code>Tolak</code>) halting dangerous terminal commands &amp; destructive UI clicks even during skill replay, paired with <code>Alt+V</code> voice interrupt and global crimson <code>Esc</code> kill switch.</sub>
      <br /><br />
      <p align="center">
        <img src="docs/screenshots/dynamic-pill-safety-gate.png" alt="GhostOS v2.0.0 Dynamic Pill and Human-in-the-Loop Safety Gate Card" width="76%" />
      </p>
    </td>
  </tr>
</table>

---

## Download `v2.5.0` (Windows One-Click Executable)

No Python or Node.js installation required — the packaged release bundles the Electron **Desktop HUD** together with the standalone **PyInstaller `ghost-os-backend.exe` sidecar** (automatically started on launch and terminated cleanly on exit via signed local shutdown token + Win32 parent-PID watchdog).

1. Open [**GitHub Releases · v2.5.0**](https://github.com/aldxynnn/ghost-os/releases/tag/v2.5.0).
2. Download one of the Windows x64 binaries:
   - **Portable (Single `.exe`, no install)**: [`GhostOS-2.5.0-win-x64.exe`](https://github.com/aldxynnn/ghost-os/releases/download/v2.5.0/GhostOS-2.5.0-win-x64.exe)
   - **Installer (Start Menu & Desktop shortcuts)**: [`GhostOS-2.5.0-Setup-x64.exe`](https://github.com/aldxynnn/ghost-os/releases/download/v2.5.0/GhostOS-2.5.0-Setup-x64.exe) *(verify with `SHA256SUMS.txt` on the release page)*
3. Double-click to launch. On first run, **Quick Setup** lets you pick **Mock Demo** (offline, 0 quota), **Ollama Lokal** (`127.0.0.1:11434/v1` auto-detected), or **BYOK API Key** (Gemini / OpenAI) — or click **Skip**.

> **Note on Windows SmartScreen**: Unsigned open-source binaries may trigger a SmartScreen warning on first run. Click **More info → Run anyway**, verify against `SHA256SUMS.txt`, or build from source in one command via `.\scripts\build-release.ps1`.

---

## Architecture

```mermaid
flowchart LR
    subgraph HUD["Electron Desktop HUD · 3 Synced Precision Themes"]
        W1["Window 1: Command Bar & Dynamic Pill\n(Alt+Space · Alt+V Voice · /skill · Replay · Safety Gate)"]
        W2["Window 2: Click-Through AR & Ghost Cursor Overlay\n(setIgnoreMouseEvents · Bézier Vectors · Ripples · Badges)"]
        SC["SidecarManager\n(Auto-Start · Token Shutdown · Parent Watchdog)"]
        W1 -->|IPC · screenToDipRect + Theme Sync| W2
    end

    subgraph API["FastAPI Local Runtime · 127.0.0.1 ONLY (ghost-os-backend.exe)"]
        WS_HUD["/ws/hud\n(start_task · replan_task · safety_response · mesh_status)"]
        WS_BR["/ws/bridge + DroidPilotBridgeClient\n(DroidPilot Mesh Protocol v3.1)"]
        MESH["MeshCoordinator\n(SharedMeshContext · Remote Safety Mirror · Dual Esc)"]
        REST["/health · /api/config · /api/ollama/{models,test}\n/api/skills/* · /api/sessions/* · /api/mesh/*"]
    end

    subgraph CORE["Orchestrator Loop · AUTO_ACT & COPILOT_AR"]
        OBS["Observer\nUIA + CompactSerializer + SHA-256 Hash"]
        VIS["Vision Fallback\nmss + Pillow JPEG/WebP"]
        SKL["Semantic Skills Engine\n%APPDATA%/GhostOS/skills (UIA + Coords)"]
        FAST["Zero-Token Reliability Engine\nNormalizer + Popup Interceptor"]
        PLAN["Planner\nMock AI · Local Ollama (127.0.0.1) · Gemini · OpenAI"]
        SAFE["SafetyGuard\nHITL SAFETY_PAUSE + Single-Use Tokens"]
        EXEC["ActionExecutor\nBounds-Checked SendInput (No shell=True)"]
        VER["ActionVerifier\nScreen Diff + Selective Recovery"]
        HIST["SessionHistoryStore\n%APPDATA%/GhostOS/history"]

        OBS -->|sparse / canvas / stalled| VIS
        OBS --> SKL
        OBS --> FAST
        SKL -->|0-token /skill replay| SAFE
        FAST -->|0-token action| SAFE
        FAST -->|needs reasoning / replan| PLAN
        VIS --> PLAN
        PLAN --> SAFE
        SAFE -->|AUTO_ACT approved| EXEC
        SAFE -->|COPILOT_AR · 0 clicks| WS_HUD
        EXEC --> VER
        VER -->|retry / refocus / scroll / vision| OBS
        VER -.->|snapshot timeline| HIST
    end

    ANDROID["DroidPilot Android v3.1\n(Loopback adb forward · 192-bit Token)"]

    SC -.->|Spawn & Lifecycle| API
    W1 <-->|Local WebSocket & REST| API
    API <--> CORE
    MESH <--> CORE
    WS_BR <-->|PING_MESH · RUN_SKILL · START_MISSION · MESH_ARTIFACT| ANDROID
```

---

## Cross-Device Autonomous AI Mesh (`GhostOS ↔ DroidPilot`)

GhostOS integrates directly with [**DroidPilot Cross-Device Mesh Protocol v3.1**](https://github.com/aldxynnn/DroidPilot) to orchestrate autonomous end-to-end workflows spanning **Windows Desktop (GhostOS)** and **Android (DroidPilot)** over a strictly loopback-only (`127.0.0.1`) authenticated tunnel.

### How Cross-Device Handoff Works

1. **Dispatch (`Windows → Android`)**: Trigger `/mesh <goal>` (or natural Android-intent commands via `Alt+Space` / `Alt+V`). `MeshCoordinator` decomposes the instruction into an Android step (`RUN_SKILL` or `START_MISSION` in `AUTO_ACT` / `COPILOT_GUIDE` / `RESEARCH_COMPARE` mode) and a Windows continuation template.
2. **Artifact Bridge (`MESH_ARTIFACT → SharedMeshContext`)**: When DroidPilot completes its Android task, it emits `MESH_ARTIFACT` containing `summary` and `structuredPayloadJson`. GhostOS populates `SharedMeshContext` variables — `{{android_result}}`, `{{android_top_pick}}`, and `{{android_json}}`.
3. **Desktop Continuation (`Android → Windows`)**: GhostOS renders the Windows step with Android's findings and executes it locally via **Windows UIA + Ghost Cursor**, while surfacing live `Windows → Android → Windows` handoff telemetry and a compact `MESH_ARTIFACT` preview in the HUD.

### 3-Step Pairing Guide (`adb forward` + 192-bit Token + `/mesh`)

1. **Establish the Loopback ADB Tunnel**
   ```powershell
   adb forward tcp:8765 tcp:8765
   # Tip: If GhostOS backend already occupies local port 8765, forward local 8766 -> Android 8765:
   # adb forward tcp:8766 tcp:8765
   ```
   Or skip the terminal completely and click **Auto ADB Forward & Connect** inside the HUD's **Android Mesh** panel (`setup_adb_forward` safely locates `adb` on Windows and Linux without `shell=True`).
2. **Pair with the 192-bit DroidPilot Token**
   - Open the **Android Mesh** pill in the GhostOS Command Bar (`Alt+Space`), verify the loopback port (`127.0.0.1:8765` or `8766`), paste the **192-bit pairing token** from DroidPilot, and connect.
   - GhostOS sends `PING_MESH`, validates `MESH_HANDSHAKE` (`protocolVersion: "3.1"`), and lists all synced Android `availableSkills` (`Android Mesh: Online (<deviceModel> • N Skills)`).
   - *No Emulator handy?* Click **Run Mesh Simulation** to launch an embedded loopback `MockDroidPilotServer` over real WebSockets with a freshly generated 192-bit token.
3. **Run Cross-Device Missions with `/mesh`**
   ```text
   /mesh Compare top NVMe SSD 1TB prices on Android -> Open Notepad and write {{android_top_pick}}
   /mesh skill:42 SSD NVMe 1TB -> Open Notepad and record {{android_result}}
   ```

### Dual-Device Safety Guarantees

- **Global `Esc` Kill Switch (`Windows + Android`)**: Pressing `Esc` anywhere in GhostOS immediately halts Windows automation **and** dispatches an instant `STOP` command to DroidPilot whenever paired.
- **Remote Android Safety Gate Mirroring**: Whenever DroidPilot emits `SAFETY_PAUSE` or `GUARDIAN_ALERT` before a sensitive Android action (checkout, payment, send, delete), GhostOS mirrors an amber **Remote Android Safety Gate Card** directly on your Windows screen so you can click **Approve (`APPROVE_SAFETY`)** or **Cancel (`STOP`)** without ever bypassing `SafetyGuard`.
- **Loopback & Token Isolation**: `validate_droidpilot_endpoint()` strictly rejects non-loopback hosts (`0.0.0.0`, LAN IPs, public domains) and non-`ws://` schemes. The 192-bit pairing token is held in `SecretStr`, registered with `SecretRedactingFilter`, and never written to logs or API status responses.

### Cross-Device Mesh API Endpoints

| Endpoint | Purpose |
| :--- | :--- |
| `GET /api/mesh/status` | Live connection telemetry, `deviceModel`, `protocolVersion`, handoff stage, `last_artifact`, and `pending_safety` |
| `GET /api/mesh/skills` | Synced Android `availableSkills` published during `MESH_HANDSHAKE` |
| `POST /api/mesh/adb-forward` | Cross-platform `adb forward tcp:<port> tcp:<remote_port>` with structured error diagnostics |
| `POST /api/mesh/connect` / `/disconnect` | Pair over loopback `ws://127.0.0.1:<port>` (with optional auto ADB forward) or tear down cleanly |
| `POST /api/mesh/run` / `/simulate` | Execute a live cross-device mission or deterministic loopback `MockDroidPilotServer` simulation |
| `POST /api/mesh/safety` / `/stop` | Mirror `APPROVE_SAFETY` / `STOP` decisions and trigger dual-device emergency stop |

---

## Key Capabilities

| Layer | Capability | Details |
| :--- | :--- | :--- |
| **Dual Modes** | `AUTO_ACT` & `COPILOT_AR` | Autonomous multi-step execution (`Observe → Fast Local / Skill → Plan → Safety → Ghost Cursor Act → Verify`) or pure visual AR guidance with **zero automatic clicks**. |
| **Hardened Ollama** | IPv4 `127.0.0.1` + Diagnostics | Probes `http://127.0.0.1:11434/api/tags` (avoids Windows IPv6 `::1` errors), filters embedding models, ranks best installed chat model (`qwen3`, `qwen2.5`, `llama3.x`), and provides `POST /api/ollama/test` diagnostics distinguishing offline daemon vs unpulled model. |
| **Semantic Skills** | `ghost_os.skills` | Records UIA selectors (`automation_id`, `role`, `name`, `in_dialog`) + coordinate fallbacks to `%APPDATA%\GhostOS\skills\*.json`. Invoke via `/nama-skill [args]` at **0 LLM tokens** with full `SafetyGuard` protection & automatic password masking (`{{input}}`). |
| **Ghost Cursor** | Window 2 Visual Telemetry | Draws smooth quadratic Bézier vectors (`prev_rect → rect`) with `Δ px` distance readout, dual concentric ripples, lock-on cursor reticle, and mini action badges (`CLICK`, `TYPE`, `HOTKEY`) with strict click-through behavior. |
| **Time-Travel Replay** | `SessionHistoryStore` | Persists step timelines, phase transitions, token deltas, coordinates, and optional thumbnails in `%APPDATA%\GhostOS\history\`. Interactive scrubber with play/pause, coordinate mini-map, AR preview, and 1-click **Save Skill**. |
| **Voice & Replan** | `Alt+V` Mid-Flight Interrupt | Web Speech API (`id-ID` / `en-US`) + Web Audio RMS monitor / text fallback. Injects `replan_task` to steer active sessions (unblocking `GUIDING` and `SAFETY_PAUSE`) without restarting `run_id`. |
| **Multi-Theme UI** | 3 Synced Precision Themes | Instant, persistent **Stealth Obsidian**, **Carbon Motorsport**, and **Alabaster Daylight** themes synced across Window 1 (HUD) & Window 2 (AR Overlay) with bundled `Inter Variable` + `JetBrains Mono Variable`, verified at **100%, 125%, and 150% DPI scaling**. |
| **Zero-Token Engine** | `recovery/` | **Start-State Normalizer** focuses/opens target apps locally (EN + ID aliases); **Local Popup Interceptor** dismisses benign clutter while vetoing sensitive dialogs; **ActionVerifier** runs semantic diffs, cycle detection, and selective recovery. |
| **One-Click Packaging** | PyInstaller + `electron-builder` | Standalone `ghost-os-backend.exe` bundled via `extraResources` into `GhostOS-2.5.0-win-x64.exe` (portable) and `GhostOS-2.5.0-Setup-x64.exe` (NSIS installer). |
| **Cross-Device Mesh** | `DroidPilotBridgeClient` + `MeshCoordinator` | Live DroidPilot v3.1 loopback WebSocket client, cross-platform `adb forward`, `SharedMeshContext` (`{{android_result}}`, `{{android_top_pick}}`, `{{android_json}}`), dual-device `Esc` kill switch, Remote Android Safety Gate Mirroring, and deterministic `MockDroidPilotServer` simulation. |

---

## Repository Structure

```text
ghost-os/
├── .github/workflows/ci.yml          # Ruff + Pytest (Ubuntu & Windows) + Electron Typecheck & Build
├── .env.example                      # Safe environment template (127.0.0.1 defaults, no secrets)
├── LICENSE                           # MIT License
├── Makefile                          # Convenience targets
├── package.json                      # Root monorepo & release scripts (v2.5.0)
├── docs/
│   ├── banner.svg                    # Stealth Obsidian v2.5.0 header banner
│   └── screenshots/                  # HiDPI PNG showcase gallery (7 states, 1830×1140)
├── scripts/
│   ├── setup.ps1                     # One-click Windows environment bootstrapper
│   ├── dev.ps1                       # One-click concurrent launcher (backend + Electron HUD)
│   └── build-release.ps1             # Full PyInstaller + electron-builder Windows release script
├── backend/                          # Python 3.11+ local runtime
│   ├── packaging/                    # PyInstaller spec, sidecar entry, v2.5.0 version info
│   ├── pyproject.toml
│   ├── src/ghost_os/
│   │   ├── api/server.py             # Local-only FastAPI + WS + /api/{ollama,skills,sessions,replan,mesh}
│   │   ├── bridge/                   # droidpilot_bridge.py (v3.1 live WS client, adb forward, MockDroidPilotServer)
│   │   ├── mesh/                     # mesh_coordinator.py (Windows <-> Android handoff, SharedContext, dual Esc)
│   │   ├── executor/                 # action_executor.py (bounds-checked input + shell guard)
│   │   ├── observer/                 # uia_observer.py, compact_serializer.py, vision_capture.py
│   │   ├── orchestrator/             # agent_orchestrator.py (AUTO_ACT, COPILOT_AR, skill replay, replan)
│   │   ├── planner/                  # llm_planner.py, mock_planner.py, ollama_discovery.py
│   │   ├── recovery/                 # start_state_normalizer, local_popup_interceptor, action_verifier
│   │   ├── safety/                   # safety_guard.py (HITL gate + single-use tokens)
│   │   ├── skills/                   # models.py, storage.py, recorder.py, replay.py
│   │   ├── history.py                # SessionHistoryStore for Time-Travel Replay Drawer
│   │   ├── __main__.py               # Sidecar entry, --self-check, Windows parent-PID watchdog
│   │   ├── config.py                 # Loopback enforcement, IPv4 Ollama default, SecretStr
│   │   ├── logging_utils.py          # Automatic credential redaction filter
│   │   └── schemas.py                # Strict Pydantic v2 contracts
│   └── tests/                        # 161 pytest unit & integration tests (incl. Mesh v3.1 suite)
└── desktop-hud/                      # Electron + React + TypeScript + Vite + Tailwind CSS
    ├── assets/                       # Multi-resolution Stealth Obsidian icon.ico & icon.png
    ├── electron/                     # main.ts (IPC, Alt+V, theme sync, DPI), preload.ts, sidecar.ts
    ├── electron-builder.yml          # Windows portable + NSIS packaging config
    ├── index.html                    # Window 1: Floating Command Bar & Dynamic Status Pill
    ├── overlay.html                  # Window 2: Full-Screen Click-Through AR & Ghost Cursor Overlay
    └── src/
        ├── components/               # CommandBar, DynamicPill, ArOverlayCanvas, AndroidMeshPanel,
        │                             # MeshHandoffBanner, RemoteSafetyGateCard, SkillsDrawer,
        │                             # TimeTravelDrawer, SettingsPanel, SafetyGateCard, FirstRunSetup
        ├── lib/                      # wsClient.ts, themes.ts, useVoiceCommand.ts
        ├── types/protocol.ts         # TypeScript mirrors of backend Pydantic schemas
        └── windows/                  # HudApp.tsx & OverlayApp.tsx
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

Try the built-in **Quick Presets**, **Skills Recorder**, **Time-Travel Replay**, and **Theme Switcher**:
1. **Draft Release Notes (`AUTO_ACT`)** — zero-token benign update pop-up interception, Notepad drafting, Ghost Cursor vector trail, hash diff verification, and automatic session archiving.
2. **Guide Settings & Draft (`COPILOT_AR`)** — full click-through AR bounding-box guidance with **zero automatic clicks** (click `Lanjut` in the Dynamic Pill to step forward, or press `Alt+V` to replan mid-flight).
3. **Safety Gate · Delete (`AUTO_ACT`)** — triggers the amber **Safety Gate** confirmation card (`Izinkan` / `Tolak`) before touching `Delete Permanently`.
4. **Safety Gate · Shell (`AUTO_ACT`)** — intercepts `powershell.exe -Command rm -rf ...` and requires explicit approval with a single-use token.
5. **Semantic Skills (`/nama-skill`)** — open **Skills** in the Command Bar header (or save a finished session from **Replay**), record steps, then type `/` in the Command Bar to invoke with **0 LLM tokens**.

### Build Windows Installer & Portable `.exe` Locally

```powershell
# Ensure PyInstaller is installed (`pip install -e "backend[dev,packaging]"`)
.\scripts\build-release.ps1
# Outputs -> desktop-hud/release/GhostOS-2.5.0-win-x64.exe, GhostOS-2.5.0-Setup-x64.exe, SHA256SUMS.txt
```

### Global Hotkeys

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| **`Alt + Space`** | Global | Toggle centered Spotlight Command Bar (`Ctrl+Shift+Space` fallback if taken) |
| **`Alt + V`** | Global | Start/stop **Voice Command** (Command Bar) or **Mid-Flight Voice Interrupt / Replan** (Dynamic Pill) |
| **`/`** | Command Bar | Open inline `/mesh` & **Semantic Skill** autocomplete (`/mesh <goal>`, `/nama-skill [args]`) |
| **`Tab`** | Command Bar | Autocomplete top `/mesh` or `/skill` suggestion, or switch between `Auto-Act` and `Co-Pilot AR` |
| **`Enter`** | Command Bar | Execute command, cross-device `/mesh` mission, replay `/skill`, or send mid-flight replan directive |
| **`Esc`** | **Global while running** | **Dual-Device Emergency Kill Switch** — instantly aborts Windows execution & sends `STOP` to DroidPilot |

---

## Local Ollama (IPv4 `127.0.0.1`, Keyless) & BYOK Cloud Models

Switch providers live inside **First-Run Quick Setup** or **Settings** (or via `.env`):

- **Ollama Lokal** (no API key required, IPv4 loopback default to prevent Windows `::1` failures):
  ```powershell
  ollama pull qwen3:8b
  .\scripts\dev.ps1 -Provider ollama
  ```
  Selecting **Ollama Lokal** probes `GET http://127.0.0.1:11434/api/tags`, displays all installed chat models with parameter size & quantization in a dropdown, selects the best match automatically, omits the `Authorization` header, and exposes a **Test Connection** button (`POST /api/ollama/test`) with clear remediation hints (e.g., daemon stopped vs model not yet pulled vs `localhost` IPv6 warning).
- **Google Gemini (BYOK)**: `provider=gemini`, `https://generativelanguage.googleapis.com/v1beta/openai`, `gemini-2.5-flash`.
- **OpenAI (BYOK)**: `provider=openai`, `https://api.openai.com/v1`, `gpt-4o-mini`.

> API keys are held in `pydantic.SecretStr` memory only, scrubbed automatically by `SecretRedactingFilter` across all logs and HTTP errors, and **never returned in plaintext** over REST or WebSocket responses.

---

## Safety & Security Model

1. **Local-Only Loopback Binding**: `validate_loopback_host()` strictly permits `127.0.0.1`, `localhost`, or `::1`. Non-loopback bindings (`0.0.0.0`, LAN IPs) raise a fatal startup `ValueError`.
2. **Human-in-the-Loop `SafetyGuard` (`SAFETY_PAUSE`)**: Halts before destructive actions (`delete`, `hapus`, `remove`, `format`, `wipe`), financial transactions (`pay`, `bayar`, `transfer`, `checkout`), external sends (`send`, `kirim`, `Ctrl+Enter`), credentials (`password`, `OTP`, `PIN`, `2FA`, UIA `IsPassword=True`), and dangerous terminal commands (`rm -rf`, `del /f`, `Remove-Item -Recurse`, `format C:`, `diskpart`, `reg delete`, `shutdown`, `curl | bash`, `powershell -EncodedCommand`, `git push --force`, `DROP TABLE`, `Shift+Delete`, `Win+R`) — **including during `/skill` replay**.
3. **No Unapproved Raw Shell Execution**: `ActionExecutor` never uses `shell=True`, rejects shell chaining metacharacters, and requires a **single-use cryptographic approval token** (`SafetyApprovalRegistry`).
4. **Safe Skill & History Storage**: Strict regex slug/run-id validation prevents path traversal outside `%APPDATA%\GhostOS\{skills,history}`; atomic write-and-replace avoids corrupt JSON; UIA password fields are automatically masked to `{{input}}` when recorded.
5. **Safe Coordinate Bounds**: Every mouse click targets the bounding-box center and is validated against active multi-monitor virtual desktop bounds before moving the cursor.
6. **Sensitive Pop-Up Veto**: `LocalPopupInterceptor` refuses to auto-dismiss dialogs referencing deletion, unsaved changes, passwords, payments, UAC elevation, security warnings, or crashes.
7. **Hardened Electron & Sidecar Isolation**: Both HUD windows enforce `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict `Content-Security-Policy` headers. Packaged sidecar shutdown requires a per-session random `X-Ghost-Sidecar-Token` (`hmac.compare_digest`), backed by a Win32 parent-PID watchdog.
8. **Strict WebSocket Validation**: Every inbound `/ws/hud` and `/ws/bridge` frame is validated via Pydantic v2 discriminated unions; `/ws/bridge` adds constant-time shared-token checks and `message_id` replay protection.

---

## Development & Verification

```powershell
# Backend lint + unit tests (161 tests)
backend\.venv\Scripts\python -m ruff check backend\src backend\tests
backend\.venv\Scripts\python -m pytest backend\tests -v

# Desktop HUD typecheck + production build
npm --prefix desktop-hud run typecheck
npm --prefix desktop-hud run build

# Full verification shortcut
npm run verify
```

---

## License

Released under the [MIT License](LICENSE).
