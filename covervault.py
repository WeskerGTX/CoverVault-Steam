#!/usr/bin/env python3
"""
CoverVault by WeskerGTX — Glass Dusk Edition (v1.0)
Interfaz moderna HTML/CSS/JS con cristal ahumado real (backdrop-filter: blur),
textura de grano sutil, bordes redondeados y color de acento dinámico extraído
de la portada del juego, inspirada en el tema Glass Dusk v2.2.5 de Millennium.

Requisitos (Windows 10/11 ya trae WebView2 integrado):
  py -m pip install pywebview pillow pyinstaller

Ejecutar:
  py covervault.py

Empaquetar a .exe único (sin consola, sin datos personales):
  py -m PyInstaller --onefile --noconsole --name "CoverVault" covervault.py
"""

from __future__ import annotations

import base64
import colorsys
import io
import json
import os
import platform
import re
import shutil
import struct
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import webview  # type: ignore
except ImportError as exc:
    raise SystemExit(
        "Falta instalar pywebview.\n"
        "Ejecutá en PowerShell:\n"
        "  py -m pip install pywebview pillow"
    ) from exc

try:
    from PIL import Image  # type: ignore

    HAS_PIL = True
except ImportError:
    HAS_PIL = False

APP_NAME = "CoverVault"
APP_AUTHOR = "by WeskerGTX"
APP_VERSION = "v1.0.1"

SGDB_API_BASE = "https://www.steamgriddb.com/api/v2"
SGDB_KEY_URL = "https://www.steamgriddb.com/profile/preferences/api"
STEAM_KEY_URL = "https://steamcommunity.com/dev/apikey"

CONFIG_PATH = Path.home() / ".steamgrid_sync.json"
OWNED_CACHE_PATH = Path.home() / ".steamgrid_sync_owned_cache.json"
USER_AGENT = "CoverVault/1.0.1 (by WeskerGTX)"

SLOT_SPECS: Dict[str, Dict[str, Any]] = {
    "capsule_p": {"label": "Vertical", "detail": "600×900", "suffix": "p", "dimensions": "600x900"},
    "capsule_h": {"label": "Horizontal", "detail": "920×430", "suffix": "", "dimensions": "920x430,460x215"},
    "hero": {"label": "Hero", "detail": "1920×620", "suffix": "_hero", "dimensions": "1920x620,3840x1240"},
    "logo": {"label": "Logo PNG", "detail": "Transparente", "suffix": "_logo", "dimensions": None},
}


@dataclass
class GameEntry:
    appid: int
    name: str
    is_non_steam: bool = False
    is_installed: bool = True


# ---------------------------------------------------------------------------
# Backend: config, detección Steam, API SteamGridDB y Steam Web API
# ---------------------------------------------------------------------------

def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_config(cfg: Dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass


def steamid3_to_steamid64(steamid3: str) -> Optional[str]:
    return str(int(steamid3) + 76561197960265728) if steamid3.isdigit() else None


def load_owned_cache(steamid64: str) -> List[GameEntry]:
    if not OWNED_CACHE_PATH.exists():
        return []
    try:
        data = json.loads(OWNED_CACHE_PATH.read_text(encoding="utf-8"))
        return [
            GameEntry(appid=int(x["appid"]), name=str(x["name"]), is_non_steam=False, is_installed=False)
            for x in data.get(steamid64, [])
            if x.get("appid") and x.get("name")
        ]
    except Exception:
        return []


def save_owned_cache(steamid64: str, games: List[GameEntry]) -> None:
    try:
        data = json.loads(OWNED_CACHE_PATH.read_text(encoding="utf-8")) if OWNED_CACHE_PATH.exists() else {}
    except Exception:
        data = {}
    data[steamid64] = [{"appid": g.appid, "name": g.name} for g in games]
    OWNED_CACHE_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def auto_detect_steam_dir() -> Optional[Path]:
    cfg = load_config()
    if cfg.get("steam_dir"):
        p = Path(cfg["steam_dir"]).expanduser()
        if (p / "userdata").is_dir():
            return p.resolve()
    system = platform.system()
    candidates: List[Path] = []
    if system == "Windows":
        try:
            import winreg  # type: ignore

            for hive, subkey, val in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        path_str, _ = winreg.QueryValueEx(k, val)
                        candidates.append(Path(path_str))
                except OSError:
                    pass
        except ImportError:
            pass
        candidates.extend([Path(r"C:\Program Files (x86)\Steam"), Path(r"C:\Program Files\Steam")])
    elif system == "Darwin":
        candidates.append(Path.home() / "Library/Application Support/Steam")
    else:
        home = Path.home()
        candidates.extend([
            home / ".local/share/Steam",
            home / ".steam/steam",
            home / ".steam/root",
            home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        ])
    for c in candidates:
        if (c / "userdata").is_dir():
            return c.resolve()
    return None


def list_steam_users(steam_dir: Path) -> List[Path]:
    ud = steam_dir / "userdata"
    if not ud.is_dir():
        return []
    return sorted([d for d in ud.iterdir() if d.is_dir() and d.name.isdigit()], key=lambda p: p.name)


def parse_library_folders(steam_dir: Path) -> List[Path]:
    libs: List[Path] = [steam_dir]
    vdf = steam_dir / "steamapps" / "libraryfolders.vdf"
    if not vdf.exists():
        return libs
    text = vdf.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
        lib = Path(m.group(1).replace("\\\\", "\\"))
        if lib.exists() and lib not in libs:
            libs.append(lib)
    return libs


def scan_steam_games(steam_dir: Path) -> List[GameEntry]:
    games: Dict[int, GameEntry] = {}
    for lib in parse_library_folders(steam_dir):
        sa = lib / "steamapps"
        if not sa.is_dir():
            continue
        for acf in sa.glob("appmanifest_*.acf"):
            try:
                text = acf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            m_id = re.search(r'"appid"\s+"(\d+)"', text)
            m_name = re.search(r'"name"\s+"([^"]+)"', text)
            if not m_id or not m_name:
                continue
            name = m_name.group(1).strip()
            if name.lower().startswith("steamworks common redistributables"):
                continue
            appid = int(m_id.group(1))
            games[appid] = GameEntry(appid=appid, name=name, is_non_steam=False, is_installed=True)
    return sorted(games.values(), key=lambda g: g.name.lower())


def _read_cstring(data: bytes, offset: int) -> Tuple[str, int]:
    end = data.find(b"\x00", offset)
    if end == -1:
        raise ValueError("VDF malformado")
    return data[offset:end].decode("utf-8", errors="replace"), end + 1


def _parse_vdf_map(data: bytes, offset: int) -> Tuple[Dict[str, Any], int]:
    result: Dict[str, Any] = {}
    n = len(data)
    while offset < n:
        tb = data[offset]
        offset += 1
        if tb == 0x08:
            return result, offset
        key, offset = _read_cstring(data, offset)
        if tb == 0x00:
            sub, offset = _parse_vdf_map(data, offset)
            result[key] = sub
        elif tb == 0x01:
            val, offset = _read_cstring(data, offset)
            result[key] = val
        elif tb == 0x02:
            if offset + 4 > n:
                raise ValueError("VDF malformado")
            (val,) = struct.unpack_from("<I", data, offset)
            offset += 4
            result[key] = val
        else:
            raise ValueError(f"Tipo VDF no soportado: 0x{tb:02x}")
    return result, offset


def scan_non_steam_games(user_dir: Path) -> List[GameEntry]:
    sp = user_dir / "config" / "shortcuts.vdf"
    if not sp.exists():
        return []
    try:
        parsed, _ = _parse_vdf_map(sp.read_bytes(), 0)
    except Exception:
        return []
    root = parsed.get("shortcuts", {})
    if not isinstance(root, dict):
        return []
    out: List[GameEntry] = []
    for item in root.values():
        if not isinstance(item, dict):
            continue
        name = str(item.get("AppName") or item.get("appname") or "").strip()
        if not name:
            continue
        appid = item.get("appid")
        if isinstance(appid, int) and appid > 0:
            aid = appid & 0xFFFFFFFF
        else:
            exe = str(item.get("Exe") or item.get("exe") or "")
            aid = (zlib.crc32((exe + name).encode("utf-8")) | 0x80000000) & 0xFFFFFFFF
        out.append(GameEntry(appid=aid, name=name, is_non_steam=True, is_installed=True))
    return sorted(out, key=lambda g: g.name.lower())


def find_existing_slot_files(grid_dir: Path, appid: int, suffix: str) -> List[Path]:
    found: List[Path] = []
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = grid_dir / f"{appid}{suffix}{ext}"
        if p.exists():
            found.append(p)
    return found


def detect_image_ext(blob: bytes) -> Optional[str]:
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if blob.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if blob.startswith(b"RIFF") and blob[8:12] == b"WEBP":
        return ".webp"
    if blob.startswith(b"\x00\x00\x01\x00"):
        return ".ico"
    return None


def download_bytes(url: str, timeout: int = 25) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise RuntimeError(f"URL no segura: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def save_artwork(grid_dir: Path, appid: int, suffix: str, url: str, backup: bool = True) -> Path:
    blob = download_bytes(url)
    ext = detect_image_ext(blob)
    if not ext:
        raise RuntimeError("La descarga no es una imagen válida.")
    grid_dir.mkdir(parents=True, exist_ok=True)
    existing = find_existing_slot_files(grid_dir, appid, suffix)
    if existing:
        bdir = grid_dir / "backup"
        # Solo se respalda la primera vez, para no pisar el original.
        if backup and not find_existing_slot_files(bdir, appid, suffix):
            bdir.mkdir(parents=True, exist_ok=True)
            for f in existing:
                shutil.copy2(f, bdir / f.name)
        for f in existing:
            f.unlink()
    dest = grid_dir / f"{appid}{suffix}{ext}"
    dest.write_bytes(blob)
    return dest


def extract_accent_from_url(url: str) -> Optional[str]:
    if not HAS_PIL or not url:
        return None
    try:
        raw = download_bytes(url, timeout=10)
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        img.thumbnail((48, 48))
        best_score = -1.0
        best_hsv = (0.85, 0.55, 0.85)
        for r, g, b in list(img.getdata())[::4]:
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            if 0.25 < v < 0.96 and s > 0.28:
                score = s * 1.4 + v * 0.4
                if score > best_score:
                    best_score = score
                    best_hsv = (h, s, v)
        if best_score < 0:
            return None
        h, s, v = best_hsv
        r, g, b = colorsys.hsv_to_rgb(h, max(0.45, min(0.8, s)), max(0.68, min(0.95, v)))
        return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
    except Exception:
        return None


def _norm(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())


class SteamGridDBClient:
    def __init__(self, api_key: str):
        self.api_key = api_key.strip()

    def _get_json(self, path: str, params: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        url = f"{SGDB_API_BASE}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self.api_key}", "User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise RuntimeError("API Key de SteamGridDB inválida (HTTP 401).") from e
            if e.code == 404:
                return {"success": False, "data": []}
            raise RuntimeError(f"HTTP {e.code} en SteamGridDB.") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Error de red: {e.reason}") from e

    def game_by_steam_appid(self, steam_appid: int) -> Optional[Dict[str, Any]]:
        data = self._get_json(f"/games/steam/{steam_appid}")
        return data.get("data") if data.get("success") else None

    def search_games(self, term: str) -> List[Dict[str, Any]]:
        data = self._get_json(f"/search/autocomplete/{urllib.parse.quote(term, safe='')}")
        return data.get("data", []) if data.get("success") and isinstance(data.get("data"), list) else []

    def get_assets(self, kind: str, game_id: int) -> List[Dict[str, Any]]:
        ep = {
            "capsule_p": f"/grids/game/{game_id}",
            "capsule_h": f"/grids/game/{game_id}",
            "hero": f"/heroes/game/{game_id}",
            "logo": f"/logos/game/{game_id}",
        }[kind]
        spec = SLOT_SPECS[kind]
        params: Dict[str, str] = {"types": "static", "mimes": "image/png" if kind == "logo" else "image/png,image/jpeg"}
        if spec["dimensions"]:
            params["dimensions"] = spec["dimensions"]
        data = self._get_json(ep, params=params)
        items = data.get("data") if isinstance(data.get("data"), list) else []
        if not items and spec["dimensions"]:
            params.pop("dimensions", None)
            data = self._get_json(ep, params=params)
            items = data.get("data") if isinstance(data.get("data"), list) else []
            if kind == "capsule_p":
                items = [a for a in items if a.get("height", 0) > a.get("width", 0)]
            elif kind == "capsule_h":
                items = [a for a in items if a.get("width", 0) > a.get("height", 0)]
        return sorted(items, key=lambda x: x.get("score", 0), reverse=True)


def fetch_owned_steam_games(steam_api_key: str, steamid64: str) -> List[GameEntry]:
    params = urllib.parse.urlencode({
        "key": steam_api_key.strip(),
        "steamid": steamid64.strip(),
        "include_appinfo": "1",
        "include_played_free_games": "1",
        "format": "json",
    })
    url = f"https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Steam rechazó la clave o el perfil es privado (HTTP {e.code}).") from e
    raw = payload.get("response", {}).get("games")
    if not raw:
        raise RuntimeError("Steam devolvió 0 juegos. Revisá que 'Detalles del juego' sea Público.")
    return sorted(
        [GameEntry(appid=int(g["appid"]), name=str(g["name"]).strip(), is_non_steam=False, is_installed=False)
         for g in raw if g.get("appid") and g.get("name")],
        key=lambda x: x.name.lower(),
    )


# ---------------------------------------------------------------------------
# API puente Python <-> JavaScript (pywebview)
# ---------------------------------------------------------------------------

class BridgeAPI:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.steam_dir = auto_detect_steam_dir()
        self.user_dirs = list_steam_users(self.steam_dir) if self.steam_dir else []
        self.current_user_dir = self.user_dirs[0] if self.user_dirs else None
        self._cancel_batch = threading.Event()
        self._batch_state: Dict[str, Any] = {
            "running": False, "idx": 0, "total": 0,
            "upd": 0, "skip": 0, "miss": 0, "err": 0, "imgs": 0, "logs": [], "done": False,
        }

    def get_init_state(self) -> Dict[str, Any]:
        auto_sid64 = steamid3_to_steamid64(self.current_user_dir.name) if self.current_user_dir else ""
        return {
            "appName": APP_NAME,
            "appAuthor": APP_AUTHOR,
            "appVersion": APP_VERSION,
            "theme": self.cfg.get("theme", "Glass Dusk"),
            "hasSgdbKey": bool(str(self.cfg.get("api_key", "")).strip()),
            "hasSteamKey": bool(str(self.cfg.get("steam_api_key", "")).strip()),
            "sgdbKey": str(self.cfg.get("api_key", "")),
            "steamKey": str(self.cfg.get("steam_api_key", "")),
            "steamDir": str(self.steam_dir or ""),
            "users": [u.name for u in self.user_dirs],
            "currentUser": self.current_user_dir.name if self.current_user_dir else "",
            "steamId64": str(self.cfg.get("steamid64", "")).strip() or (auto_sid64 or ""),
            "backup": bool(self.cfg.get("backup", True)),
        }

    def save_theme(self, theme: str) -> None:
        self.cfg["theme"] = theme
        save_config(self.cfg)

    def open_url(self, url: str) -> None:
        if url.startswith(("https://", "mailto:")):
            webbrowser.open(url)

    def open_grid_folder(self) -> Dict[str, Any]:
        if not self.current_user_dir:
            return {"ok": False, "error": "No hay perfil de Steam seleccionado."}
        grid_dir = self.current_user_dir / "config" / "grid"
        grid_dir.mkdir(parents=True, exist_ok=True)
        try:
            system = platform.system()
            if system == "Windows":
                os.startfile(str(grid_dir))  # type: ignore[attr-defined]
            elif system == "Darwin":
                import subprocess
                subprocess.Popen(["open", str(grid_dir)])
            else:
                import subprocess
                subprocess.Popen(["xdg-open", str(grid_dir)])
            return {"ok": True, "path": str(grid_dir)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def restore_backup(self, appid: int) -> Dict[str, Any]:
        if not self.current_user_dir:
            return {"ok": False, "error": "No hay perfil de Steam seleccionado."}
        grid_dir = self.current_user_dir / "config" / "grid"
        backup_dir = grid_dir / "backup"
        if not backup_dir.is_dir():
            return {"ok": False, "error": "Todavía no existe la carpeta backup/."}
        restored = 0
        for suffix in ("p", "", "_hero", "_logo"):
            backups = find_existing_slot_files(backup_dir, int(appid), suffix)
            if backups:
                # Si v1.0 dejó varios respaldos, el más antiguo es el más cercano al original.
                bfile = min(backups, key=lambda f: f.stat().st_mtime)
                for old in find_existing_slot_files(grid_dir, int(appid), suffix):
                    old.unlink()
                shutil.copy2(bfile, grid_dir / bfile.name)
                restored += 1
        if restored == 0:
            return {"ok": False, "error": "No hay copias de respaldo para este juego."}
        return {"ok": True, "count": restored}

    def pick_steam_dir(self) -> Optional[Dict[str, Any]]:
        res = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        if not res:
            return None
        p = Path(res[0])
        if not (p / "userdata").is_dir():
            return {"error": "Esa carpeta no contiene 'userdata/'."}
        users = list_steam_users(p)
        return {
            "steamDir": str(p.resolve()),
            "users": [u.name for u in users],
            "steamId64": steamid3_to_steamid64(users[0].name) if users else "",
        }

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.cfg["api_key"] = str(payload.get("sgdbKey", "")).strip()
        self.cfg["steam_api_key"] = str(payload.get("steamKey", "")).strip()
        self.cfg["steamid64"] = str(payload.get("steamId64", "")).strip()
        self.cfg["backup"] = bool(payload.get("backup", True))
        sd = str(payload.get("steamDir", "")).strip()
        if sd and (Path(sd) / "userdata").is_dir():
            self.steam_dir = Path(sd).resolve()
            self.cfg["steam_dir"] = str(self.steam_dir)
            self.user_dirs = list_steam_users(self.steam_dir)
            picked = str(payload.get("currentUser", "")).strip()
            self.current_user_dir = next(
                (u for u in self.user_dirs if u.name == picked),
                self.user_dirs[0] if self.user_dirs else None,
            )
        save_config(self.cfg)
        return self.get_init_state()

    def get_games(self) -> Dict[str, Any]:
        if not self.steam_dir or not self.current_user_dir:
            return {"games": [], "counts": {"installed": 0, "owned": 0, "nonSteam": 0}}
        grid_dir = self.current_user_dir / "config" / "grid"
        auto_sid64 = steamid3_to_steamid64(self.current_user_dir.name) or ""
        sid64 = str(self.cfg.get("steamid64", "")).strip() or auto_sid64

        installed = scan_steam_games(self.steam_dir)
        non_steam = scan_non_steam_games(self.current_user_dir)
        owned = load_owned_cache(sid64) if sid64 else []

        merged: Dict[Tuple[bool, int], GameEntry] = {}
        for g in owned:
            merged[(False, g.appid)] = g
        for g in installed:
            merged[(False, g.appid)] = g
        for g in non_steam:
            merged[(True, g.appid)] = g

        out = []
        for g in sorted(merged.values(), key=lambda x: x.name.lower()):
            out.append({
                "appid": g.appid,
                "name": g.name,
                "isNonSteam": g.is_non_steam,
                "isInstalled": g.is_installed,
                "hasCover": bool(find_existing_slot_files(grid_dir, g.appid, "p")),
            })
        return {"games": out, "counts": {"installed": len(installed), "owned": len(owned), "nonSteam": len(non_steam)}}

    def sync_steam_account(self) -> Dict[str, Any]:
        skey = str(self.cfg.get("steam_api_key", "")).strip()
        sid64 = str(self.cfg.get("steamid64", "")).strip()
        if not sid64 and self.current_user_dir:
            sid64 = steamid3_to_steamid64(self.current_user_dir.name) or ""
        if not skey or not sid64:
            return {"ok": False, "error": "Falta configurar tu Steam Web API Key en Configuración."}
        try:
            owned = fetch_owned_steam_games(skey, sid64)
            save_owned_cache(sid64, owned)
            return {"ok": True, "count": len(owned)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def search_sgdb(self, term: str, appid: Optional[int] = None, is_non_steam: bool = False) -> Dict[str, Any]:
        key = str(self.cfg.get("api_key", "")).strip()
        if not key:
            return {"ok": False, "error": "Falta tu API Key de SteamGridDB."}
        client = SteamGridDBClient(key)
        try:
            matches: List[Dict[str, Any]] = []
            if appid and not is_non_steam:
                exact = client.game_by_steam_appid(int(appid))
                if exact:
                    matches.append(exact)
            seen = {m["id"] for m in matches}
            for m in client.search_games(term):
                if m.get("id") not in seen:
                    matches.append(m)
            return {"ok": True, "matches": matches[:12]}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_assets(self, sgdb_id: int, slot: str) -> Dict[str, Any]:
        key = str(self.cfg.get("api_key", "")).strip()
        if not key:
            return {"ok": False, "error": "Falta tu API Key de SteamGridDB."}
        client = SteamGridDBClient(key)
        try:
            items = client.get_assets(slot, int(sgdb_id))[:9]
            accent = extract_accent_from_url(items[0].get("thumb") or items[0].get("url", "")) if items else None
            return {
                "ok": True,
                "accent": accent,
                "assets": [
                    {
                        "url": a.get("url", ""),
                        "thumb": a.get("thumb") or a.get("url", ""),
                        "width": a.get("width", "?"),
                        "height": a.get("height", "?"),
                        "style": a.get("style", "-"),
                        "author": a.get("author", {}).get("name", "?"),
                        "score": a.get("score", 0),
                    }
                    for a in items
                ],
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def apply_artwork(self, appid: int, slot: str, url: str) -> Dict[str, Any]:
        if not self.current_user_dir:
            return {"ok": False, "error": "No hay perfil de Steam seleccionado."}
        try:
            grid_dir = self.current_user_dir / "config" / "grid"
            dest = save_artwork(grid_dir, int(appid), SLOT_SPECS[slot]["suffix"], url, backup=bool(self.cfg.get("backup", True)))
            return {"ok": True, "file": dest.name}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def auto_apply_game(self, appid: int, sgdb_id: int) -> Dict[str, Any]:
        key = str(self.cfg.get("api_key", "")).strip()
        if not key or not self.current_user_dir:
            return {"ok": False, "error": "Falta API Key o perfil de Steam."}
        client = SteamGridDBClient(key)
        grid_dir = self.current_user_dir / "config" / "grid"
        backup = bool(self.cfg.get("backup", True))
        saved: List[str] = []
        errors: List[str] = []
        for slot_key, spec in SLOT_SPECS.items():
            try:
                assets = client.get_assets(slot_key, int(sgdb_id))
                if assets:
                    save_artwork(grid_dir, int(appid), spec["suffix"], assets[0]["url"], backup=backup)
                    saved.append(spec["label"])
            except Exception as exc:
                errors.append(f"{spec['label']}: {exc}")
        if errors:
            return {"ok": False, "saved": saved, "error": "; ".join(errors)}
        return {"ok": True, "saved": saved}

    def start_batch(self, targets: List[Dict[str, Any]], mode: str) -> Dict[str, Any]:
        key = str(self.cfg.get("api_key", "")).strip()
        if not key or not self.current_user_dir:
            return {"ok": False, "error": "Falta API Key o perfil de Steam."}
        if self._batch_state["running"]:
            return {"ok": False, "error": "Ya hay una actualización en curso."}

        slot_keys = ["capsule_p"] if mode == "vertical" else list(SLOT_SPECS.keys())
        grid_dir = self.current_user_dir / "config" / "grid"
        backup = bool(self.cfg.get("backup", True))
        client = SteamGridDBClient(key)
        self._cancel_batch.clear()
        self._batch_state = {
            "running": True, "idx": 0, "total": len(targets),
            "upd": 0, "skip": 0, "miss": 0, "err": 0, "imgs": 0, "logs": [], "done": False,
        }

        def worker() -> None:
            st = self._batch_state
            for i, g in enumerate(targets, start=1):
                if self._cancel_batch.is_set():
                    break
                st["idx"] = i
                appid = int(g["appid"])
                name = str(g["name"])
                is_ns = bool(g.get("isNonSteam"))
                missing = [k for k in slot_keys if not find_existing_slot_files(grid_dir, appid, SLOT_SPECS[k]["suffix"])]
                if not missing:
                    st["skip"] += 1
                    st["logs"].append({"t": "skip", "msg": f"– {name} (ya tenía todas)"})
                    continue
                try:
                    sg = None if is_ns else client.game_by_steam_appid(appid)
                    if not sg:
                        hits = client.search_games(name)
                        sg = next((h for h in hits if _norm(h.get("name", "")) == _norm(name)), None)
                    if not sg:
                        st["miss"] += 1
                        st["logs"].append({"t": "warn", "msg": f"? {name} (no encontrado en SteamGridDB)"})
                        continue
                    sid = int(sg["id"])
                    saved = []
                    for sk in missing:
                        if self._cancel_batch.is_set():
                            break
                        assets = client.get_assets(sk, sid)
                        if assets:
                            save_artwork(grid_dir, appid, SLOT_SPECS[sk]["suffix"], assets[0]["url"], backup=backup)
                            saved.append(SLOT_SPECS[sk]["label"])
                            st["imgs"] += 1
                    if saved:
                        st["upd"] += 1
                        st["logs"].append({"t": "ok", "msg": f"✓ {name} — {', '.join(saved)}"})
                    else:
                        st["miss"] += 1
                        st["logs"].append({"t": "warn", "msg": f"? {name} (sin imágenes disponibles)"})
                except Exception as exc:
                    st["err"] += 1
                    st["logs"].append({"t": "err", "msg": f"✕ {name} — {exc}"})
            st["running"] = False
            st["done"] = True

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True}

    def get_batch_status(self, offset: int = 0) -> Dict[str, Any]:
        st = self._batch_state
        logs = st["logs"][offset:]
        return {
            "running": st["running"],
            "done": st["done"],
            "idx": st["idx"],
            "total": st["total"],
            "upd": st["upd"],
            "skip": st["skip"],
            "miss": st["miss"],
            "err": st["err"],
            "imgs": st["imgs"],
            "logs": logs,
            "nextOffset": offset + len(logs),
            "cancelled": self._cancel_batch.is_set(),
        }

    def cancel_batch(self) -> None:
        self._cancel_batch.set()


# ---------------------------------------------------------------------------
# Interfaz HTML/CSS/JS — Glass Dusk v2.2.5 / Steam Night / Steam Day
# ---------------------------------------------------------------------------

HTML_UI = r"""<!DOCTYPE html>
<html lang="es" data-theme="Glass Dusk">
<head>
<meta charset="UTF-8">
<title>CoverVault by WeskerGTX</title>
<style>
  :root {
    --accent: #e06b8f;
    --accent-soft: rgba(224, 107, 143, 0.22);
    --bg: #0b0c10;
    --glass: rgba(20, 21, 28, 0.68);
    --glass-strong: rgba(16, 17, 23, 0.84);
    --card: rgba(255, 255, 255, 0.045);
    --card-hover: rgba(255, 255, 255, 0.085);
    --border: rgba(255, 255, 255, 0.09);
    --border-accent: color-mix(in srgb, var(--accent) 42%, rgba(255,255,255,0.08));
    --text: #f3f1f7;
    --muted: #a4a2b3;
    --dim: #737184;
    --ok: #4ade80;
    --warn: #fbbf24;
    --err: #fb7185;
    --radius: 18px;
  }

  [data-theme="Steam Night"] {
    --accent: #4da6ff;
    --bg: #0e141b;
    --glass: rgba(23, 33, 46, 0.94);
    --glass-strong: rgba(19, 28, 38, 0.98);
    --card: rgba(255, 255, 255, 0.05);
    --card-hover: rgba(77, 166, 255, 0.14);
    --border: rgba(255, 255, 255, 0.08);
    --text: #eaf2fb;
    --muted: #8fa3b8;
    --dim: #63778c;
  }

  [data-theme="Steam Day"] {
    --accent: #1a73e8;
    --bg: #e9eef4;
    --glass: rgba(255, 255, 255, 0.86);
    --glass-strong: rgba(255, 255, 255, 0.95);
    --card: rgba(15, 23, 42, 0.04);
    --card-hover: rgba(26, 115, 232, 0.10);
    --border: rgba(15, 23, 42, 0.10);
    --border-accent: rgba(26, 115, 232, 0.45);
    --text: #0f172a;
    --muted: #475569;
    --dim: #64748b;
  }

  [data-theme="Midnight Violet"] {
    --accent: #a78bfa;
    --bg: #0f0c1d;
    --glass: rgba(25, 20, 46, 0.88);
    --glass-strong: rgba(19, 15, 36, 0.96);
    --card: rgba(167, 139, 250, 0.06);
    --card-hover: rgba(167, 139, 250, 0.15);
    --border: rgba(196, 181, 253, 0.12);
    --border-accent: rgba(167, 139, 250, 0.45);
    --text: #f5f3ff;
    --muted: #a89ec9;
    --dim: #736899;
  }

  [data-theme="Cyber Amber"] {
    --accent: #f59e0b;
    --bg: #12110e;
    --glass: rgba(28, 25, 21, 0.92);
    --glass-strong: rgba(20, 18, 15, 0.98);
    --card: rgba(245, 158, 11, 0.06);
    --card-hover: rgba(245, 158, 11, 0.14);
    --border: rgba(253, 230, 138, 0.11);
    --border-accent: rgba(245, 158, 11, 0.45);
    --text: #fefce8;
    --muted: #b5a98f;
    --dim: #7e735c;
  }

  [data-theme="Nordic Frost"] {
    --accent: #88c0d0;
    --bg: #232832;
    --glass: rgba(46, 52, 64, 0.90);
    --glass-strong: rgba(36, 41, 51, 0.97);
    --card: rgba(136, 192, 208, 0.06);
    --card-hover: rgba(136, 192, 208, 0.15);
    --border: rgba(216, 222, 233, 0.10);
    --border-accent: rgba(136, 192, 208, 0.42);
    --text: #eceff4;
    --muted: #a8b2c3;
    --dim: #768196;
  }

  [data-theme="Emerald Forest"] {
    --accent: #34d399;
    --bg: #0b1411;
    --glass: rgba(16, 30, 25, 0.91);
    --glass-strong: rgba(12, 22, 18, 0.98);
    --card: rgba(52, 211, 153, 0.06);
    --card-hover: rgba(52, 211, 153, 0.14);
    --border: rgba(167, 243, 208, 0.11);
    --border-accent: rgba(52, 211, 153, 0.44);
    --text: #ecfdf5;
    --muted: #98b8ac;
    --dim: #618075;
  }

  [data-theme="Oceanic Teal"] {
    --accent: #2dd4bf;
    --bg: #091318;
    --glass: rgba(14, 28, 36, 0.91);
    --glass-strong: rgba(10, 21, 27, 0.98);
    --card: rgba(45, 212, 191, 0.06);
    --card-hover: rgba(45, 212, 191, 0.15);
    --border: rgba(153, 246, 228, 0.11);
    --border-accent: rgba(45, 212, 191, 0.44);
    --text: #f0fdfa;
    --muted: #92b2b8;
    --dim: #5c7d85;
  }

  [data-theme="Sunset Coral"] {
    --accent: #ff8a65;
    --bg: #170f14;
    --glass: rgba(34, 21, 28, 0.91);
    --glass-strong: rgba(24, 15, 20, 0.98);
    --card: rgba(255, 138, 101, 0.06);
    --card-hover: rgba(255, 138, 101, 0.15);
    --border: rgba(255, 204, 188, 0.12);
    --border-accent: rgba(255, 138, 101, 0.45);
    --text: #fff7ed;
    --muted: #c4a4a8;
    --dim: #8a6c70;
  }

  [data-theme="Sakura Light"] {
    --accent: #e11d48;
    --bg: #f8f1f4;
    --glass: rgba(255, 250, 252, 0.90);
    --glass-strong: rgba(255, 255, 255, 0.97);
    --card: rgba(225, 29, 72, 0.05);
    --card-hover: rgba(225, 29, 72, 0.12);
    --border: rgba(190, 24, 93, 0.12);
    --border-accent: rgba(225, 29, 72, 0.40);
    --text: #2a121b;
    --muted: #704958;
    --dim: #9c7483;
  }

  [data-theme="Monochrome Pro"] {
    --accent: #e4e4e7;
    --bg: #0c0c0e;
    --glass: rgba(22, 22, 26, 0.92);
    --glass-strong: rgba(15, 15, 18, 0.98);
    --card: rgba(255, 255, 255, 0.05);
    --card-hover: rgba(255, 255, 255, 0.12);
    --border: rgba(255, 255, 255, 0.10);
    --border-accent: rgba(228, 228, 231, 0.38);
    --text: #fafafa;
    --muted: #a1a1aa;
    --dim: #71717a;
  }

    [data-theme="Crimson Velvet"] {
    --accent: #f43f5e;
    --bg: #140b0e;
    --glass: rgba(32, 17, 22, 0.92);
    --glass-strong: rgba(23, 12, 16, 0.98);
    --card: rgba(244, 63, 94, 0.06);
    --card-hover: rgba(244, 63, 94, 0.15);
    --border: rgba(253, 164, 175, 0.11);
    --border-accent: rgba(244, 63, 94, 0.44);
    --text: #fff1f2;
    --muted: #c29aa3;
    --dim: #8a646e;
  }

  .theme-menu-wrap { position: relative; }
  .theme-dropdown {
    position: absolute; top: calc(100% + 8px); right: 0; z-index: 60;
    min-width: 210px; padding: 6px; border-radius: 14px;
    background: var(--glass-strong); backdrop-filter: blur(22px);
    border: 1px solid var(--border-accent);
    box-shadow: 0 18px 40px rgba(0, 0, 0, 0.45);
    display: none; flex-direction: column; gap: 2px;
  }
  .theme-dropdown.open { display: flex; }
  .theme-opt {
    display: flex; align-items: center; gap: 10px;
    padding: 8px 11px; border-radius: 9px; border: none;
    background: transparent; color: var(--text); font-size: 12px; font-weight: 500;
    cursor: pointer; text-align: left; transition: background 0.15s ease;
  }
  .theme-opt:hover { background: var(--card-hover); }
  .theme-opt.active { background: var(--card-hover); font-weight: 700; }
  .theme-swatch {
    width: 12px; height: 12px; border-radius: 99px; flex-shrink: 0;
    box-shadow: 0 0 0 1px rgba(255,255,255,0.22);
  }
  .theme-check { margin-left: auto; color: var(--accent); font-size: 11px; }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { height: 100%; overflow: hidden; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; color: var(--text); background: var(--bg); }

  /* Fondo dinámico difuminado + grano sutil (estilo Glass Dusk) */
  .bg-art {
    position: fixed; inset: -30px; z-index: 0;
    background-size: cover; background-position: center;
    filter: blur(42px) saturate(140%) brightness(0.42);
    opacity: 0; transition: opacity 0.6s ease, background-image 0.5s ease;
    pointer-events: none;
  }
  [data-theme="Glass Dusk"] .bg-art.visible { opacity: 0.72; }
  .bg-grain {
    position: fixed; inset: 0; z-index: 1; pointer-events: none; opacity: 0.16;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.88' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.55'/%3E%3C/svg%3E");
  }
  [data-theme="Steam Day"] .bg-grain, [data-theme="Sakura Light"] .bg-grain { opacity: 0.04; }

  .app {
    position: relative; z-index: 2;
    display: flex; flex-direction: column; height: 100vh; padding: 12px; gap: 12px;
  }

  /* Header estilo Steam / Millennium */
  .topbar {
    display: flex; align-items: center; justify-content: space-between;
    padding: 10px 18px; border-radius: 16px;
    background: var(--glass); backdrop-filter: blur(24px);
    border: 1px solid var(--border); position: relative; z-index: 20;
  }
  .brand { display: flex; align-items: baseline; gap: 10px; }
  .brand h1 { font-size: 16px; font-weight: 700; letter-spacing: 0.4px; }
  .brand span { font-size: 12px; color: var(--accent); font-weight: 600; transition: color 0.4s; }

  .nav-pills { display: flex; align-items: center; gap: 8px; }
  .pill-btn, .theme-select {
    appearance: none; border: 1px solid var(--border); background: var(--card);
    color: var(--text); font-size: 12px; font-weight: 600;
    padding: 7px 14px; border-radius: 999px; cursor: pointer;
    transition: all 0.18s ease; outline: none;
  }
  .pill-btn:hover, .theme-select:hover { background: var(--card-hover); border-color: var(--border-accent); }
  .pill-btn.primary { background: var(--accent); color: #0c0d12; border-color: transparent; }
  .pill-btn.primary:hover { filter: brightness(1.1); }
  .theme-select option { background: #14151c; color: #f3f1f7; }

  .status-dot {
    font-size: 11px; padding: 5px 10px; border-radius: 999px;
    background: var(--card); border: 1px solid var(--border); color: var(--muted);
  }
  .status-dot.ok { color: var(--ok); border-color: rgba(74, 222, 128, 0.35); }
  .status-dot.warn { color: var(--warn); border-color: rgba(251, 191, 36, 0.35); }

  /* Workspace de 2 paneles de cristal ahumado */
  .main { display: flex; flex: 1; gap: 12px; min-height: 0; }

  .glass-pane {
    background: var(--glass); backdrop-filter: blur(26px);
    border: 1px solid var(--border-accent); border-radius: var(--radius);
    transition: border-color 0.45s ease;
    display: flex; flex-direction: column; overflow: hidden;
  }

  .sidebar { width: 320px; flex-shrink: 0; }
  .sidebar-head { padding: 14px 14px 10px; border-bottom: 1px solid var(--border); }
  .sidebar-title { font-size: 13px; font-weight: 700; margin-bottom: 9px; display: flex; justify-content: space-between; }
  .sidebar-title small { color: var(--muted); font-weight: 600; }

  .search-input {
    width: 100%; padding: 8px 12px; border-radius: 999px;
    background: rgba(0,0,0,0.28); border: 1px solid var(--border);
    color: var(--text); font-size: 12px; outline: none; transition: border-color 0.2s;
  }
  [data-theme="Steam Day"] .search-input, [data-theme="Sakura Light"] .search-input { background: rgba(255,255,255,0.92); }
  .search-input:focus { border-color: var(--accent); }

  .filters { display: flex; gap: 6px; margin-top: 9px; flex-wrap: wrap; }
  .chip {
    font-size: 11px; padding: 4px 10px; border-radius: 999px; cursor: pointer;
    border: 1px solid var(--border); color: var(--muted); background: var(--card); user-select: none;
    transition: all 0.16s ease;
  }
  .chip.active { background: var(--accent); color: #0c0d12; border-color: transparent; font-weight: 600; }

  .game-list { flex: 1; overflow-y: auto; padding: 8px; }
  .game-item {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 8px 10px; border-radius: 11px; cursor: pointer; font-size: 12.5px;
    color: var(--text); transition: all 0.15s ease; margin-bottom: 2px;
  }
  .game-item:hover { background: var(--card-hover); }
  .game-item.selected { background: var(--accent-soft); box-shadow: inset 0 0 0 1px var(--border-accent); }
  .game-item .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
  .game-item .badge { font-size: 10px; padding: 2px 7px; border-radius: 999px; background: var(--card); color: var(--dim); flex-shrink: 0; }
  .game-item .check { color: var(--ok); font-weight: 700; width: 13px; text-align: center; flex-shrink: 0; }

  /* Panel principal derecho */
  .stage { flex: 1; min-width: 0; }
  .stage-head { padding: 18px 22px 12px; border-bottom: 1px solid var(--border); }
  .game-title { font-size: 22px; font-weight: 700; letter-spacing: -0.2px; }
  .game-meta { font-size: 12px; color: var(--muted); margin-top: 3px; }

  .sgdb-bar { display: flex; gap: 8px; margin-top: 12px; align-items: center; }
  .sgdb-bar input { flex: 1; max-width: 280px; }
  .sgdb-bar select {
    flex: 1; padding: 8px 12px; border-radius: 999px; background: rgba(0,0,0,0.28);
    border: 1px solid var(--border); color: var(--text); font-size: 12px; outline: none;
  }
  [data-theme="Steam Day"] .sgdb-bar select, [data-theme="Sakura Light"] .sgdb-bar select { background: rgba(255,255,255,0.92); }

  .tabs { display: flex; gap: 8px; padding: 12px 22px 4px; flex-wrap: wrap; }
  .tab {
    padding: 7px 14px; border-radius: 999px; font-size: 12px; font-weight: 600;
    background: var(--card); color: var(--muted); border: 1px solid var(--border);
    cursor: pointer; transition: all 0.16s ease;
  }
  .tab:hover { background: var(--card-hover); color: var(--text); }
  .tab.active { background: var(--accent); color: #0c0d12; border-color: transparent; }

  .gallery {
    flex: 1; overflow-y: auto; padding: 14px 22px 20px;
    display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
    gap: 14px; align-content: start;
  }
  .gallery.wide { grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); }
  .empty-state { grid-column: 1 / -1; text-align: center; color: var(--muted); padding: 60px 20px; font-size: 13px; }

  .art-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 14px;
    padding: 8px; cursor: pointer; transition: all 0.18s ease;
    display: flex; flex-direction: column; gap: 8px;
  }
  .art-card:hover { transform: translateY(-2px); background: var(--card-hover); border-color: var(--border-accent); }
  .art-card.selected { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-soft); }
  .art-card img { width: 100%; border-radius: 9px; object-fit: cover; background: rgba(0,0,0,0.35); display: block; }
  .art-card.vertical img { aspect-ratio: 2 / 3; }
  .art-card.horizontal img { aspect-ratio: 920 / 430; }
  .art-card.hero img { aspect-ratio: 1920 / 620; }
  .art-card.logo img { aspect-ratio: 2 / 1; object-fit: contain; padding: 8px; }
  .art-info { font-size: 11px; color: var(--muted); text-align: center; line-height: 1.35; }
  .art-info b { color: var(--text); font-weight: 600; }

  .action-bar {
    display: flex; align-items: center; justify-content: space-between;
    padding: 12px 22px; border-top: 1px solid var(--border); gap: 10px;
  }
  .action-left { display: flex; gap: 8px; }

  /* Scrollbars finos */
  ::-webkit-scrollbar { width: 7px; height: 7px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.16); border-radius: 99px; }
  [data-theme="Steam Day"] ::-webkit-scrollbar-thumb { background: rgba(15,23,42,0.22); }

  /* Footer */
  .footer {
    display: flex; justify-content: space-between; align-items: center;
    padding: 6px 16px; font-size: 11.5px; color: var(--muted);
    background: var(--glass); backdrop-filter: blur(18px);
    border: 1px solid var(--border); border-radius: 12px;
  }

  /* Modales de cristal */
  .modal-backdrop {
    position: fixed; inset: 0; z-index: 50; display: none;
    align-items: center; justify-content: center;
    background: rgba(0, 0, 0, 0.58); backdrop-filter: blur(10px);
  }
  .modal-backdrop.open { display: flex; }
  .modal {
    width: min(620px, 92vw); max-height: 86vh; overflow-y: auto;
    background: var(--glass-strong); border: 1px solid var(--border-accent);
    border-radius: 20px; padding: 22px 24px;
    box-shadow: 0 24px 60px rgba(0,0,0,0.5);
  }
  .modal h2 { font-size: 17px; margin-bottom: 4px; }
  .modal .sub { font-size: 12px; color: var(--muted); margin-bottom: 16px; }
  .modal-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; margin-bottom: 12px; font-size: 12.5px; line-height: 1.55;
  }
  .modal-card h3 { font-size: 13px; color: var(--accent); margin-bottom: 6px; }
  .field { margin-bottom: 12px; }
  .field label { display: block; font-size: 12px; font-weight: 600; margin-bottom: 5px; color: var(--muted); }
  .field-row { display: flex; gap: 8px; }
  .field input, .field select {
    width: 100%; padding: 9px 12px; border-radius: 10px;
    background: rgba(0,0,0,0.3); border: 1px solid var(--border); color: var(--text); outline: none; font-size: 12.5px;
  }
  [data-theme="Steam Day"] .field input, [data-theme="Steam Day"] .field select { background: #fff; }
  .modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }

  .progress-track { height: 8px; border-radius: 99px; background: rgba(255,255,255,0.08); overflow: hidden; margin: 10px 0; }
  .progress-fill { height: 100%; width: 0%; background: var(--accent); transition: width 0.25s ease; }
  .log-box {
    height: 240px; overflow-y: auto; border-radius: 12px;
    background: rgba(0,0,0,0.35); border: 1px solid var(--border);
    padding: 10px 12px; font-family: Consolas, monospace; font-size: 11.5px; line-height: 1.5;
  }
  .log-ok { color: var(--ok); }
  .log-skip { color: var(--dim); }
  .log-warn { color: var(--warn); }
  .log-err { color: var(--err); }
</style>
</head>
<body>
<div class="bg-art" id="bgArt"></div>
<div class="bg-grain"></div>

<div class="app">
  <header class="topbar">
    <div class="brand">
      <h1 id="appTitle">CoverVault</h1>
      <span id="appAuthor">by WeskerGTX • v1.0</span>
    </div>
    <div class="nav-pills">
      <span class="status-dot" id="pillSgdb">● SGDB</span>
      <span class="status-dot" id="pillSteam">● Steam</span>
      <div class="theme-menu-wrap" id="themeMenuWrap">
        <button class="pill-btn" id="themesBtn" onclick="toggleThemeMenu(event)">✦ Themes ▾</button>
        <div class="theme-dropdown" id="themeDropdown"></div>
      </div>
      <button class="pill-btn" onclick="syncAccount()">↻ Sincronizar</button>
      <button class="pill-btn" onclick="openSettings()">⚙ Configuración</button>
      <button class="pill-btn" onclick="openModal('helpModal')">? Ayuda</button>
    </div>
  </header>

  <main class="main">
    <aside class="glass-pane sidebar">
      <div class="sidebar-head">
        <div class="sidebar-title">
          <span>Biblioteca</span>
          <small id="gameCount">0 juegos</small>
        </div>
        <input class="search-input" id="filterInput" placeholder="Buscar juego o AppID…" oninput="renderGameList()">
        <div class="filters">
          <div class="chip active" id="chipSteam" onclick="toggleChip('steam')">Steam</div>
          <div class="chip active" id="chipNonSteam" onclick="toggleChip('nonSteam')">No-Steam</div>
          <div class="chip" id="chipInstalled" onclick="toggleChip('installed')">Instalados</div>
        </div>
      </div>
      <div class="game-list" id="gameList"></div>
    </aside>

    <section class="glass-pane stage">
      <div class="stage-head">
        <div class="game-title" id="gameTitle">Elegí un juego de tu biblioteca</div>
        <div class="game-meta" id="gameMeta">Seleccioná cualquier juego a la izquierda para buscar y previsualizar sus portadas.</div>
        <div class="sgdb-bar">
          <input class="search-input" id="sgdbQuery" placeholder="Buscar en SteamGridDB…" onkeydown="if(event.key==='Enter') manualSearch()">
          <button class="pill-btn" onclick="manualSearch()">Buscar</button>
          <select id="matchSelect" onchange="onMatchChange()"></select>
        </div>
      </div>

      <div class="tabs">
        <button class="tab active" data-slot="capsule_p" onclick="selectSlot('capsule_p')">Vertical (600×900)</button>
        <button class="tab" data-slot="capsule_h" onclick="selectSlot('capsule_h')">Horizontal (920×430)</button>
        <button class="tab" data-slot="hero" onclick="selectSlot('hero')">Hero (1920×620)</button>
        <button class="tab" data-slot="logo" onclick="selectSlot('logo')">Logo PNG</button>
      </div>

      <div class="gallery" id="gallery">
        <div class="empty-state">Las portadas aparecerán acá cuando elijas un juego.</div>
      </div>

      <div class="action-bar">
        <div class="action-left">
          <button class="pill-btn primary" onclick="applySelected()">Aplicar imagen seleccionada</button>
          <button class="pill-btn" onclick="autoApplyFour()">Auto-aplicar los 4 tipos</button>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="pill-btn" onclick="restoreBackup()">↺ Restaurar backup</button>
          <button class="pill-btn" onclick="openGridFolder()">📁 Carpeta grid</button>
          <button class="pill-btn" onclick="openModal('batchOptModal')">Actualizar faltantes…</button>
        </div>
      </div>
    </section>
  </main>

  <footer class="footer">
    <span id="statusText">Listo.</span>
    <span id="footerInfo">Reiniciá Steam después de aplicar portadas nuevas.</span>
  </footer>
</div>

<!-- Modal Ayuda / API Keys -->
<div class="modal-backdrop" id="helpModal">
  <div class="modal">
    <h2>Cómo conseguir tus API Keys</h2>
    <p class="sub">Ambas claves son gratuitas y se guardan solo en tu PC (~/.steamgrid_sync.json).</p>
    <div class="modal-card">
      <h3>1. SteamGridDB API Key (Obligatoria)</h3>
      <p>Sirve para buscar y descargar portadas, fondos Hero y logos.<br>
      • Iniciá sesión en SteamGridDB con Steam.<br>
      • Perfil → Preferences → API → <b>Generate API Key</b>.<br>
      • Copiá el código y pegalo en <b>⚙ Configuración</b>.</p>
      <div style="margin-top:10px">
        <button class="pill-btn primary" onclick="pywebview.api.open_url('https://www.steamgriddb.com/profile/preferences/api')">Abrir SteamGridDB API ↗</button>
      </div>
    </div>
    <div class="modal-card">
      <h3>2. Steam Web API Key (Opcional — para ver toda tu cuenta)</h3>
      <p>Sin esta clave solo ves juegos instalados y No-Steam. Con ella cargás los 1000+ juegos de tu cuenta.<br>
      • En <b>Domain Name</b> escribí <code>localhost</code>.<br>
      • En Steam → Editar perfil → Privacidad, poné <b>Detalles del juego</b> en <b>Público</b>.</p>
      <div style="margin-top:10px">
        <button class="pill-btn" onclick="pywebview.api.open_url('https://steamcommunity.com/dev/apikey')">Abrir Steam Web API ↗</button>
      </div>
    </div>
    <div class="modal-card" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
      <div>
        <h3 style="margin-bottom:2px;">Contacto y soporte</h3>
        <span style="color:var(--muted);font-size:12px;">CoverVault v1.0 by WeskerGTX • weskergtx@gmail.com</span>
      </div>
      <button class="pill-btn" onclick="pywebview.api.open_url('mailto:weskergtx@gmail.com')">Enviar correo</button>
    </div>
    <div class="modal-actions">
      <button class="pill-btn" onclick="closeModal('helpModal')">Cerrar</button>
      <button class="pill-btn primary" onclick="closeModal('helpModal'); openSettings();">Ir a Configuración</button>
    </div>
  </div>
</div>

<!-- Modal Configuración -->
<div class="modal-backdrop" id="settingsModal">
  <div class="modal">
    <h2>Configuración y API Keys</h2>
    <p class="sub">Si compartís el .exe, en otra PC arranca vacío para que cada usuario cargue sus propios datos.</p>
    <div class="field">
      <label>SteamGridDB API Key (obligatoria)</label>
      <input type="password" id="cfgSgdbKey" placeholder="Pegá tu API Key de SteamGridDB">
    </div>
    <div class="field">
      <label>Steam Web API Key (opcional — biblioteca completa)</label>
      <input type="password" id="cfgSteamKey" placeholder="Pegá tu Steam Web API Key">
    </div>
    <div class="field">
      <label>Carpeta de Steam</label>
      <div class="field-row">
        <input type="text" id="cfgSteamDir">
        <button class="pill-btn" onclick="pickSteamDir()">Elegir…</button>
      </div>
    </div>
    <div class="field-row">
      <div class="field" style="flex:1">
        <label>Perfil local (userdata)</label>
        <select id="cfgUser"></select>
      </div>
      <div class="field" style="flex:1">
        <label>SteamID64</label>
        <input type="text" id="cfgSteamId64">
      </div>
    </div>
    <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted);cursor:pointer;">
      <input type="checkbox" id="cfgBackup" checked> Hacer respaldo en config/grid/backup/ antes de reemplazar
    </label>
    <div class="modal-actions">
      <button class="pill-btn" onclick="closeModal('settingsModal')">Cancelar</button>
      <button class="pill-btn" onclick="saveSettings(false)">Guardar</button>
      <button class="pill-btn primary" onclick="saveSettings(true)">Guardar y sincronizar</button>
    </div>
  </div>
</div>

<!-- Modal Opciones Actualizar Faltantes -->
<div class="modal-backdrop" id="batchOptModal">
  <div class="modal">
    <h2>Actualizar portadas faltantes</h2>
    <p class="sub" id="batchOptSub">Se procesarán 1 por 1 los juegos visibles en tu lista.</p>
    <div class="modal-card" style="display:flex;flex-direction:column;gap:8px;">
      <label style="cursor:pointer"><input type="radio" name="batchMode" value="all" checked> Los 4 tipos (Vertical, Horizontal, Hero y Logo)</label>
      <label style="cursor:pointer"><input type="radio" name="batchMode" value="vertical"> Solo portada vertical 600×900 (más rápido)</label>
    </div>
    <div class="modal-actions">
      <button class="pill-btn" onclick="closeModal('batchOptModal')">Cancelar</button>
      <button class="pill-btn primary" onclick="startBatch()">Iniciar</button>
    </div>
  </div>
</div>

<!-- Modal Progreso en Vivo -->
<div class="modal-backdrop" id="batchProgModal">
  <div class="modal">
    <h2 id="batchTitle">Procesando…</h2>
    <p class="sub" id="batchStats">Actualizados: 0 • Omitidos: 0 • Sin coincidencia: 0 • Errores: 0</p>
    <div class="progress-track"><div class="progress-fill" id="batchBar"></div></div>
    <div class="log-box" id="batchLog"></div>
    <div class="modal-actions">
      <button class="pill-btn" id="batchBtn" onclick="cancelBatch()">Cancelar</button>
    </div>
  </div>
</div>

<script>
  let state = {
    games: [], filtered: [], filters: { steam: true, nonSteam: true, installed: false },
    selectedGame: null, matches: [], sgdbId: null, slot: 'capsule_p',
    assets: [], selectedAssetIdx: 0, batchTimer: null, batchOffset: 0
  };

  function setStatus(msg) { document.getElementById('statusText').textContent = msg; }
  function openModal(id) {
    if (id === 'batchOptModal') {
      document.getElementById('batchOptSub').textContent =
        `Se procesarán 1 por 1 los ${state.filtered.length} juegos visibles en la lista (podés filtrar por 'Instalados' antes).`;
    }
    document.getElementById(id).classList.add('open');
  }
  function closeModal(id) { document.getElementById(id).classList.remove('open'); }

  function setAccent(hex) {
    if (!hex) return;
    document.documentElement.style.setProperty('--accent', hex);
    document.documentElement.style.setProperty('--accent-soft', hex + '36');
  }

  const THEME_LIST = [
    { id: 'Glass Dusk', label: 'Glass Dusk (dinámico)', color: '#e06b8f' },
    { id: 'Steam Night', label: 'Steam Night', color: '#4da6ff' },
    { id: 'Steam Day', label: 'Steam Day', color: '#1a73e8' },
    { id: 'Midnight Violet', label: 'Midnight Violet', color: '#a78bfa' },
    { id: 'Cyber Amber', label: 'Cyber Amber', color: '#f59e0b' },
    { id: 'Nordic Frost', label: 'Nordic Frost', color: '#88c0d0' },
    { id: 'Crimson Velvet', label: 'Crimson Velvet', color: '#f43f5e' },
    { id: 'Emerald Forest', label: 'Emerald Forest', color: '#34d399' },
    { id: 'Oceanic Teal', label: 'Oceanic Teal', color: '#2dd4bf' },
    { id: 'Sunset Coral', label: 'Sunset Coral', color: '#ff8a65' },
    { id: 'Sakura Light', label: 'Sakura Light', color: '#e11d48' },
    { id: 'Monochrome Pro', label: 'Monochrome Pro', color: '#e4e4e7' },
  ];

  function esc(v) {
    return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  function cssUrl(v) {
    return `url("${String(v ?? '').replace(/["\\\n\r]/g, encodeURIComponent)}")`;
  }

  function renderThemeMenu(activeTheme) {
    const dd = document.getElementById('themeDropdown');
    if (!dd) return;
    dd.innerHTML = '';
    for (const item of THEME_LIST) {
      const btn = document.createElement('button');
      btn.className = 'theme-opt' + (item.id === activeTheme ? ' active' : '');
      btn.innerHTML = `<span class="theme-swatch" style="background:${item.color}"></span><span>${item.label}</span><span class="theme-check">${item.id === activeTheme ? '✓' : ''}</span>`;
      btn.onclick = () => {
        changeTheme(item.id);
        dd.classList.remove('open');
      };
      dd.appendChild(btn);
    }
  }

  function toggleThemeMenu(e) {
    e.stopPropagation();
    document.getElementById('themeDropdown').classList.toggle('open');
  }

  document.addEventListener('click', (e) => {
    const wrap = document.getElementById('themeMenuWrap');
    if (wrap && !wrap.contains(e.target)) {
      document.getElementById('themeDropdown').classList.remove('open');
    }
  });

  async function changeTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    if (theme !== 'Glass Dusk') {
      document.documentElement.style.removeProperty('--accent');
      document.documentElement.style.removeProperty('--accent-soft');
    }
    renderThemeMenu(theme);
    await pywebview.api.save_theme(theme);
  }

  function updatePills(init) {
    const sg = document.getElementById('pillSgdb');
    sg.textContent = init.hasSgdbKey ? '● SGDB OK' : '● Falta SGDB Key';
    sg.className = 'status-dot ' + (init.hasSgdbKey ? 'ok' : 'warn');
    const st = document.getElementById('pillSteam');
    st.textContent = init.hasSteamKey ? '● Cuenta Steam' : '● Solo instalados';
    st.className = 'status-dot ' + (init.hasSteamKey ? 'ok' : '');
  }

  async function bootstrap() {
    const init = await pywebview.api.get_init_state();
    document.getElementById('appTitle').textContent = init.appName;
    document.getElementById('appAuthor').textContent = `${init.appAuthor} • ${init.appVersion}`;
    renderThemeMenu(init.theme);
    document.documentElement.setAttribute('data-theme', init.theme);
    updatePills(init);
    await loadGames();
    if (!init.hasSgdbKey) openModal('helpModal');
  }

  async function loadGames() {
    const res = await pywebview.api.get_games();
    state.games = res.games || [];
    renderGameList();
    setStatus(`Biblioteca lista: ${state.games.length} juegos (${res.counts.installed} instalados, ${res.counts.owned} de cuenta, ${res.counts.nonSteam} No-Steam).`);
  }

  function toggleChip(key) {
    state.filters[key] = !state.filters[key];
    document.getElementById({steam:'chipSteam',nonSteam:'chipNonSteam',installed:'chipInstalled'}[key])
      .classList.toggle('active', state.filters[key]);
    renderGameList();
  }

  function renderGameList() {
    const q = document.getElementById('filterInput').value.trim().toLowerCase();
    state.filtered = state.games.filter(g => {
      if (g.isNonSteam && !state.filters.nonSteam) return false;
      if (!g.isNonSteam && !state.filters.steam) return false;
      if (state.filters.installed && !g.isInstalled) return false;
      if (q && !g.name.toLowerCase().includes(q) && String(g.appid) !== q) return false;
      return true;
    });
    document.getElementById('gameCount').textContent = `${state.filtered.length} juegos`;
    const list = document.getElementById('gameList');
    list.innerHTML = '';
    const slice = state.filtered.slice(0, 600);
    for (const g of slice) {
      const el = document.createElement('div');
      el.className = 'game-item' + (state.selectedGame && state.selectedGame.appid === g.appid ? ' selected' : '');
      const tag = g.isNonSteam ? 'No-Steam' : (g.isInstalled ? 'Inst' : 'Cuenta');
      el.innerHTML = `<span class="check">${g.hasCover ? '✓' : ''}</span><span class="name"></span><span class="badge">${tag}</span>`;
      el.querySelector('.name').textContent = g.name;
      el.onclick = () => selectGame(g);
      list.appendChild(el);
    }
    if (state.filtered.length > 600) {
      const more = document.createElement('div');
      more.style.cssText = 'text-align:center;color:var(--dim);font-size:11px;padding:10px;';
      more.textContent = `Mostrando 600 de ${state.filtered.length}. Usá el buscador para filtrar.`;
      list.appendChild(more);
    }
  }

  async function selectGame(g) {
    state.selectedGame = g;
    renderGameList();
    document.getElementById('gameTitle').textContent = g.name;
    document.getElementById('gameMeta').textContent = `${g.isNonSteam ? 'No-Steam' : (g.isInstalled ? 'Instalado' : 'En tu cuenta')}  •  AppID: ${g.appid}`;
    document.getElementById('sgdbQuery').value = g.name;
    document.getElementById('gallery').innerHTML = '<div class="empty-state">Buscando en SteamGridDB…</div>';
    setStatus(`Buscando '${g.name}' en SteamGridDB…`);
    const res = await pywebview.api.search_sgdb(g.name, g.appid, g.isNonSteam);
    handleMatches(res);
  }

  async function manualSearch() {
    const term = document.getElementById('sgdbQuery').value.trim();
    if (!term) return;
    document.getElementById('gallery').innerHTML = '<div class="empty-state">Buscando…</div>';
    const res = await pywebview.api.search_sgdb(term, null, true);
    handleMatches(res);
  }

  function handleMatches(res) {
    if (!res.ok) {
      document.getElementById('gallery').innerHTML = `<div class="empty-state">${esc(res.error)}</div>`;
      setStatus(res.error);
      return;
    }
    state.matches = res.matches || [];
    const sel = document.getElementById('matchSelect');
    sel.innerHTML = '';
    if (!state.matches.length) {
      document.getElementById('gallery').innerHTML = '<div class="empty-state">No se encontraron coincidencias en SteamGridDB.</div>';
      setStatus('Sin coincidencias.');
      return;
    }
    state.matches.forEach(m => {
      const opt = document.createElement('option');
      opt.value = m.id;
      opt.textContent = `${m.verified ? '✓ ' : ''}${m.name} (ID: ${m.id})`;
      sel.appendChild(opt);
    });
    state.sgdbId = state.matches[0].id;
    loadAssets();
  }

  function onMatchChange() {
    state.sgdbId = Number(document.getElementById('matchSelect').value);
    loadAssets();
  }

  function selectSlot(slot) {
    state.slot = slot;
    document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.slot === slot));
    if (state.sgdbId) loadAssets();
  }

  async function loadAssets() {
    const gal = document.getElementById('gallery');
    gal.className = 'gallery' + (state.slot === 'capsule_p' ? '' : ' wide');
    gal.innerHTML = '<div class="empty-state">Cargando portadas…</div>';
    const res = await pywebview.api.get_assets(state.sgdbId, state.slot);
    if (!res.ok) { gal.innerHTML = `<div class="empty-state">${esc(res.error)}</div>`; return; }
    state.assets = res.assets || [];
    if (res.accent && document.documentElement.getAttribute('data-theme') === 'Glass Dusk') {
      setAccent(res.accent);
    }
    if (!state.assets.length) {
      gal.innerHTML = '<div class="empty-state">No hay imágenes disponibles en esta categoría.</div>';
      return;
    }
    const bg = document.getElementById('bgArt');
    bg.style.backgroundImage = cssUrl(state.assets[0].thumb);
    bg.classList.add('visible');

    gal.innerHTML = '';
    const cls = state.slot === 'capsule_p' ? 'vertical' : (state.slot === 'capsule_h' ? 'horizontal' : state.slot);
    state.assets.forEach((a, i) => {
      const card = document.createElement('div');
      card.className = `art-card ${cls}` + (i === 0 ? ' selected' : '');
      card.innerHTML = `<img src="${esc(a.thumb)}" loading="lazy"><div class="art-info"><b>${esc(a.width)}×${esc(a.height)}</b> • ${esc(a.style)}<br>${esc(a.author)} • ★ ${esc(a.score)}</div>`;
      card.onclick = () => {
        state.selectedAssetIdx = i;
        document.querySelectorAll('.art-card').forEach((c, idx) => c.classList.toggle('selected', idx === i));
        bg.style.backgroundImage = cssUrl(a.thumb);
      };
      gal.appendChild(card);
    });
    state.selectedAssetIdx = 0;
    setStatus(`Mostrando ${state.assets.length} opciones.`);
  }

  async function applySelected() {
    if (!state.selectedGame || !state.assets[state.selectedAssetIdx]) return;
    const url = state.assets[state.selectedAssetIdx].url;
    setStatus(`Guardando portada de '${state.selectedGame.name}'…`);
    const res = await pywebview.api.apply_artwork(state.selectedGame.appid, state.slot, url);
    if (res.ok) {
      setStatus(`✓ Guardado ${res.file}. Reiniciá Steam para ver el cambio.`);
      await loadGames();
    } else setStatus('Error: ' + res.error);
  }

  async function autoApplyFour() {
    if (!state.selectedGame || !state.sgdbId) return;
    setStatus(`Descargando los 4 tipos para '${state.selectedGame.name}'…`);
    const res = await pywebview.api.auto_apply_game(state.selectedGame.appid, state.sgdbId);
    if (res.ok) {
      setStatus(`✓ Listo: ${res.saved.join(', ') || 'sin imágenes'}. Reiniciá Steam.`);
      await loadGames();
    } else {
      await loadGames();
      setStatus('Error: ' + res.error);
    }
  }

  async function openSettings() {
    const init = await pywebview.api.get_init_state();
    document.getElementById('cfgSgdbKey').value = init.sgdbKey;
    document.getElementById('cfgSteamKey').value = init.steamKey;
    document.getElementById('cfgSteamDir').value = init.steamDir;
    document.getElementById('cfgSteamId64').value = init.steamId64;
    document.getElementById('cfgBackup').checked = init.backup;
    const sel = document.getElementById('cfgUser');
    sel.innerHTML = '';
    init.users.forEach(u => {
      const o = document.createElement('option');
      o.value = u; o.textContent = u;
      if (u === init.currentUser) o.selected = true;
      sel.appendChild(o);
    });
    openModal('settingsModal');
  }

  async function pickSteamDir() {
    const res = await pywebview.api.pick_steam_dir();
    if (!res) return;
    if (res.error) { alert(res.error); return; }
    document.getElementById('cfgSteamDir').value = res.steamDir;
    const sel = document.getElementById('cfgUser');
    sel.innerHTML = '';
    res.users.forEach(u => { const o = document.createElement('option'); o.value = u; o.textContent = u; sel.appendChild(o); });
    if (res.steamId64) document.getElementById('cfgSteamId64').value = res.steamId64;
  }

  async function saveSettings(syncAfter) {
    const init = await pywebview.api.save_settings({
      sgdbKey: document.getElementById('cfgSgdbKey').value,
      steamKey: document.getElementById('cfgSteamKey').value,
      steamDir: document.getElementById('cfgSteamDir').value,
      currentUser: document.getElementById('cfgUser').value,
      steamId64: document.getElementById('cfgSteamId64').value,
      backup: document.getElementById('cfgBackup').checked,
    });
    updatePills(init);
    closeModal('settingsModal');
    await loadGames();
    if (syncAfter) await syncAccount();
  }

  async function syncAccount() {
    setStatus('Sincronizando biblioteca completa desde Steam Web API…');
    const res = await pywebview.api.sync_steam_account();
    if (res.ok) {
      setStatus(`✓ Se importaron ${res.count} juegos de tu cuenta.`);
      await loadGames();
    } else {
      setStatus(res.error);
      openSettings();
    }
  }

  async function startBatch() {
    const mode = document.querySelector('input[name="batchMode"]:checked').value;
    closeModal('batchOptModal');
    document.getElementById('batchLog').innerHTML = '';
    document.getElementById('batchBtn').textContent = 'Cancelar';
    document.getElementById('batchBtn').onclick = cancelBatch;
    state.batchOffset = 0;
    const res = await pywebview.api.start_batch(state.filtered, mode);
    if (!res.ok) { setStatus(res.error); return; }
    openModal('batchProgModal');
    state.batchTimer = setInterval(pollBatch, 350);
  }

  async function pollBatch() {
    const st = await pywebview.api.get_batch_status(state.batchOffset);
    state.batchOffset = st.nextOffset;
    const pct = st.total ? Math.round((st.idx / st.total) * 100) : 0;
    document.getElementById('batchBar').style.width = pct + '%';
    document.getElementById('batchTitle').textContent = st.done
      ? (st.cancelled ? `Cancelado (${st.idx}/${st.total})` : `Completado — ${st.imgs} imágenes nuevas`)
      : `Procesando ${st.idx} / ${st.total} juegos (${pct}%)…`;
    document.getElementById('batchStats').textContent =
      `Actualizados: ${st.upd} • Omitidos: ${st.skip} • Sin coincidencia: ${st.miss} • Errores: ${st.err}`;
    const log = document.getElementById('batchLog');
    for (const entry of st.logs) {
      const div = document.createElement('div');
      div.className = 'log-' + entry.t;
      div.textContent = entry.msg;
      log.appendChild(div);
    }
    if (st.logs.length) log.scrollTop = log.scrollHeight;
    if (st.done) {
      clearInterval(state.batchTimer);
      const btn = document.getElementById('batchBtn');
      btn.textContent = 'Cerrar';
      btn.onclick = () => { closeModal('batchProgModal'); loadGames(); };
    }
  }

  async function cancelBatch() {
    await pywebview.api.cancel_batch();
    document.getElementById('batchBtn').textContent = 'Cancelando…';
  }

  async function openGridFolder() {
    const res = await pywebview.api.open_grid_folder();
    if (res.ok) setStatus('Abriendo carpeta: ' + res.path);
    else setStatus('Error: ' + res.error);
  }

  async function restoreBackup() {
    if (!state.selectedGame) { setStatus('Elegí primero un juego para restaurar su backup.'); return; }
    const res = await pywebview.api.restore_backup(state.selectedGame.appid);
    if (res.ok) {
      setStatus(`✓ Se restauraron ${res.count} archivo(s) desde backup/. Reiniciá Steam.`);
      await loadGames();
    } else setStatus(res.error);
  }

  window.addEventListener('pywebviewready', bootstrap);
</script>
</body>
</html>
"""


def main() -> None:
    api = BridgeAPI()
    webview.create_window(
        title=f"{APP_NAME} {APP_AUTHOR} ({APP_VERSION})",
        html=HTML_UI,
        js_api=api,
        width=1280,
        height=780,
        min_size=(960, 620),
        background_color="#0b0c10",
    )
    webview.start()


if __name__ == "__main__":
    main()
