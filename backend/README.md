# GhostOS Backend Runtime

Local-only (`127.0.0.1`) Python 3.11+ FastAPI + WebSocket runtime powering GhostOS:

- Windows UI Automation observer, `CompactSerializer`, and `mss` + `Pillow` Vision Fallback
- Bounds-checked `ActionExecutor` (no `shell=True`, single-use Safety Gate tokens for raw shell)
- Zero-Token Reliability Engine (`StartStateNormalizer`, `LocalPopupInterceptor`, `ActionVerifier`)
- Human-in-the-Loop `SafetyGuard`
- OpenAI-compatible `LLMPlanner` (Gemini, OpenAI, keyless local Ollama) & offline `MockPlanner`
- Dual-mode `AgentOrchestrator` (`AUTO_ACT` & `COPILOT_AR`)
- Cross-device `DroidPilotBridgeRouter` WebSocket protocol

See the root [README.md](../README.md) for full architecture, quick start, and safety model documentation.
