# Tengu

Claude Code 1h Cache Unlocker.

Named after the [tengu](https://en.wikipedia.org/wiki/Tengu) of Japanese folklore -- the same trickster spirit Anthropic references in their internal feature gate `tengu_prompt_cache_1h_config`. This tool unlocks that gate, enabling 1-hour prompt caching in Claude Code unconditionally.

---

## What It Does

Claude Code uses prompt caching to reduce token costs on repeated context. By default, the cache TTL is gated behind an allowlist -- Tengu forces the gate function to always return `true`, enabling the `ttl: "1h"` path for all users.

**Before:**
```js
function Av5(H) {
  if (Qq() === "bedrock" && pH(process.env.ENABLE_PROMPT_CACHING_1H_BEDROCK)) return true;
  if (!(c8() && !ok.isUsingOverage)) return false;
  let q = X96();
  if (q === null) q = E_("tengu_prompt_cache_1h_config", {}).allowlist ?? [], W96(q);
  return H !== void 0 && q.some((K) => K.endsWith("*") ? H.startsWith(K.slice(0, -1)) : H === K);
}
```

**After:**
```js
function Av5(H) { return true }
```

> Function names like `Av5`, `Qq`, `pH` change with every Claude Code release. Tengu uses regex-based structural matching, so it works regardless of minified identifiers.

Every cache block Claude Code creates will carry `ttl: "1h"`, keeping system prompts, tools, and conversation history cached for a full hour instead of expiring early.

---

## Compatibility

| Platform | Install type  | Auto-watch mechanism                              |
|----------|---------------|---------------------------------------------------|
| macOS    | native binary | launchd `WatchPaths` (FSEvents)                   |
| Linux    | native binary | systemd `.path` unit; fallback: XDG autostart     |
| Windows  | native binary | Task Scheduler + background daemon                |
| All      | npm `cli.js`  | Patch supported; no auto-watch (in-place updates) |

> **macOS note:** Modifying the binary invalidates the original code signature. Tengu automatically re-signs with an ad-hoc identity (`codesign -s -`) after patching.

---

## Requirements

- Python 3.6+
- Claude Code installed (native binary or npm)
- macOS: `codesign` (ships with Xcode Command Line Tools)

---

## Usage

```bash
python3 patch.py                     # Patch + install auto-watch (default)
python3 patch.py patch               # Patch only
python3 patch.py patch --dry-run     # Preview without changes
python3 patch.py patch --force       # Re-patch even if already patched
python3 patch.py patch --all-versions  # Patch all version binaries
python3 patch.py status              # Show current state
python3 patch.py restore             # Restore original binary from backup
python3 patch.py watch               # Install auto-watch only
python3 patch.py unwatch             # Uninstall auto-watch
```

### Options

| Flag             | Description                                         |
|------------------|-----------------------------------------------------|
| `--dry-run`      | Preview changes without applying them               |
| `-v, --verbose`  | Show detailed output (file sizes, offsets, etc.)    |
| `--force`        | Re-patch even if already patched (restores first)   |
| `--no-watch`     | Skip auto-watch in default `all` mode               |
| `--lang {en,tr}` | UI language: English (default) or Turkish           |
| `--all-versions` | Patch all binaries in versions dir, not just latest |

After patching, **restart Claude Code** for the change to take effect.

---

## Auto-Watch (Survive Updates)

Claude Code auto-updates by downloading a new binary to `~/.local/share/claude/versions/`. The auto-watch mechanism detects new files and re-applies the patch automatically.

| Platform | Mechanism               | Config location                                              |
|----------|-------------------------|--------------------------------------------------------------|
| macOS    | launchd agent           | `~/Library/LaunchAgents/com.claude.1h-cache-autopatch.plist` |
| Linux    | systemd path unit       | `~/.config/systemd/user/claude-1h-cache-autopatch.path`      |
| Windows  | Scheduled Task + daemon | Task name: `ClaudeCode1hCacheAutopatch`                      |

Log file: `~/.local/share/claude/1h-cache-patch.log`

---

## How the Patch Works

1. **Locate** -- finds the Claude Code binary or npm `cli.js` by checking known install paths across macOS, Linux, and Windows
2. **Match** -- uses a structural regex pattern anchored to the string `tengu_prompt_cache_1h_config` to find the target function, regardless of minified identifier names
3. **Replace** -- performs an equal-length byte replacement of all matched function occurrences (the binary contains 2 copies), padding with spaces to preserve file size
4. **Re-sign** -- on macOS, strips the original signature and applies an ad-hoc signature
5. **Verify** -- reads the file back to confirm the patch marker is present and the original function pattern is gone; auto-restores from backup on failure

---

## Restore

A backup is created at `<binary>.1h-cache-bak` before any modification.

```bash
python3 patch.py restore
```

---

## Architecture

Tengu is a single-file tool (`patch.py`) with no external dependencies beyond the Python 3.6+ standard library.

| Component        | Responsibility                                       |
|------------------|------------------------------------------------------|
| `FUNC_PATTERN`   | Regex matching the gate function structure           |
| `PatchEngine`    | Byte-level patch, restore, verify, backup            |
| `BinaryLocator`  | Find Claude Code across OS and npm install paths     |
| `WatchManager`   | Abstract base with platform subclasses               |
| `LaunchdWatch`   | macOS launchd WatchPaths integration                 |
| `SystemdWatch`   | Linux systemd .path unit + XDG autostart fallback    |
| `TaskSchedWatch` | Windows Task Scheduler + background daemon           |
| `DaemonRunner`   | Polling daemon (10s interval) for fallback platforms |
| `UI`             | i18n output (EN/TR) with color support               |

---

## Disclaimer

This tool modifies a third-party application binary. Use at your own risk. It is not affiliated with or endorsed by Anthropic. The patch may break if Anthropic significantly changes the internal structure of the cache gate function.
