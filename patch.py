#!/usr/bin/env python3
"""
Tengu — Claude Code 1h Cache Unlocker v1.0.0

Cross-platform tool that unlocks 1-hour prompt cache TTL in Claude Code.
Supports: macOS (launchd) / Linux (systemd) / Windows (Task Scheduler)
Install types: native binary / npm cli.js (auto-detected)

Usage:
    python3 claude-1h-cache-v2.py                  # patch + install auto-watch
    python3 claude-1h-cache-v2.py patch             # patch only
    python3 claude-1h-cache-v2.py watch             # install auto-watch only
    python3 claude-1h-cache-v2.py status            # show current state
    python3 claude-1h-cache-v2.py restore           # restore from backup
    python3 claude-1h-cache-v2.py unwatch           # uninstall auto-watch
    python3 claude-1h-cache-v2.py patch --dry-run   # preview without changes
    python3 claude-1h-cache-v2.py --lang tr         # Turkish UI
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional

# ── Version ──────────────────────────────────────────────────────────────────

VERSION = "1.0.0"

# ── Platform Detection ───────────────────────────────────────────────────────

SYSTEM = platform.system()
IS_MAC = SYSTEM == "Darwin"
IS_WIN = SYSTEM == "Windows"
IS_LINUX = SYSTEM == "Linux"
HOME = Path.home()
SCRIPT = Path(sys.argv[0]).resolve()

# ── Patch Constants ──────────────────────────────────────────────────────────
# Uses regex to match the function structure regardless of minified names.
# The anchor string "tengu_prompt_cache_1h_config" is a stable semantic marker.

PATCH_MARKER = b'/*__1h_patched__*/'

# Regex pattern that matches the 1h cache gate function regardless of minified
# identifiers. Captures: group(1)=function name, group(0)=entire function body.
# Structure: function XX(H){ ...bedrock check... ...isUsingOverage... ...tengu_prompt_cache_1h_config... }
FUNC_PATTERN = re.compile(
    rb'function\s+(\w+)\((\w)\)\{'
    rb'if\(\w+\(\)==="bedrock"&&\w+\(process\.env\.ENABLE_PROMPT_CACHING_1H_BEDROCK\)\)return!0;'
    rb'if\(!\(\w+\(\)&&!\w+\.isUsingOverage\)\)return!1;'
    rb'let\s+\w+=\w+\(\);if\(\w+===null\)\w+=\w+\("tengu_prompt_cache_1h_config",\{\}\)\.allowlist\?\?\[\],\w+\(\w+\);'
    rb'return\s+\w+!==void\s+0&&\w+\.some\(\(\w+\)=>\w+\.endsWith\("\*"\)\?\w+\.startsWith\(\w+\.slice\(0,-1\)\):\w+===\w+\)\}'
)

# ── i18n ─────────────────────────────────────────────────────────────────────


class Lang(Enum):
    EN = "en"
    TR = "tr"


MESSAGES: Dict[Lang, Dict[str, str]] = {
    Lang.EN: {
        "banner_title": "Tengu — Claude Code 1h Cache Unlocker",
        "locating": "Locating Claude Code installation...",
        "install_type": "Install type",
        "target_file": "Target file",
        "versions_dir": "Versions directory",
        "not_found": "Claude Code not found. Ensure it is installed (native or npm).",
        "state_patched": "Already patched — 1h cache active.",
        "state_original": "Not patched.",
        "state_unknown": "Unknown state — anchor string not found. Script may need update.",
        "match_count": "Anchor matches: {count}",
        "backup_exists": "Backup already exists, skipping.",
        "backup_created": "Backup created: {path}",
        "backup_found": "Backup exists: {path}",
        "backup_failed": "Backup failed: {error}",
        "backup_not_found": "Backup not found: {path}",
        "patch_success": "Patch applied and verified.",
        "patch_skipped": "Already patched, nothing to do.",
        "patch_forced": "Force mode: re-patching from backup...",
        "patch_verify_fail": "Verification failed — auto-restoring from backup...",
        "patch_dry_run": "[DRY RUN] Would patch: {path}",
        "restore_success": "Restored to original version.",
        "restore_dry_run": "[DRY RUN] Would restore: {path}",
        "codesign_ok": "Code signature updated (ad-hoc).",
        "codesign_fail": "codesign unavailable. If app crashes, run manually:",
        "permission_denied_read": "Permission denied reading file.",
        "permission_denied_write": "Permission denied writing file.",
        "hint_sudo": "Try: sudo python3 {script}",
        "hint_admin": "Run PowerShell/CMD as Administrator and retry.",
        "watch_installed": "{mechanism} auto-watch installed (watching: {path})",
        "watch_uninstalled": "{mechanism} auto-watch uninstalled.",
        "watch_not_installed": "{mechanism} auto-watch not installed.",
        "watch_npm_unsupported": "npm installs don't support directory watch (files replaced in-place).",
        "watch_npm_hint": "Run manually after update: python3 {script} patch",
        "watch_install_failed": "{mechanism} install failed: {error}",
        "daemon_started": "Daemon started, watching: {path}",
        "daemon_new_files": "New files detected: {files} — triggering patch...",
        "daemon_patch_ok": "Daemon patch success: {path}",
        "daemon_anchor_missing": "Anchor not found — version structure may have changed.",
        "restart_hint": "Restart Claude Code for changes to take effect.",
        "log_location": "Log file: {path}",
        "restore_cmd": "Restore command: python3 {script} restore",
        "unwatch_cmd": "Unwatch command: python3 {script} unwatch",
        "status_header": "Status",
        "patching_header": "Patching...",
        "watch_header": "Installing auto-watch...",
        "restore_header": "Restoring...",
        "unwatch_header": "Uninstalling auto-watch...",
        "done_patch": "Patch applied",
        "done_watch": "Auto-watch installed (re-patches after updates)",
        "all_versions_header": "Patching all versions...",
        "version_patched": "  {name}: patched",
        "version_skipped": "  {name}: already patched",
        "version_failed": "  {name}: failed",
        "unknown_platform": "Unknown platform: {platform}",
        "systemd_fallback": "systemd unavailable, falling back to autostart daemon...",
        "autostart_written": "Autostart entry written: {path}",
        "autostart_hint": "Daemon starts on next login. Start now:",
    },
    Lang.TR: {
        "banner_title": "Tengu — Claude Code 1 Saatlik Önbellek Kilidi Açıcı",
        "locating": "Claude Code kurulumu bulunuyor...",
        "install_type": "Kurulum tipi",
        "target_file": "Hedef dosya",
        "versions_dir": "Sürüm dizini",
        "not_found": "Claude Code bulunamadı. Kurulu olduğundan emin olun (native veya npm).",
        "state_patched": "Zaten yamalı — 1 saatlik önbellek aktif.",
        "state_original": "Yamalı değil.",
        "state_unknown": "Bilinmeyen durum — çapa dizesi bulunamadı. Script güncellenmeye ihtiyaç duyabilir.",
        "match_count": "Çapa eşleşmesi: {count}",
        "backup_exists": "Yedek zaten mevcut, atlanıyor.",
        "backup_created": "Yedek oluşturuldu: {path}",
        "backup_failed": "Yedekleme başarısız: {error}",
        "backup_not_found": "Yedek bulunamadı: {path}",
        "backup_found": "Yedek mevcut: {path}",
        "patch_success": "Yama uygulandı ve doğrulandı.",
        "patch_skipped": "Zaten yamalı, işlem gerekmiyor.",
        "patch_forced": "Zorlama modu: yedekten tekrar yamalanıyor...",
        "patch_verify_fail": "Doğrulama başarısız — yedekten otomatik geri yükleniyor...",
        "patch_dry_run": "[KURU ÇALIŞTIRMA] Yamalanacak: {path}",
        "restore_success": "Orijinal sürüme geri yüklendi.",
        "restore_dry_run": "[KURU ÇALIŞTIRMA] Geri yüklenecek: {path}",
        "codesign_ok": "Kod imzası güncellendi (ad-hoc).",
        "codesign_fail": "codesign kullanılamıyor. Uygulama çökunce elle çalıştırın:",
        "permission_denied_read": "Dosya okuma izni reddedildi.",
        "permission_denied_write": "Dosya yazma izni reddedildi.",
        "hint_sudo": "Deneyin: sudo python3 {script}",
        "hint_admin": "PowerShell/CMD'yi Yönetici olarak çalıştırıp tekrar deneyin.",
        "watch_installed": "{mechanism} otomatik izleme kuruldu (izlenen: {path})",
        "watch_uninstalled": "{mechanism} otomatik izleme kaldırıldı.",
        "watch_not_installed": "{mechanism} otomatik izleme kurulu değil.",
        "watch_npm_unsupported": "npm kurulumlarında dizin izleme desteklenmiyor (dosyalar yerinde değiştirilir).",
        "watch_npm_hint": "Güncellemeden sonra elle çalıştırın: python3 {script} patch",
        "watch_install_failed": "{mechanism} kurulum başarısız: {error}",
        "daemon_started": "Daemon başlatıldı, izlenen: {path}",
        "daemon_new_files": "Yeni dosyalar tespit edildi: {files} — yama tetikleniyor...",
        "daemon_patch_ok": "Daemon yama başarılı: {path}",
        "daemon_anchor_missing": "Çapa bulunamadı — sürüm yapısı değişmiş olabilir.",
        "restart_hint": "Değişikliklerin etkili olması için Claude Code'u yeniden başlatın.",
        "log_location": "Log dosyası: {path}",
        "restore_cmd": "Geri yükleme komutu: python3 {script} restore",
        "unwatch_cmd": "İzleme kaldırma komutu: python3 {script} unwatch",
        "status_header": "Durum",
        "patching_header": "Yamalanıyor...",
        "watch_header": "Otomatik izleme kuruluyor...",
        "restore_header": "Geri yükleniyor...",
        "unwatch_header": "Otomatik izleme kaldırılıyor...",
        "done_patch": "Yama uygulandı",
        "done_watch": "Otomatik izleme kuruldu (güncellemelerden sonra tekrar yamalar)",
        "all_versions_header": "Tüm sürümler yamalanıyor...",
        "version_patched": "  {name}: yamalandı",
        "version_skipped": "  {name}: zaten yamalı",
        "version_failed": "  {name}: başarısız",
        "unknown_platform": "Bilinmeyen platform: {platform}",
        "systemd_fallback": "systemd kullanılamıyor, autostart daemon'a geri dönülüyor...",
        "autostart_written": "Autostart kaydı yazıldı: {path}",
        "autostart_hint": "Daemon sonraki girişte başlar. Şimdi başlatmak için:",
    },
}

# ── Output Helpers ───────────────────────────────────────────────────────────

_useColor = (
    sys.stdout.isatty()
    and (not IS_WIN or bool(os.environ.get("WT_SESSION")))
)


def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _useColor else s


def green(s: str) -> str: return _c("32", s)
def yellow(s: str) -> str: return _c("33", s)
def red(s: str) -> str: return _c("31", s)
def cyan(s: str) -> str: return _c("36", s)
def bold(s: str) -> str: return _c("1", s)
def dim(s: str) -> str: return _c("2", s)


class UI:
    """Handles all user-facing output with i18n support."""

    def __init__(self, lang: Lang = Lang.EN, verbose: bool = False):
        self.lang = lang
        self.verbose = verbose
        self._msgs = MESSAGES[lang]

    def msg(self, key: str, **kwargs: object) -> str:
        template = self._msgs.get(key, f"[missing:{key}]")
        return template.format(**kwargs) if kwargs else template

    def ok(self, key: str, **kwargs: object) -> None:
        print(f"  {green('v')}  {self.msg(key, **kwargs)}")

    def warn(self, key: str, **kwargs: object) -> None:
        print(f"  {yellow('!')}  {self.msg(key, **kwargs)}")

    def err(self, key: str, **kwargs: object) -> None:
        print(f"  {red('x')}  {self.msg(key, **kwargs)}", file=sys.stderr)

    def info(self, key: str, **kwargs: object) -> None:
        print(f"  {cyan('i')}  {self.msg(key, **kwargs)}")

    def detail(self, text: str) -> None:
        """Only printed when --verbose is active."""
        if self.verbose:
            print(f"  {dim('.')}  {dim(text)}")

    def section(self, key: str, **kwargs: object) -> None:
        print(f"\n{bold(cyan(self.msg(key, **kwargs)))}")

    def raw(self, text: str) -> None:
        print(text)

    def banner(self) -> None:
        title = self.msg("banner_title")
        pyVer = sys.version.split()[0]
        infoLine = f"v{VERSION}   {SYSTEM}   Python {pyVer}"
        width = max(len(title), len(infoLine)) + 4
        print()
        print(bold(cyan(f"  +{'=' * width}+")))
        print(bold(cyan(f"  |  {title:<{width - 3}}|")))
        print(bold(cyan(f"  |  {infoLine:<{width - 3}}|")))
        print(bold(cyan(f"  +{'=' * width}+")))
        print()


# ── Patch State ──────────────────────────────────────────────────────────────


class PatchState(Enum):
    PATCHED = "patched"
    ORIGINAL = "original"
    UNKNOWN = "unknown"


# ── Install Mode ─────────────────────────────────────────────────────────────


class InstallMode(Enum):
    BINARY = "binary"
    NPM = "npm"


# ── Target Info ──────────────────────────────────────────────────────────────


@dataclass
class TargetInfo:
    path: Path
    mode: InstallMode
    versionsDir: Optional[Path] = None


# ── Binary Locator ───────────────────────────────────────────────────────────


class BinaryLocator:
    """Finds Claude Code installation across platforms and install types."""

    @staticmethod
    def find() -> Optional[TargetInfo]:
        """Returns TargetInfo or None if not found."""
        result = BinaryLocator._findNative()
        if result:
            return result
        return BinaryLocator._findNpm()

    @staticmethod
    def findAllVersions() -> List[TargetInfo]:
        """Find all version binaries in versions directory."""
        versionsDir = HOME / ".local" / "share" / "claude" / "versions"
        if IS_WIN:
            localApp = os.environ.get("LOCALAPPDATA", "")
            for base in [
                Path(localApp) / "Programs" / "claude" / "versions",
                Path(localApp) / "claude" / "versions",
            ]:
                if base.is_dir():
                    versionsDir = base
                    break

        results: List[TargetInfo] = []
        if not versionsDir.is_dir():
            return results

        for entry in versionsDir.iterdir():
            if (
                entry.is_file()
                and not entry.suffix == ".bak"
                and not entry.name.endswith(".1h-cache-bak")
            ):
                results.append(TargetInfo(
                    path=entry,
                    mode=InstallMode.BINARY,
                    versionsDir=versionsDir,
                ))
        return results

    @staticmethod
    def _findNative() -> Optional[TargetInfo]:
        # macOS / Linux: ~/.local/share/claude/versions/
        versionsDir = HOME / ".local" / "share" / "claude" / "versions"
        result = BinaryLocator._latestInDir(versionsDir)
        if result:
            return TargetInfo(path=result, mode=InstallMode.BINARY, versionsDir=versionsDir)

        # Windows
        if IS_WIN:
            localApp = os.environ.get("LOCALAPPDATA", "")
            for base in [
                Path(localApp) / "Programs" / "claude",
                Path(localApp) / "claude",
            ]:
                if not base.is_dir():
                    continue
                vDir = base / "versions"
                result = BinaryLocator._latestInDir(vDir)
                if result:
                    return TargetInfo(path=result, mode=InstallMode.BINARY, versionsDir=vDir)
                exe = base / "claude.exe"
                if exe.is_file():
                    return TargetInfo(path=exe, mode=InstallMode.BINARY, versionsDir=base)

        return None

    @staticmethod
    def _latestInDir(d: Path) -> Optional[Path]:
        if not d.is_dir():
            return None
        entries = [
            f for f in d.iterdir()
            if f.is_file()
            and f.suffix != ".bak"
            and not f.name.endswith(".1h-cache-bak")
        ]
        if not entries:
            return None

        def verKey(p: Path) -> List[int]:
            return [int(x) if x.isdigit() else 0 for x in p.stem.split(".")]

        return sorted(entries, key=verKey, reverse=True)[0]

    @staticmethod
    def _findNpm() -> Optional[TargetInfo]:
        # Try npm root -g
        try:
            npmRoot = subprocess.check_output(
                ["npm", "root", "-g"],
                text=True, stderr=subprocess.DEVNULL, shell=IS_WIN,
            ).strip().splitlines()[0].strip()
            p = Path(npmRoot) / "@anthropic-ai" / "claude-code" / "cli.js"
            if p.is_file():
                return TargetInfo(path=p, mode=InstallMode.NPM)
        except Exception:
            pass

        # Well-known paths
        candidates: List[Path] = []
        if IS_WIN:
            appdata = os.environ.get("APPDATA", "")
            candidates.append(Path(appdata) / "npm" / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js")
            nvmHome = os.environ.get("NVM_HOME", "")
            if nvmHome and Path(nvmHome).is_dir():
                for v in Path(nvmHome).iterdir():
                    candidates.append(v / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js")
        else:
            candidates.extend([
                Path("/usr/local/lib/node_modules/@anthropic-ai/claude-code/cli.js"),
                Path("/usr/lib/node_modules/@anthropic-ai/claude-code/cli.js"),
                HOME / ".npm-global" / "lib" / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js",
            ])
            # nvm
            nvmDir = Path(os.environ.get("NVM_DIR", str(HOME / ".nvm")))
            nodeVersions = nvmDir / "versions" / "node"
            if nodeVersions.is_dir():
                for v in nodeVersions.iterdir():
                    candidates.append(v / "lib" / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js")
            # Homebrew
            for root in ["/opt/homebrew/lib/node_modules", "/usr/local/lib/node_modules"]:
                candidates.append(Path(root) / "@anthropic-ai" / "claude-code" / "cli.js")

        for p in candidates:
            if p.is_file():
                return TargetInfo(path=p, mode=InstallMode.NPM)
        return None


# ── Patch Engine ─────────────────────────────────────────────────────────────


class PatchEngine:
    """Handles binary-level patching, verification, backup, and restore."""

    def __init__(self, ui: UI, dryRun: bool = False, force: bool = False):
        self.ui = ui
        self.dryRun = dryRun
        self.force = force

    def detectState(self, data: bytes) -> PatchState:
        """Check if binary data is patched, original, or unknown."""
        if PATCH_MARKER in data:
            return PatchState.PATCHED
        if FUNC_PATTERN.search(data):
            return PatchState.ORIGINAL
        return PatchState.UNKNOWN

    def findMatch(self, data: bytes) -> Optional[re.Match]:
        """Find the target function via regex. Returns Match or None."""
        return FUNC_PATTERN.search(data)

    def buildReplacement(self, match: re.Match) -> bytes:
        """Build equal-length replacement from regex match."""
        original = match.group(0)
        funcName = match.group(1).decode()
        paramName = match.group(2).decode()
        core = f"function {funcName}({paramName}){{return!0}}".encode()
        base = PATCH_MARKER + core
        assert len(base) <= len(original), (
            f"Replacement too long: {len(base)} > {len(original)}"
        )
        return base + b' ' * (len(original) - len(base))

    def patch(self, target: TargetInfo) -> bool:
        """Apply patch to target binary. Returns True on success."""
        path = target.path

        # Read
        self.ui.detail(f"Reading {path} ({path.stat().st_size} bytes)")
        try:
            data = path.read_bytes()
        except PermissionError:
            self.ui.err("permission_denied_read")
            self._hintPermission()
            return False

        state = self.detectState(data)
        self._reportState(state, data)

        # Already patched
        if state == PatchState.PATCHED and not self.force:
            self.ui.ok("patch_skipped")
            return True

        # Force re-patch: restore first, then re-read
        if state == PatchState.PATCHED and self.force:
            self.ui.info("patch_forced")
            if not self.restore(target):
                return False
            data = path.read_bytes()
            state = self.detectState(data)

        # Unknown — can't patch
        if state == PatchState.UNKNOWN:
            self.ui.err("state_unknown")
            return False

        # Dry run — report what would happen
        if self.dryRun:
            self.ui.info("patch_dry_run", path=path)
            return True

        # Find all occurrences via regex
        matches = list(FUNC_PATTERN.finditer(data))
        if not matches:
            self.ui.err("state_unknown")
            return False
        self.ui.detail(f"Found {len(matches)} occurrence(s) to patch")
        for m in matches:
            self.ui.detail(f"  {m.group(1).decode()}() at offset {m.start()} ({len(m.group(0))} bytes)")

        # Backup
        if not self._ensureBackup(path):
            return False

        # Replace all occurrences (process in reverse to preserve offsets)
        patched = bytearray(data)
        for m in reversed(matches):
            replacement = self.buildReplacement(m)
            patched[m.start():m.end()] = replacement
            self.ui.detail(f"Replaced {len(m.group(0))} bytes at offset {m.start()}")
        patched = bytes(patched)

        try:
            path.write_bytes(patched)
        except PermissionError:
            self.ui.err("permission_denied_write")
            self._hintPermission()
            return False

        # macOS codesign
        if target.mode == InstallMode.BINARY and IS_MAC:
            self._resignMacos(path)

        # Verify
        self.ui.detail("Verifying patch...")
        verify = path.read_bytes()
        if PATCH_MARKER not in verify or FUNC_PATTERN.search(verify):
            self.ui.err("patch_verify_fail")
            self._restoreFromBackup(target)
            return False

        self.ui.ok("patch_success")
        return True

    def restore(self, target: TargetInfo) -> bool:
        """Restore from backup."""
        path = target.path
        bakPath = self._backupPath(path)

        if not bakPath.is_file():
            self.ui.err("backup_not_found", path=bakPath)
            return False

        if self.dryRun:
            self.ui.info("restore_dry_run", path=path)
            return True

        try:
            shutil.copy2(bakPath, path)
        except PermissionError:
            self.ui.err("permission_denied_write")
            self._hintPermission()
            return False

        if target.mode == InstallMode.BINARY and IS_MAC:
            self._resignMacos(path)

        self.ui.ok("restore_success")
        return True

    def _reportState(self, state: PatchState, data: bytes) -> None:
        if state == PatchState.PATCHED:
            self.ui.info("state_patched")
        elif state == PatchState.ORIGINAL:
            self.ui.info("state_original")
            matches = list(FUNC_PATTERN.finditer(data))
            self.ui.info("match_count", count=len(matches))
        else:
            self.ui.warn("state_unknown")

    def _ensureBackup(self, path: Path) -> bool:
        bakPath = self._backupPath(path)
        if bakPath.is_file():
            self.ui.info("backup_exists")
            return True
        try:
            shutil.copy2(path, bakPath)
            self.ui.ok("backup_created", path=bakPath)
            return True
        except Exception as e:
            self.ui.err("backup_failed", error=e)
            return False

    def _restoreFromBackup(self, target: TargetInfo) -> None:
        bakPath = self._backupPath(target.path)
        if bakPath.is_file():
            shutil.copy2(bakPath, target.path)
            if target.mode == InstallMode.BINARY and IS_MAC:
                self._resignMacos(target.path)

    def _resignMacos(self, path: Path) -> None:
        try:
            subprocess.run(
                ["codesign", "--remove-signature", str(path)],
                check=True, capture_output=True,
            )
            subprocess.run(
                ["codesign", "-s", "-", str(path)],
                check=True, capture_output=True,
            )
            self.ui.ok("codesign_ok")
        except Exception:
            self.ui.warn("codesign_fail")
            self.ui.raw(f"     codesign -s - {path}")

    @staticmethod
    def _backupPath(path: Path) -> Path:
        return path.with_name(path.name + ".1h-cache-bak")

    def _hintPermission(self) -> None:
        if IS_WIN:
            self.ui.info("hint_admin")
        else:
            self.ui.info("hint_sudo", script=SCRIPT)


# ── Watch Managers ───────────────────────────────────────────────────────────


class WatchManager(ABC):
    """Abstract base for platform-specific auto-watch installers."""

    def __init__(self, ui: UI, dryRun: bool = False):
        self.ui = ui
        self.dryRun = dryRun

    @abstractmethod
    def install(self, versionsDir: Path) -> bool:
        ...

    @abstractmethod
    def uninstall(self) -> None:
        ...

    @abstractmethod
    def isInstalled(self) -> bool:
        ...

    @property
    @abstractmethod
    def mechanism(self) -> str:
        ...


class LaunchdWatch(WatchManager):
    """macOS launchd WatchPaths-based auto-patch."""

    LABEL = "com.claude.1h-cache-autopatch"

    @property
    def plistPath(self) -> Path:
        return HOME / "Library" / "LaunchAgents" / f"{self.LABEL}.plist"

    @property
    def mechanism(self) -> str:
        return "launchd"

    def isInstalled(self) -> bool:
        return self.plistPath.is_file()

    def install(self, versionsDir: Path) -> bool:
        logPath = HOME / ".local" / "share" / "claude" / "1h-cache-patch.log"
        plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{self.LABEL}</string>
  <key>WatchPaths</key>
  <array>
    <string>{versionsDir}</string>
  </array>
  <key>ProgramArguments</key>
  <array>
    <string>{sys.executable}</string>
    <string>{SCRIPT}</string>
    <string>patch</string>
  </array>
  <key>StandardOutPath</key>
  <string>{logPath}</string>
  <key>StandardErrorPath</key>
  <string>{logPath}</string>
  <key>ThrottleInterval</key>
  <integer>5</integer>
</dict>
</plist>
"""
        if self.dryRun:
            self.ui.info("patch_dry_run", path=self.plistPath)
            return True

        self.plistPath.parent.mkdir(parents=True, exist_ok=True)
        self.plistPath.write_text(plist)

        subprocess.run(["launchctl", "unload", str(self.plistPath)], capture_output=True)
        result = subprocess.run(["launchctl", "load", str(self.plistPath)], capture_output=True)

        if result.returncode == 0:
            self.ui.ok("watch_installed", mechanism=self.mechanism, path=versionsDir)
            return True
        else:
            error = result.stderr.decode().strip()
            self.ui.warn("watch_install_failed", mechanism=self.mechanism, error=error)
            return False

    def uninstall(self) -> None:
        if self.plistPath.is_file():
            subprocess.run(["launchctl", "unload", str(self.plistPath)], capture_output=True)
            self.plistPath.unlink()
            self.ui.ok("watch_uninstalled", mechanism=self.mechanism)
        else:
            self.ui.info("watch_not_installed", mechanism=self.mechanism)


class SystemdWatch(WatchManager):
    """Linux systemd .path unit auto-patch, with XDG autostart fallback."""

    UNIT_DIR = HOME / ".config" / "systemd" / "user"
    SERVICE_NAME = "claude-1h-cache-autopatch.service"
    PATH_NAME = "claude-1h-cache-autopatch.path"

    @property
    def mechanism(self) -> str:
        return "systemd"

    def isInstalled(self) -> bool:
        return (self.UNIT_DIR / self.PATH_NAME).is_file()

    def install(self, versionsDir: Path) -> bool:
        logPath = HOME / ".local" / "share" / "claude" / "1h-cache-patch.log"

        service = f"""[Unit]
Description=Claude Code 1h Cache Auto Patch

[Service]
Type=oneshot
ExecStart={sys.executable} {SCRIPT} patch
StandardOutput=append:{logPath}
StandardError=append:{logPath}
"""
        pathUnit = f"""[Unit]
Description=Watch Claude Code versions directory

[Path]
PathChanged={versionsDir}
Unit={self.SERVICE_NAME}

[Install]
WantedBy=default.target
"""
        if self.dryRun:
            self.ui.info("patch_dry_run", path=self.UNIT_DIR)
            return True

        self.UNIT_DIR.mkdir(parents=True, exist_ok=True)
        (self.UNIT_DIR / self.SERVICE_NAME).write_text(service)
        (self.UNIT_DIR / self.PATH_NAME).write_text(pathUnit)

        try:
            subprocess.run(
                ["systemctl", "--user", "daemon-reload"],
                check=True, capture_output=True,
            )
            subprocess.run(
                ["systemctl", "--user", "enable", "--now", self.PATH_NAME],
                check=True, capture_output=True,
            )
            self.ui.ok("watch_installed", mechanism=self.mechanism, path=versionsDir)
            return True
        except subprocess.CalledProcessError as e:
            error = e.stderr.decode().strip() if e.stderr else str(e)
            self.ui.warn("watch_install_failed", mechanism=self.mechanism, error=error)
            self.ui.info("systemd_fallback")
            return self._installAutostart(versionsDir)

    def _installAutostart(self, versionsDir: Path) -> bool:
        autostartDir = HOME / ".config" / "autostart"
        autostartDir.mkdir(parents=True, exist_ok=True)
        desktop = f"""[Desktop Entry]
Type=Application
Name=Claude 1h Cache Autopatch
Exec={sys.executable} {SCRIPT} daemon --watch-dir {versionsDir}
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
"""
        desktopFile = autostartDir / "claude-1h-cache-autopatch.desktop"
        desktopFile.write_text(desktop)
        self.ui.ok("autostart_written", path=desktopFile)
        self.ui.info("autostart_hint")
        self.ui.raw(f"  nohup {sys.executable} {SCRIPT} daemon --watch-dir {versionsDir} &")
        return True

    def uninstall(self) -> None:
        try:
            subprocess.run(
                ["systemctl", "--user", "disable", "--now", self.PATH_NAME],
                capture_output=True,
            )
        except Exception:
            pass
        for name in [self.SERVICE_NAME, self.PATH_NAME]:
            p = self.UNIT_DIR / name
            if p.is_file():
                p.unlink()
        try:
            subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        except Exception:
            pass
        self.ui.ok("watch_uninstalled", mechanism=self.mechanism)


class TaskSchedWatch(WatchManager):
    """Windows Task Scheduler + background daemon auto-patch."""

    TASK_NAME = "ClaudeCode1hCacheAutopatch"

    @property
    def mechanism(self) -> str:
        return "Task Scheduler"

    def isInstalled(self) -> bool:
        result = subprocess.run(
            ["schtasks", "/Query", "/TN", self.TASK_NAME],
            capture_output=True, text=True,
        )
        return result.returncode == 0

    def install(self, versionsDir: Path) -> bool:
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if not Path(pythonw).is_file():
            pythonw = sys.executable

        xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
    </LogonTrigger>
  </Triggers>
  <Actions Context="Author">
    <Exec>
      <Command>{pythonw}</Command>
      <Arguments>"{SCRIPT}" daemon --watch-dir "{versionsDir}"</Arguments>
    </Exec>
  </Actions>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
  </Settings>
</Task>
"""
        if self.dryRun:
            self.ui.info("patch_dry_run", path="Task Scheduler")
            return True

        xmlPath = Path(os.environ.get("TEMP", "")) / "claude_patch_task.xml"
        xmlPath.write_text(xml, encoding="utf-16")

        result = subprocess.run(
            ["schtasks", "/Create", "/F", "/TN", self.TASK_NAME, "/XML", str(xmlPath)],
            capture_output=True, text=True,
        )
        xmlPath.unlink(missing_ok=True)

        if result.returncode == 0:
            self.ui.ok("watch_installed", mechanism=self.mechanism, path=versionsDir)
            subprocess.Popen(
                [pythonw, str(SCRIPT), "daemon", "--watch-dir", str(versionsDir)],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW,
            )
            return True
        else:
            self.ui.warn("watch_install_failed", mechanism=self.mechanism, error=result.stderr.strip())
            self.ui.info("hint_admin")
            return False

    def uninstall(self) -> None:
        result = subprocess.run(
            ["schtasks", "/Delete", "/F", "/TN", self.TASK_NAME],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            self.ui.ok("watch_uninstalled", mechanism=self.mechanism)
        else:
            self.ui.info("watch_not_installed", mechanism=self.mechanism)


def getWatchManager(ui: UI, dryRun: bool = False) -> Optional[WatchManager]:
    """Factory: returns platform-appropriate WatchManager."""
    if IS_MAC:
        return LaunchdWatch(ui, dryRun)
    elif IS_LINUX:
        return SystemdWatch(ui, dryRun)
    elif IS_WIN:
        return TaskSchedWatch(ui, dryRun)
    return None


# ── Daemon Runner ────────────────────────────────────────────────────────────


class DaemonRunner:
    """Polling daemon that watches versions directory and auto-patches new files."""

    POLL_INTERVAL = 10  # seconds

    def __init__(self, versionsDir: Path, ui: UI):
        self.versionsDir = versionsDir
        self.ui = ui
        self.logPath = HOME / ".local" / "share" / "claude" / "1h-cache-patch.log"
        self.logPath.parent.mkdir(parents=True, exist_ok=True)

    def run(self) -> None:
        """Main polling loop — runs indefinitely."""
        self._log(f"Daemon started, watching: {self.versionsDir}")
        known = self._getFiles()

        while True:
            time.sleep(self.POLL_INTERVAL)
            try:
                current = self._getFiles()
                newFiles = current - known
                if newFiles:
                    self._log(f"New files: {newFiles} — patching...")
                    self._patchLatest()
                known = current
            except Exception as e:
                self._log(f"Error: {e}")

    def _getFiles(self) -> set:
        if not self.versionsDir.is_dir():
            return set()
        return {
            f.name for f in self.versionsDir.iterdir()
            if f.is_file()
            and f.suffix != ".bak"
            and not f.name.endswith(".1h-cache-bak")
        }

    def _patchLatest(self) -> None:
        target = BinaryLocator.find()
        if not target:
            self._log("Target not found after detection.")
            return

        engine = PatchEngine(self.ui)
        data = target.path.read_bytes()
        state = engine.detectState(data)

        if state == PatchState.ORIGINAL:
            if engine.patch(target):
                self._log(f"Patch success: {target.path}")
            else:
                self._log(f"Patch failed: {target.path}")
        elif state == PatchState.PATCHED:
            self._log("Already patched, skipping.")
        else:
            self._log("Anchor not found — version may have changed.")

    def _log(self, msg: str) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}\n"
        with open(self.logPath, "a", encoding="utf-8") as f:
            f.write(line)


# ── CLI ──────────────────────────────────────────────────────────────────────


def buildParser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tengu",
        description="Tengu — unlock 1-hour prompt cache TTL in Claude Code.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  %(prog)s                  patch + install auto-watch
  %(prog)s patch            patch only
  %(prog)s patch --dry-run  preview without changes
  %(prog)s status           show current state
  %(prog)s restore          restore from backup
  %(prog)s watch            install auto-watch
  %(prog)s unwatch          uninstall auto-watch
  %(prog)s patch --force    re-patch even if already patched
  %(prog)s --lang tr        Turkish UI
""",
    )

    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["all", "patch", "watch", "status", "restore", "unwatch", "daemon"],
        help="action to perform (default: all = patch + watch)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="preview changes without applying them",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="show detailed output",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-patch even if already patched (restores backup first)",
    )
    parser.add_argument(
        "--no-watch",
        action="store_true",
        help="skip auto-watch installation in 'all' mode",
    )
    parser.add_argument(
        "--lang",
        choices=["en", "tr"],
        default="en",
        help="UI language (default: en)",
    )
    parser.add_argument(
        "--all-versions",
        action="store_true",
        help="patch all version binaries, not just the latest",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {VERSION}",
    )
    parser.add_argument(
        "--watch-dir",
        default=None,
        help=argparse.SUPPRESS,
    )

    return parser


def main() -> None:
    parser = buildParser()
    args = parser.parse_args()

    lang = Lang.TR if args.lang == "tr" else Lang.EN
    ui = UI(lang=lang, verbose=args.verbose)

    # Daemon mode — no banner, no CLI
    if args.command == "daemon":
        watchDir = args.watch_dir
        if not watchDir:
            target = BinaryLocator.find()
            watchDir = str(target.versionsDir) if target and target.versionsDir else None
        if not watchDir:
            sys.exit(1)
        daemon = DaemonRunner(Path(watchDir), ui)
        daemon.run()
        return

    # Banner
    ui.banner()

    # Locate
    ui.section("locating")
    target = BinaryLocator.find()
    if not target:
        ui.err("not_found")
        sys.exit(1)

    print(f"  {green('v')}  {ui.msg('install_type')}: {bold(target.mode.value)}")
    print(f"  {green('v')}  {ui.msg('target_file')}: {cyan(str(target.path))}")
    if target.versionsDir:
        print(f"  {cyan('i')}  {ui.msg('versions_dir')}: {cyan(str(target.versionsDir))}")

    engine = PatchEngine(ui, dryRun=args.dry_run, force=args.force)

    # ── status ──
    if args.command == "status":
        ui.section("status_header")
        data = target.path.read_bytes()
        state = engine.detectState(data)
        if state == PatchState.PATCHED:
            ui.ok("state_patched")
        elif state == PatchState.ORIGINAL:
            ui.warn("state_original")
        else:
            ui.warn("state_unknown")

        bakPath = PatchEngine._backupPath(target.path)
        if bakPath.is_file():
            ui.info("backup_found", path=bakPath)

        watcher = getWatchManager(ui)
        if watcher and watcher.isInstalled():
            ui.ok("watch_installed", mechanism=watcher.mechanism, path=target.versionsDir or "N/A")

        sys.exit(0)

    # ── restore ──
    if args.command == "restore":
        ui.section("restore_header")
        ok = engine.restore(target)
        sys.exit(0 if ok else 1)

    # ── unwatch ──
    if args.command == "unwatch":
        ui.section("unwatch_header")
        watcher = getWatchManager(ui)
        if watcher:
            watcher.uninstall()
        else:
            ui.warn("unknown_platform", platform=SYSTEM)
        sys.exit(0)

    # ── patch ──
    if args.command == "patch":
        ui.section("patching_header")
        if args.all_versions:
            ui.section("all_versions_header")
            targets = BinaryLocator.findAllVersions()
            allOk = True
            for t in targets:
                result = engine.patch(t)
                if result:
                    ui.raw(ui.msg("version_patched", name=t.path.name))
                else:
                    ui.raw(ui.msg("version_failed", name=t.path.name))
                    allOk = False
            sys.exit(0 if allOk else 1)
        else:
            okPatch = engine.patch(target)
            sys.exit(0 if okPatch else 1)

    # ── watch ──
    if args.command == "watch":
        ui.section("watch_header")
        if not target.versionsDir:
            ui.warn("watch_npm_unsupported")
            ui.info("watch_npm_hint", script=SCRIPT.name)
            sys.exit(0)
        watcher = getWatchManager(ui, dryRun=args.dry_run)
        if watcher:
            watcher.install(target.versionsDir)
        else:
            ui.warn("unknown_platform", platform=SYSTEM)
        sys.exit(0)

    # ── all (default) ──
    ui.section("patching_header")
    okPatch = engine.patch(target)

    okWatch = False
    if not args.no_watch:
        ui.section("watch_header")
        if target.versionsDir:
            watcher = getWatchManager(ui, dryRun=args.dry_run)
            if watcher:
                okWatch = watcher.install(target.versionsDir)
        else:
            ui.warn("watch_npm_unsupported")
            ui.info("watch_npm_hint", script=SCRIPT.name)

    # Summary
    logPath = HOME / ".local" / "share" / "claude" / "1h-cache-patch.log"
    summaryLines = []
    if okPatch:
        summaryLines.append(ui.msg("done_patch"))
    if okWatch:
        summaryLines.append(ui.msg("done_watch"))

    print()
    if summaryLines:
        width = max(len(line) for line in summaryLines) + 8
        print(bold(green(f"  +{'-' * width}+")))
        for line in summaryLines:
            print(bold(green(f"  |  v  {line:<{width - 7}}|")))
        print(bold(green(f"  +{'-' * width}+")))
    else:
        ui.warn("state_unknown")

    print()
    ui.info("restart_hint")
    ui.info("log_location", path=logPath)
    ui.info("restore_cmd", script=SCRIPT.name)
    ui.info("unwatch_cmd", script=SCRIPT.name)
    print()


if __name__ == "__main__":
    main()
