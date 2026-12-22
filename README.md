# Codex Discord Presence
Windows desktop helper for Discord Rich Presence. Install Python 3.13, psutil and pywin32. Set CODEX_HOME to the Codex data directory. Run Setup.cmd to select a Discord account and enable startup. Remove.cmd disables it.

Discord fetches the five public PNGs directly from GitHub. No GitHub login is required. Keep local settings, logs and private markers out of version control. The main mark uses the Codex vector from https://github.com/lobehub/lobe-icons with the white tile omitted.

To install the skill, copy private-mode into your user .agents/skills directory and set the path in SKILL.md to the absolute path of privacy.py. Use $private-mode on, off or status. The last local chat route in the Windows desktop sidebar log selects the displayed thread. When unavailable the helper falls back to recent activity. Multiple windows can report different routes. Counts include public main agents and subagents with activity in the last five minutes, excluding completed or waiting states. The daily timer counts desktop process uptime while public. Daily tokens include cached inputs. Titles are optional.
