#!/usr/bin/env python3
# SPDX-License-Identifier: 0BSD
"""Generate TwintailLauncher-CN manifests for miHoYo's Chinese game clients.

Release metadata is fetched from miHoYo's official CN HoYoPlay (HYP) and
Sophon APIs. Manifests only reference official CDNs; this repository stores
no game files. Without --apply nothing is written, and any failure on a
required server writes nothing.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent.parent

HYP_BASE = "https://hyp-api.mihoyo.com/hyp/hyp-connect/api"
SOPHON_BASE = "https://api-takumi.mihoyo.com/downloader/sophon_chunk/api"
USER_AGENT = "hoyo-manifests/1.0"
TIMEOUT = 60

AUDIO_LANGS = ("en-us", "zh-cn", "ko-kr", "ja-jp")
EXCLUDED_EXTRA_FIELDS = frozenset(
    {
        "game",
        "en-us",
        "zh-cn",
        "ko-kr",
        "ja-jp",
        "mini-en-us",
        "mini-zh-cn",
        "mini-ko-kr",
        "mini-ja-jp",
    }
)

_NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION_RE = re.compile(rf"{_NUMBER}(?:\.{_NUMBER})+")
SIZE_RE = re.compile(r"(?:0|[1-9][0-9]*)")
SPLIT_VOICE_RE = re.compile(r"^[a-z]{2}-[a-z]{2}-\d+$")

REPO_NAME = "miHoYo CN game manifests"
REPO_DESCRIPTION = (
    "Third-party TwintailLauncher manifests for miHoYo's Chinese game clients "
    "(Official CN and Bilibili servers)."
)
REPO_MAINTAINERS = ["Ujhhgtg"]

DEFAULT_GRAPHICS_API_OPTIONS = {
    "default": "",
    "options": [{"value": "", "name": ""}],
}
NAP_GRAPHICS_API_OPTIONS = {
    "default": "-use-d3d11",
    "options": [
        {"value": "-use-d3d11", "name": "DirectX 11"},
        {"value": "-use-d3d12", "name": "DirectX 12"},
    ],
}

DISABLED_STEAM_IMPORT = {
    "enabled": False,
    "steam_appid_txt": "",
    "steam_api_dll": "",
}


def _compat_overrides(
    *,
    stub_wintrust: bool = False,
    block_first_req: bool = False,
    proton_compat_config: tuple[str, ...] = ("noxalia",),
    linux_runner_override: str = "",
    min_runner_versions: tuple[str, ...] = (),
    winetricks_verbs: tuple[str, ...] = (),
) -> dict:
    return {
        "install_to_prefix": False,
        "disable_protonfixes": True,
        "protonfixes_id": "",
        "protonfixes_store": "",
        "stub_wintrust": stub_wintrust,
        "block_first_req": block_first_req,
        "proton_compat_config": list(proton_compat_config),
        "override_runner": {
            "linux": {
                "enabled": bool(linux_runner_override),
                "runner_version": linux_runner_override,
            },
            "macos": {
                "enabled": False,
                "runner_version": "",
            },
        },
        "min_runner_versions": list(min_runner_versions),
        "winetricks_verbs": list(winetricks_verbs),
    }


def _extra_config(
    *,
    fps_unlock_options: tuple[str, ...],
    switches: dict[str, bool],
    compat_overrides: dict,
    graphics_api_options: dict | None = None,
) -> dict:
    return {
        "fps_unlock_options": list(fps_unlock_options),
        "graphics_api_options": graphics_api_options or DEFAULT_GRAPHICS_API_OPTIONS,
        "switches": switches,
        "compat_overrides": compat_overrides,
        "steam_import_config": DISABLED_STEAM_IMPORT,
    }


GI_TELEMETRY_HOSTS = (
    "log-upload.mihoyo.com",
    "uspider.yuanshen.com",
    "ys-log-upload.mihoyo.com",
    "public-data-api.mihoyo.com",
    "minor-api.mihoyo.com",
)
HSR_TELEMETRY_HOSTS = (
    "log-upload.mihoyo.com",
    "hkrpg-log-upload.mihoyo.com",
    "public-data-api.mihoyo.com",
    "minor-api.mihoyo.com",
)
ZZZ_TELEMETRY_HOSTS = (
    "apm-log-upload.mihoyo.com",
    "zzz-log-upload.mihoyo.com",
    "log-upload.mihoyo.com",
    "public-data-api.mihoyo.com",
    "minor-api.mihoyo.com",
)
BH3_TELEMETRY_HOSTS = (
    "log-upload.mihoyo.com",
    "public-data-api.mihoyo.com",
    "minor-api.mihoyo.com",
    "dump.gamesafe.qq.com",
    "down.anticheatexpert.com",
    "client-report.bh3.com",
)
COMMON_CN_TELEMETRY_HOSTS = (
    "log-upload.mihoyo.com",
    "public-data-api.mihoyo.com",
    "minor-api.mihoyo.com",
)

GI_EXTRA = _extra_config(
    fps_unlock_options=("72", "90", "120", "144", "165", "180", "240", "360"),
    switches={"fps_unlocker": True, "jadeite": False, "xxmi": True, "graphics_api": False},
    compat_overrides=_compat_overrides(
        min_runner_versions=(
            "10.26-proton-ge",
            "10.0-20251222-proton-cachyos",
            "10.0-33-proton-em",
        ),
    ),
)
HSR_EXTRA = _extra_config(
    fps_unlock_options=("72", "90", "120"),
    switches={"fps_unlocker": True, "jadeite": False, "xxmi": True, "graphics_api": False},
    compat_overrides=_compat_overrides(
        stub_wintrust=True,
        block_first_req=True,
        winetricks_verbs=("vcrun2022",),
    ),
)
ZZZ_EXTRA = _extra_config(
    fps_unlock_options=("120",),
    graphics_api_options=NAP_GRAPHICS_API_OPTIONS,
    switches={"fps_unlocker": False, "jadeite": False, "xxmi": True, "graphics_api": True},
    compat_overrides=_compat_overrides(
        proton_compat_config=("noxalia", "gamedrive"),
    ),
)
BH3_EXTRA = _extra_config(
    fps_unlock_options=("72", "90", "120", "144", "165", "180", "240", "360"),
    switches={"fps_unlocker": True, "jadeite": False, "xxmi": True, "graphics_api": False},
    compat_overrides=_compat_overrides(
        linux_runner_override="10.0-20260420-proton-twintail",
    ),
)
PP_EXTRA = _extra_config(
    fps_unlock_options=("72", "90", "120"),
    switches={"fps_unlocker": False, "jadeite": False, "xxmi": False, "graphics_api": False},
    compat_overrides=_compat_overrides(),
)
HNA_EXTRA = _extra_config(
    fps_unlock_options=("72", "90", "120"),
    switches={"fps_unlocker": False, "jadeite": False, "xxmi": True, "graphics_api": False},
    compat_overrides=_compat_overrides(),
)


class ManifestError(Exception):
    pass


@dataclass(frozen=True)
class Server:
    biz: str
    api_biz: str
    title: str
    version_label: str
    launcher_id: str
    channel: int
    sub_channel: int
    screenshot_dir_relative_to: str
    telemetry_hosts: tuple[str, ...]
    extra_base: dict
    has_audio: bool = True
    include_extra_game_fields: bool = False
    include_extra_diff_fields: bool = False
    optional: bool = False

    @property
    def filename(self) -> str:
        return f"{self.biz}.json"

    @property
    def display_name(self) -> str:
        return f"{self.title} ({self.version_label})"

    @property
    def launcher_key(self) -> tuple[str, int, int]:
        return (self.launcher_id, self.channel, self.sub_channel)


SERVERS: tuple[Server, ...] = (
    Server(
        biz="hk4e_cn",
        api_biz="hk4e_cn",
        title="GenshinImpact",
        version_label="CN Official",
        launcher_id="jGHBHlcOq1",
        channel=1,
        sub_channel=1,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=GI_TELEMETRY_HOSTS,
        extra_base=GI_EXTRA,
    ),
    Server(
        biz="hk4e_bilibili",
        api_biz="hk4e_cn",
        title="GenshinImpact",
        version_label="CN Bilibili",
        launcher_id="umfgRO5gh5",
        channel=14,
        sub_channel=0,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=GI_TELEMETRY_HOSTS,
        extra_base=GI_EXTRA,
    ),
    Server(
        biz="hkrpg_cn",
        api_biz="hkrpg_cn",
        title="Honkai: StarRail",
        version_label="CN Official",
        launcher_id="jGHBHlcOq1",
        channel=1,
        sub_channel=1,
        screenshot_dir_relative_to="data_dir",
        telemetry_hosts=HSR_TELEMETRY_HOSTS,
        extra_base=HSR_EXTRA,
    ),
    Server(
        biz="hkrpg_bilibili",
        api_biz="hkrpg_cn",
        title="Honkai: StarRail",
        version_label="CN Bilibili",
        launcher_id="6P5gHMNyK3",
        channel=14,
        sub_channel=0,
        screenshot_dir_relative_to="data_dir",
        telemetry_hosts=HSR_TELEMETRY_HOSTS,
        extra_base=HSR_EXTRA,
    ),
    Server(
        biz="nap_cn",
        api_biz="nap_cn",
        title="ZenlessZoneZero",
        version_label="CN Official",
        launcher_id="jGHBHlcOq1",
        channel=1,
        sub_channel=1,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=ZZZ_TELEMETRY_HOSTS,
        extra_base=ZZZ_EXTRA,
        include_extra_game_fields=True,
        include_extra_diff_fields=True,
    ),
    Server(
        biz="nap_bilibili",
        api_biz="nap_cn",
        title="ZenlessZoneZero",
        version_label="CN Bilibili",
        launcher_id="xV0f4r1GT0",
        channel=14,
        sub_channel=0,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=ZZZ_TELEMETRY_HOSTS,
        extra_base=ZZZ_EXTRA,
        include_extra_game_fields=True,
        include_extra_diff_fields=True,
    ),
    Server(
        biz="bh3_cn",
        api_biz="bh3_cn",
        title="HonkaiImpact 3rd",
        version_label="CN Official",
        launcher_id="jGHBHlcOq1",
        channel=1,
        sub_channel=1,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=BH3_TELEMETRY_HOSTS,
        extra_base=BH3_EXTRA,
        has_audio=False,
        include_extra_game_fields=True,
    ),
    Server(
        biz="hyg_cn",
        api_biz="hyg_cn",
        title="PetitPlanet",
        version_label="CN Official",
        launcher_id="jGHBHlcOq1",
        channel=1,
        sub_channel=1,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=COMMON_CN_TELEMETRY_HOSTS,
        extra_base=PP_EXTRA,
    ),
    Server(
        biz="abc_cn",
        api_biz="abc_cn",
        title="Honkai: NexusAnima",
        version_label="CN Official",
        launcher_id="jGHBHlcOq1",
        channel=1,
        sub_channel=1,
        screenshot_dir_relative_to="game_dir",
        telemetry_hosts=COMMON_CN_TELEMETRY_HOSTS,
        extra_base=HNA_EXTRA,
        optional=True,
    ),
)


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def is_split_voice(matching_field: str) -> bool:
    return bool(SPLIT_VOICE_RE.fullmatch(matching_field))


def _matching(value: object, pattern: re.Pattern[str], what: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ManifestError(f"unexpected {what}: {value!r}")
    return value


def _https_url(value: object, what: str, *, allow_empty: bool = False) -> str:
    if allow_empty and value == "":
        return ""
    parts = urllib.parse.urlsplit(value) if isinstance(value, str) else None
    if parts is None or parts.scheme != "https" or not parts.hostname:
        raise ManifestError(f"{what} is not an HTTPS URL: {value!r}")
    return value


def _non_empty_str(value: object, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise ManifestError(f"missing or invalid {what}: {value!r}")
    return value


def _size_str(value: object, what: str) -> str:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return str(value)
    return _matching(value, SIZE_RE, what)


def fetch_json(url: str, method: str = "GET") -> dict:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or payload.get("retcode") != 0:
        retcode = payload.get("retcode") if isinstance(payload, dict) else None
        message = payload.get("message") if isinstance(payload, dict) else None
        raise ManifestError(f"API error {retcode!r} for {url}: {message!r}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ManifestError(f"malformed API data for {url}")
    return data


def fetch_launcher_bundle(launcher_id: str, channel: int, sub_channel: int) -> dict:
    combo_qs = urllib.parse.urlencode(
        {"channel": channel, "launcher_id": launcher_id, "sub_channel": sub_channel}
    )
    basic_qs = urllib.parse.urlencode(
        {"launcher_id": launcher_id, "language": "zh-cn", "game_id": ""}
    )
    games_qs = urllib.parse.urlencode(
        {"launcher_id": launcher_id, "language": "zh-cn"}
    )
    return {
        "combo": fetch_json(f"{HYP_BASE}/getGameComboInfo?{combo_qs}", method="GET"),
        "basic": fetch_json(f"{HYP_BASE}/getAllGameBasicInfo?{basic_qs}", method="GET"),
        "games": fetch_json(f"{HYP_BASE}/getGames?{games_qs}", method="GET"),
    }


def _manifest_file_url(manifest_entry: dict, what: str) -> str:
    prefix = _https_url(manifest_entry["manifest_download"]["url_prefix"], f"{what} manifest prefix")
    mid = _non_empty_str(manifest_entry["manifest"]["id"], f"{what} manifest id")
    return f"{prefix}/{mid}"


def _build_full_game_entry(manifest_entry: dict, field: str) -> dict:
    return {
        "file_url": _manifest_file_url(manifest_entry, f"full game {field}"),
        "compressed_size": _size_str(manifest_entry["stats"]["compressed_size"], f"compressed size {field}"),
        "decompressed_size": _size_str(manifest_entry["stats"]["uncompressed_size"], f"uncompressed size {field}"),
        "file_hash": _non_empty_str(manifest_entry["manifest"]["checksum"], f"checksum {field}"),
        "file_path": _https_url(manifest_entry["chunk_download"]["url_prefix"], f"chunk prefix {field}"),
        "region_code": "",
    }


def _build_full_audio_entry(manifest_entry: dict, language: str, field: str) -> dict:
    return {
        "file_url": _manifest_file_url(manifest_entry, f"full audio {field}"),
        "compressed_size": _size_str(manifest_entry["stats"]["compressed_size"], f"compressed size {field}"),
        "decompressed_size": _size_str(manifest_entry["stats"]["uncompressed_size"], f"uncompressed size {field}"),
        "file_hash": _non_empty_str(manifest_entry["manifest"]["checksum"], f"checksum {field}"),
        "file_path": _https_url(manifest_entry["chunk_download"]["url_prefix"], f"chunk prefix {field}"),
        "language": language,
        "region_code": "",
    }


def _build_diff_game_entry(manifest_entry: dict, orig_ver: str, field: str) -> dict:
    stats = manifest_entry["stats"][orig_ver]
    return {
        "file_url": _manifest_file_url(manifest_entry, f"diff game {field}"),
        "compressed_size": _size_str(stats["compressed_size"], f"diff compressed size {field}"),
        "decompressed_size": _size_str(stats["uncompressed_size"], f"diff uncompressed size {field}"),
        "file_hash": _non_empty_str(manifest_entry["manifest"]["checksum"], f"diff checksum {field}"),
        "file_path": _https_url(manifest_entry["diff_download"]["url_prefix"], f"diff prefix {field}"),
        "diff_type": "ldiff",
        "original_version": orig_ver,
        "delete_files": [],
    }


def _build_diff_audio_entry(manifest_entry: dict, orig_ver: str, language: str, field: str) -> dict:
    stats = manifest_entry["stats"][orig_ver]
    return {
        "file_url": _manifest_file_url(manifest_entry, f"diff audio {field}"),
        "compressed_size": _size_str(stats["compressed_size"], f"diff compressed size {field}"),
        "decompressed_size": _size_str(stats["uncompressed_size"], f"diff uncompressed size {field}"),
        "file_hash": _non_empty_str(manifest_entry["manifest"]["checksum"], f"diff checksum {field}"),
        "file_path": _https_url(manifest_entry["diff_download"]["url_prefix"], f"diff prefix {field}"),
        "diff_type": "ldiff",
        "original_version": orig_ver,
        "language": language,
    }


def fetch_sophon_packages(
    server: Server,
    branch_info: dict,
    game_id: str,
    *,
    include_tag: bool,
) -> dict:
    params = {
        "branch": _non_empty_str(branch_info.get("branch"), f"{server.biz} branch"),
        "package_id": _non_empty_str(branch_info.get("package_id"), f"{server.biz} package_id"),
        "password": _non_empty_str(branch_info.get("password"), f"{server.biz} password"),
        "plat_app": _non_empty_str(game_id, f"{server.biz} game_id"),
    }
    if include_tag:
        params["tag"] = _matching(branch_info.get("tag"), VERSION_RE, f"{server.biz} tag")
    qs = urllib.parse.urlencode(params)

    build = fetch_json(f"{SOPHON_BASE}/getBuild?{qs}", method="GET")
    build_manifests = build.get("manifests")
    if not isinstance(build_manifests, list) or not build_manifests:
        raise ManifestError(f"{server.biz}: empty Sophon build manifests")

    diff_tags_raw = branch_info.get("diff_tags") or []
    diff_tags = sorted(
        (_matching(tag, VERSION_RE, f"{server.biz} diff_tag") for tag in diff_tags_raw),
        key=version_key,
        reverse=True,
    )

    patch_manifests: list[dict] = []
    if diff_tags:
        patch = fetch_json(f"{SOPHON_BASE}/getPatchBuild?{qs}", method="POST")
        raw_patch = patch.get("manifests")
        if not isinstance(raw_patch, list):
            raise ManifestError(f"{server.biz}: malformed Sophon patch manifests")
        patch_manifests = raw_patch

    try:
        build_by_field = {m["matching_field"]: m for m in build_manifests}
        patch_by_field = {m["matching_field"]: m for m in patch_manifests}
    except (KeyError, TypeError) as error:
        raise ManifestError(f"{server.biz}: malformed manifest item ({error})") from None

    if "game" not in build_by_field:
        raise ManifestError(f"{server.biz}: missing 'game' matching_field in Sophon build")

    full_game: list[dict] = []
    if server.include_extra_game_fields:
        extra_build = sorted(
            (
                m
                for m in build_manifests
                if m["matching_field"] not in EXCLUDED_EXTRA_FIELDS
                and not is_split_voice(m["matching_field"])
            ),
            key=lambda m: m["matching_field"],
        )
        for item in extra_build:
            full_game.append(_build_full_game_entry(item, item["matching_field"]))

    game_m = build_by_field["game"]
    full_game.append(_build_full_game_entry(game_m, "game"))

    full_audio: list[dict] = []
    if server.has_audio:
        for lang in AUDIO_LANGS:
            item = build_by_field.get(lang)
            if item is not None:
                full_audio.append(_build_full_audio_entry(item, lang, lang))
        split_build = sorted(
            (m for m in build_manifests if is_split_voice(m["matching_field"])),
            key=lambda m: m["matching_field"],
        )
        for item in split_build:
            field = item["matching_field"]
            full_audio.append(_build_full_audio_entry(item, field[:5], field))

    diff_game: list[dict] = []
    diff_audio: list[dict] = []
    game_diff = patch_by_field.get("game")

    extra_patch = (
        sorted(
            (
                m
                for m in patch_manifests
                if m["matching_field"] not in EXCLUDED_EXTRA_FIELDS
                and not is_split_voice(m["matching_field"])
            ),
            key=lambda m: m["matching_field"],
        )
        if server.include_extra_diff_fields
        else []
    )
    split_patch = (
        sorted(
            (m for m in patch_manifests if is_split_voice(m["matching_field"])),
            key=lambda m: m["matching_field"],
        )
        if server.has_audio
        else []
    )

    for orig_ver in diff_tags:
        for item in extra_patch:
            if orig_ver in item.get("stats", {}):
                diff_game.append(_build_diff_game_entry(item, orig_ver, item["matching_field"]))

        if game_diff is not None and orig_ver in game_diff.get("stats", {}):
            diff_game.append(_build_diff_game_entry(game_diff, orig_ver, "game"))

        if server.has_audio:
            for lang in AUDIO_LANGS:
                item = patch_by_field.get(lang)
                if item is not None and orig_ver in item.get("stats", {}):
                    diff_audio.append(_build_diff_audio_entry(item, orig_ver, lang, lang))
            for item in split_patch:
                if orig_ver in item.get("stats", {}):
                    field = item["matching_field"]
                    diff_audio.append(_build_diff_audio_entry(item, orig_ver, field[:5], field))

    def diff_prefix(field: str) -> str:
        item = patch_by_field.get(field)
        if item is None:
            return ""
        return _https_url(item["diff_download"]["url_prefix"], f"diff_list_url {field}")

    return {
        "chunk_base": _https_url(game_m["chunk_download"]["url_prefix"], f"{server.biz} chunk_base"),
        "diff_list_url": {
            "game": diff_prefix("game"),
            "en_us": diff_prefix("en-us") if server.has_audio else "",
            "zh_cn": diff_prefix("zh-cn") if server.has_audio else "",
            "ja_jp": diff_prefix("ja-jp") if server.has_audio else "",
            "ko_kr": diff_prefix("ko-kr") if server.has_audio else "",
        },
        "full_game": full_game,
        "diff_game": diff_game,
        "full_audio": full_audio,
        "diff_audio": diff_audio,
    }


def _find_by_biz(items: list[dict], api_biz: str, *, nested_game: bool) -> dict | None:
    for item in items:
        biz = item.get("game", {}).get("biz") if nested_game else item.get("biz")
        if biz == api_biz:
            return item
    return None


def build_manifest(server: Server, bundle: dict, previous: dict | None) -> dict | None:
    combo = bundle["combo"]
    basic = bundle["basic"]
    games = bundle["games"]

    branch = _find_by_biz(combo.get("game_branches", []), server.api_biz, nested_game=True)
    if branch is None or not branch.get("main"):
        if server.optional:
            return None
        raise ManifestError(f"{server.biz}: missing active game_branches entry for {server.api_biz!r}")

    launch_cfg = _find_by_biz(combo.get("launch_configs", []), server.api_biz, nested_game=True)
    if launch_cfg is None:
        raise ManifestError(f"{server.biz}: missing launch_configs entry for {server.api_biz!r}")

    game_info = _find_by_biz(games.get("games", []), server.api_biz, nested_game=False)
    if game_info is None:
        raise ManifestError(f"{server.biz}: missing getGames entry for {server.api_biz!r}")

    bg_info = _find_by_biz(basic.get("game_info_list", []), server.api_biz, nested_game=True)
    backgrounds = (bg_info or {}).get("backgrounds") or []
    first_bg = backgrounds[0] if backgrounds else {}

    icon_url = _https_url(game_info["display"]["icon"]["url"], f"{server.biz} icon URL")
    bg_url = _https_url(
        (first_bg.get("background") or {}).get("url", ""),
        f"{server.biz} background URL",
        allow_empty=True,
    )
    live_bg_url = _https_url(
        (first_bg.get("video") or {}).get("url", "")
        if first_bg.get("type") == "BACKGROUND_TYPE_VIDEO"
        else "",
        f"{server.biz} live background URL",
        allow_empty=True,
    )
    assets = {
        "game_icon": icon_url,
        "game_background": bg_url,
        "game_live_background": live_bg_url,
    }

    main_branch = branch["main"]
    main_tag = _matching(main_branch.get("tag"), VERSION_RE, f"{server.biz} main version")
    if previous is not None:
        latest = _matching(previous.get("latest_version"), VERSION_RE, f"{server.biz} previous version")
        if version_key(main_tag) < version_key(latest):
            raise ManifestError(f"{server.biz}: refusing downgrade from {latest} to {main_tag}")

    game_id = _non_empty_str(branch["game"].get("id"), f"{server.biz} game id")
    download_mode = _non_empty_str(launch_cfg.get("default_download_mode"), f"{server.biz} download_mode")
    pkg = fetch_sophon_packages(server, main_branch, game_id, include_tag=True)

    current_version = {
        "metadata": {
            "versioned_name": f"{server.title} {main_tag} ({server.version_label})",
            "version": main_tag,
            "download_mode": download_mode,
            "game_hash": "",
            "index_file": "",
            "res_list_url": pkg["chunk_base"],
            "diff_list_url": pkg["diff_list_url"],
        },
        "assets": assets,
        "game": {"full": pkg["full_game"], "diff": pkg["diff_game"]},
        "audio": {"full": pkg["full_audio"], "diff": pkg["diff_audio"]},
    }

    history = []
    if previous is not None:
        history = [
            entry
            for entry in previous.get("game_versions", [])
            if entry.get("metadata", {}).get("version") != main_tag
        ]

    preload_obj: dict = {}
    pre_branch = branch.get("pre_download")
    if pre_branch:
        pre_tag = _matching(pre_branch.get("tag"), VERSION_RE, f"{server.biz} preload version")
        ppkg = fetch_sophon_packages(server, pre_branch, game_id, include_tag=False)
        preload_obj = {
            "metadata": {
                "versioned_name": f"{server.title} {pre_tag} Preload ({server.version_label})",
                "version": pre_tag,
                "download_mode": download_mode,
                "game_hash": "",
                "index_file": "",
                "res_list_url": ppkg["chunk_base"],
                "diff_list_url": ppkg["diff_list_url"],
            },
            "index_file": "",
            "res_list_url": ppkg["chunk_base"],
            "game": {"full": ppkg["full_game"], "diff": ppkg["diff_game"]},
            "audio": {"full": ppkg["full_audio"], "diff": ppkg["diff_audio"]},
        }

    extra = {**server.extra_base, "preload": preload_obj}

    return {
        "version": 1,
        "display_name": server.display_name,
        "biz": server.biz,
        "latest_version": main_tag,
        "game_versions": [current_version, *history],
        "paths": {
            "audio_pkg_res_dir": launch_cfg.get("audio_pkg_res_dir") or "",
            "exe_filename": _non_empty_str(launch_cfg.get("exe_file_name"), f"{server.biz} exe_file_name"),
            "installation_dir": launch_cfg.get("installation_dir") or "",
            "screenshot_dir": launch_cfg.get("game_screenshot_dir") or "",
            "screenshot_dir_relative_to": server.screenshot_dir_relative_to,
        },
        "assets": assets,
        "telemetry_hosts": list(server.telemetry_hosts),
        "extra": extra,
    }


def build_repository_json(active_filenames: list[str], existing: dict | None) -> dict:
    return {
        "name": existing["name"] if existing and isinstance(existing.get("name"), str) else REPO_NAME,
        "description": (
            existing["description"]
            if existing and isinstance(existing.get("description"), str)
            else REPO_DESCRIPTION
        ),
        "maintainers": (
            existing["maintainers"]
            if existing and isinstance(existing.get("maintainers"), list)
            else list(REPO_MAINTAINERS)
        ),
        "manifests": active_filenames,
    }


def serialize(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def run(root: Path, apply: bool) -> list[str]:
    """Refresh all configured manifests and return '<biz> <version>' for each changed one."""
    bundles: dict[tuple[str, int, int], dict] = {}
    pending_writes: list[tuple[Path, str]] = []
    summaries: list[str] = []
    active_filenames: list[str] = []

    for server in SERVERS:
        if server.launcher_key not in bundles:
            bundles[server.launcher_key] = fetch_launcher_bundle(*server.launcher_key)

        path = root / server.filename
        current = path.read_text(encoding="utf-8") if path.exists() else None
        previous = None if current is None else json.loads(current)
        manifest = build_manifest(server, bundles[server.launcher_key], previous)

        if manifest is None:
            if current is not None:
                active_filenames.append(server.filename)
            print(f"{server.biz}: skipped (no active branch)")
            continue

        active_filenames.append(server.filename)
        text = serialize(manifest)
        status = "unchanged" if text == current else "new" if current is None else "updated"
        v0 = manifest["game_versions"][0]
        print(
            f"{server.biz}: {manifest['latest_version']} ({status}) "
            f"[game={len(v0['game']['full'])}+{len(v0['game']['diff'])}diff, "
            f"audio={len(v0['audio']['full'])}+{len(v0['audio']['diff'])}diff, "
            f"preload={'yes' if manifest['extra']['preload'] else 'no'}]"
        )
        if text != current:
            pending_writes.append((path, text))
            summaries.append(f"{server.biz} {manifest['latest_version']}")

    repo_path = root / "repository.json"
    repo_current = repo_path.read_text(encoding="utf-8") if repo_path.exists() else None
    repo_existing = None if repo_current is None else json.loads(repo_current)
    repo_text = serialize(build_repository_json(active_filenames, repo_existing))
    if repo_text != repo_current:
        pending_writes.append((repo_path, repo_text))

    if pending_writes and apply:
        for path, text in pending_writes:
            write_atomic(path, text.encode("utf-8"))
    elif pending_writes:
        print("Dry run: no files written. Re-run with --apply to write the manifests.")

    return summaries


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh miHoYo CN TwintailLauncher manifests from official HoYoPlay/Sophon APIs."
    )
    parser.add_argument("--apply", action="store_true", help="write changed manifests to disk")
    parser.add_argument("--out-dir", type=Path, default=None, help="override output directory")
    args = parser.parse_args(argv)
    target_root = args.out_dir if args.out_dir is not None else root

    try:
        changes = run(target_root, args.apply)
    except (ManifestError, OSError, ValueError, KeyError, http.client.HTTPException) as error:
        print(f"update-manifests: error: {error}", file=sys.stderr)
        return 1

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(f"changed={'true' if changes else 'false'}\nsummary={', '.join(changes)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
