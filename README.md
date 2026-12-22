# Codex Discord Presence
Windows desktop helper for Discord Rich Presence. Install Python 3.13, psutil, pywin32 and GitHub CLI. Sign in with gh auth login using an account that can read this private repo. Set CODEX_HOME to the Codex data directory. Run Setup.cmd to select a Discord account and enable startup. Remove.cmd disables it.

The helper retrieves temporary raw image links through gh every three minutes. Discord receives the artwork links and may cache the pictures. Never publish local settings, logs, private markers or temporary URLs. The main mark uses the Codex vector from https://github.com/lobehub/lobe-icons with the white tile omitted.

To install the skill, copy private-mode into your user .agents/skills directory and set the path in SKILL.md to the absolute path of privacy.py. Use $private-mode on, off or status. Privacy tracks the latest updated thread, which can differ from the focused window. The daily timer counts desktop process uptime while public. Daily tokens include cached inputs. Titles are optional.
