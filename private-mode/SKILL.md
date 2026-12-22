---
name: private-mode
description: Use for /private-mode, /private-mode on, /private-mode off, or /private-mode status. Control Discord Rich Presence privacy for the current Codex thread when explicitly asked to enable, disable or check private mode for Discord.
---

Run the following command immediately in the current thread, replacing ACTION with on, off or status. A bare invocation means on. Use off only for an explicit request to resume sharing this thread. Never supply or override CODEX_THREAD_ID. If absent, report failure. Report the command result without claiming Discord verified it.

python "<skill directory>\..\privacy.py" ACTION


