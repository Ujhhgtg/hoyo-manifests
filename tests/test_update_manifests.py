#!/usr/bin/env python3
# SPDX-License-Identifier: 0BSD

import contextlib
import importlib.util
from importlib.machinery import SourceFileLoader
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import urllib.parse

PROJECT = Path(__file__).resolve().parent.parent


def load_generator():
    loader = SourceFileLoader("update_manifests", str(PROJECT / "scripts" / "update-manifests.py"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    loader.exec_module(module)
    return module


generator = load_generator()

# Mirrors the serde models TwintailLauncher-CN deserializes manifests into
# (src-tauri/src/utils/models.rs). A missing required field rejects the repo.
FULL_GAME_FILE = {
    "file_url": str,
    "compressed_size": str,
    "decompressed_size": str,
    "file_hash": str,
    "file_path": str,
    "region_code": str,
}
DIFF_GAME_FILE = {
    "file_url": str,
    "compressed_size": str,
    "decompressed_size": str,
    "file_hash": str,
    "file_path": str,
    "diff_type": str,
    "original_version": str,
    "delete_files": [str],
}
FULL_AUDIO_FILE = {
    "file_url": str,
    "compressed_size": str,
    "decompressed_size": str,
    "file_hash": str,
    "file_path": str,
    "language": str,
    "region_code": str,
}
DIFF_AUDIO_FILE = {
    "file_url": str,
    "compressed_size": str,
    "decompressed_size": str,
    "file_hash": str,
    "file_path": str,
    "diff_type": str,
    "original_version": str,
    "language": str,
}
ASSETS = {
    "game_icon": str,
    "game_background": str,
    "game_live_background": str,
}
VERSION_METADATA = {
    "versioned_name": str,
    "version": str,
    "download_mode": str,
    "game_hash": str,
    "index_file": str,
    "res_list_url": str,
    "diff_list_url": {
        "game": str,
        "en_us": str,
        "zh_cn": str,
        "ja_jp": str,
        "ko_kr": str,
    },
}
GAME_VERSION = {
    "metadata": VERSION_METADATA,
    "assets": ASSETS,
    "game": {"full": [FULL_GAME_FILE], "diff": [DIFF_GAME_FILE]},
    "audio": {"full": [FULL_AUDIO_FILE], "diff": [DIFF_AUDIO_FILE]},
}
PRELOAD_FULL = {
    "metadata": VERSION_METADATA,
    "index_file": str,
    "res_list_url": str,
    "game": {"full": [FULL_GAME_FILE], "diff": [DIFF_GAME_FILE]},
    "audio": {"full": [FULL_AUDIO_FILE], "diff": [DIFF_AUDIO_FILE]},
}
RUNNER_OVERRIDE = {"enabled": bool, "runner_version": str}
GAME_MANIFEST = {
    "version": int,
    "display_name": str,
    "biz": str,
    "latest_version": str,
    "game_versions": [GAME_VERSION],
    "telemetry_hosts": [str],
    "paths": {
        "audio_pkg_res_dir": str,
        "exe_filename": str,
        "installation_dir": str,
        "screenshot_dir": str,
        "screenshot_dir_relative_to": str,
    },
    "assets": ASSETS,
    "extra": {
        "preload": dict,
        "switches": {
            "fps_unlocker": bool,
            "jadeite": bool,
            "xxmi": bool,
            "graphics_api": bool,
        },
        "compat_overrides": {
            "install_to_prefix": bool,
            "disable_protonfixes": bool,
            "protonfixes_id": str,
            "protonfixes_store": str,
            "stub_wintrust": bool,
            "block_first_req": bool,
            "proton_compat_config": [str],
            "override_runner": {"linux": RUNNER_OVERRIDE, "macos": RUNNER_OVERRIDE},
            "min_runner_versions": [str],
            "winetricks_verbs": [str],
        },
        "fps_unlock_options": [str],
        "steam_import_config": {
            "enabled": bool,
            "steam_appid_txt": str,
            "steam_api_dll": str,
        },
        "graphics_api_options": {
            "options": [{"value": str, "name": str}],
            "default": str,
        },
    },
}
REPOSITORY_MANIFEST = {
    "name": str,
    "description": str,
    "maintainers": [str],
    "manifests": [str],
}


def assert_shape(test: unittest.TestCase, value, schema, path: str = "manifest"):
    if isinstance(schema, dict):
        test.assertIsInstance(value, dict, path)
        test.assertEqual(set(value), set(schema), path)
        for key, child in schema.items():
            assert_shape(test, value[key], child, f"{path}.{key}")
    elif isinstance(schema, list):
        test.assertIsInstance(value, list, path)
        for index, item in enumerate(value):
            assert_shape(test, item, schema[0], f"{path}[{index}]")
    else:
        test.assertIs(type(value), schema, path)


def _sophon_build_item(field: str, game_id: str, idx: int) -> dict:
    return {
        "matching_field": field,
        "manifest": {
            "id": f"manifest_{game_id}_{field}",
            "checksum": f"{idx:032x}",
        },
        "manifest_download": {
            "url_prefix": f"https://autopatchcn.example.invalid/{game_id}/manifests",
        },
        "chunk_download": {
            "url_prefix": f"https://autopatchcn.example.invalid/{game_id}/chunks/{field}",
        },
        "stats": {
            "compressed_size": str(1000 + idx),
            "uncompressed_size": str(2000 + idx),
        },
    }


def _sophon_patch_item(field: str, game_id: str, idx: int, diff_tags: list[str]) -> dict:
    return {
        "matching_field": field,
        "manifest": {
            "id": f"patch_{game_id}_{field}",
            "checksum": f"{idx + 100:032x}",
        },
        "manifest_download": {
            "url_prefix": f"https://autopatchcn.example.invalid/{game_id}/patch_manifests",
        },
        "diff_download": {
            "url_prefix": f"https://autopatchcn.example.invalid/{game_id}/diffs/{field}",
        },
        "stats": {
            tag: {
                "compressed_size": str(500 + idx),
                "uncompressed_size": str(900 + idx),
            }
            for tag in diff_tags
        },
    }


class GeneratorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

        self.include_abc_branch = False
        self.versions = {
            "1Z8W5NHUQb": ("7.2.0", ["7.1.0", "7.0.0"]),
            "T2S0Gz4Dr2": ("7.2.0", ["7.1.0", "7.0.0"]),
            "64kMb5iAWu": ("4.7.0", ["4.6.0"]),
            "EdtUqXfCHh": ("4.7.0", ["4.6.0"]),
            "x6znKlJ0xK": ("3.4.0", ["3.3.0", "3.2.0"]),
            "HXAFlmYa17": ("3.4.0", ["3.3.0", "3.2.0"]),
            "osvnlOc0S8": ("9.2.0", []),
            "ERYDdvf0w8": ("1.0.0", []),
            "m8TGERqknS": ("1.0.0", []),
        }
        self.preloads: dict[str, tuple[str, list[str]]] = {}
        self.fail_game_id: str | None = None
        self.reverse_nap_order = False
        self.fetch_calls: list[tuple[str, str]] = []

        patcher = mock.patch.object(generator, "fetch_json", side_effect=self.fake_fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _games_for_launcher(self, launcher_id: str) -> list[tuple[str, str, str, str, str, str]]:
        # (game_id, api_biz, exe, install_dir, screenshot_dir, audio_dir)
        official = [
            ("1Z8W5NHUQb", "hk4e_cn", "YuanShen.exe", "Genshin Impact Game", "ScreenShot", "YuanShen_Data/StreamingAssets/AudioAssets"),
            ("64kMb5iAWu", "hkrpg_cn", "StarRail.exe", "Star Rail Game", "StarRail_Data/ScreenShots", "StarRail_Data/Persistent/Audio/AudioPackage/Windows"),
            ("x6znKlJ0xK", "nap_cn", "ZenlessZoneZero.exe", "ZenlessZoneZero Game", "ScreenShot", "ZenlessZoneZero_Data/StreamingAssets/Audio"),
            ("osvnlOc0S8", "bh3_cn", "BH3.exe", "Honkai Impact 3rd Game", "ScreenShot", ""),
            ("ERYDdvf0w8", "hyg_cn", "PetitPlanet.exe", "PetitPlanet Game", "PhotoAlbum", "PetitPlanet_Data/Persistent/AudioAssets/Windows"),
            ("m8TGERqknS", "abc_cn", "NexusAnima.exe", "NexusAnima Game", "NexusAnima_Data/Screenshots", ""),
        ]
        mapping = {
            "jGHBHlcOq1": official,
            "umfgRO5gh5": [("T2S0Gz4Dr2", "hk4e_cn", "YuanShen.exe", "Genshin Impact Game", "ScreenShot", "YuanShen_Data/StreamingAssets/AudioAssets")],
            "6P5gHMNyK3": [("EdtUqXfCHh", "hkrpg_cn", "StarRail.exe", "Star Rail Game", "StarRail_Data/ScreenShots", "StarRail_Data/Persistent/Audio/AudioPackage/Windows")],
            "xV0f4r1GT0": [("HXAFlmYa17", "nap_cn", "ZenlessZoneZero.exe", "ZenlessZoneZero Game", "ScreenShot", "ZenlessZoneZero_Data/StreamingAssets/Audio")],
        }
        return mapping[launcher_id]

    def fake_fetch(self, url: str, method: str = "GET") -> dict:
        self.fetch_calls.append((method, url))
        parsed = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parsed.query)

        if parsed.path.endswith("/getGameComboInfo"):
            lid = query["launcher_id"][0]
            entries = self._games_for_launcher(lid)
            launch_configs = []
            game_branches = []
            for gid, biz, exe, install_dir, shot_dir, audio_dir in entries:
                launch_configs.append(
                    {
                        "game": {"id": gid, "biz": biz},
                        "exe_file_name": exe,
                        "installation_dir": install_dir,
                        "game_screenshot_dir": shot_dir,
                        "default_download_mode": "DOWNLOAD_MODE_CHUNK",
                        "audio_pkg_res_dir": audio_dir,
                    }
                )
                if biz == "abc_cn" and not self.include_abc_branch:
                    continue
                tag, diff_tags = self.versions[gid]
                pre = None
                if gid in self.preloads:
                    ptag, pdiffs = self.preloads[gid]
                    pre = {
                        "package_id": f"pre_{gid}",
                        "branch": "predownload",
                        "password": f"pre_pwd_{gid}",
                        "tag": ptag,
                        "diff_tags": pdiffs,
                    }
                game_branches.append(
                    {
                        "game": {"id": gid, "biz": biz},
                        "main": {
                            "package_id": f"pkg_{gid}",
                            "branch": "main",
                            "password": f"pwd_{gid}",
                            "tag": tag,
                            "diff_tags": diff_tags,
                        },
                        "pre_download": pre,
                    }
                )
            return {"launch_configs": launch_configs, "game_branches": game_branches}

        if parsed.path.endswith("/getAllGameBasicInfo"):
            lid = query["launcher_id"][0]
            entries = self._games_for_launcher(lid)
            return {
                "game_info_list": [
                    {
                        "game": {"id": gid, "biz": biz},
                        "backgrounds": [
                            {
                                "type": "BACKGROUND_TYPE_VIDEO" if biz == "nap_cn" else "BACKGROUND_TYPE_IMG",
                                "background": {"url": f"https://img.example.invalid/{gid}_bg.webp"},
                                "video": {"url": f"https://img.example.invalid/{gid}_bg.mp4"} if biz == "nap_cn" else {},
                            }
                        ],
                    }
                    for gid, biz, *_ in entries
                ]
            }

        if parsed.path.endswith("/getGames"):
            lid = query["launcher_id"][0]
            entries = self._games_for_launcher(lid)
            return {
                "games": [
                    {
                        "id": gid,
                        "biz": biz,
                        "display": {"icon": {"url": f"https://img.example.invalid/{gid}_icon.png"}},
                    }
                    for gid, biz, *_ in entries
                ]
            }

        if parsed.path.endswith("/getBuild"):
            self.assertEqual(method, "GET")
            gid = query["plat_app"][0]
            if gid == self.fail_game_id:
                raise generator.ManifestError(f"simulated build failure for {gid}")
            if query["branch"][0] == "predownload":
                self.assertNotIn("tag", query)
            else:
                self.assertIn("tag", query)

            if gid in ("x6znKlJ0xK", "HXAFlmYa17"):
                fields = [
                    "game",
                    "10202",
                    "10101",
                    "mini-zh-cn",
                    "zh-cn",
                    "en-us",
                    "ja-jp",
                    "ko-kr",
                    "zh-cn-10202",
                    "zh-cn-10101",
                    "en-us-10101",
                ]
                items = [_sophon_build_item(field, gid, idx + 1) for idx, field in enumerate(fields)]
                if self.reverse_nap_order:
                    items = list(reversed(items))
                return {"manifests": items}
            elif gid == "osvnlOc0S8":
                fields = ["asb", "game"]
            else:
                fields = ["game", "zh-cn", "en-us", "ja-jp", "ko-kr"]
            return {
                "manifests": [
                    _sophon_build_item(field, gid, idx + 1) for idx, field in enumerate(fields)
                ]
            }

        if parsed.path.endswith("/getPatchBuild"):
            self.assertEqual(method, "POST")
            gid = query["plat_app"][0]
            is_pre = query["branch"][0] == "predownload"
            diff_tags = self.preloads[gid][1] if is_pre else self.versions[gid][1]
            if gid in ("x6znKlJ0xK", "HXAFlmYa17"):
                fields = [
                    "game",
                    "10202",
                    "10101",
                    "mini-zh-cn",
                    "zh-cn",
                    "en-us",
                    "ja-jp",
                    "ko-kr",
                    "zh-cn-10202",
                    "zh-cn-10101",
                    "en-us-10101",
                ]
                manifests = []
                for idx, field in enumerate(fields):
                    # Simulate a chunk that has no diff for older tag
                    tags = diff_tags[:1] if field == "10202" else diff_tags
                    manifests.append(_sophon_patch_item(field, gid, idx + 1, tags))
                if self.reverse_nap_order:
                    manifests = list(reversed(manifests))
                return {"manifests": manifests}
            return {
                "manifests": [
                    _sophon_patch_item(field, gid, idx + 1, diff_tags)
                    for idx, field in enumerate(["game", "zh-cn", "en-us", "ja-jp", "ko-kr"])
                ]
            }

        raise AssertionError(f"unexpected URL: {url}")

    def run_generator(self, *args):
        output = self.root / "github-output"
        output.write_text("", encoding="utf-8")
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = generator.main(list(args), root=self.root)
        return code, stdout.getvalue(), stderr.getvalue(), output.read_text(encoding="utf-8")

    def read_json(self, filename: str) -> dict:
        return json.loads((self.root / filename).read_text(encoding="utf-8"))

    def snapshot(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.root.glob("*.json")}

    def test_writes_all_eight_active_cn_manifests_and_skips_inactive_optional(self):
        code, stdout, stderr, output = self.run_generator("--apply")

        self.assertEqual(code, 0, stderr)
        self.assertIn("abc_cn: skipped (no active branch)", stdout)
        self.assertIn("changed=true", output)

        repo = self.read_json("repository.json")
        assert_shape(self, repo, REPOSITORY_MANIFEST, "repository.json")
        expected_manifests = [
            "hk4e_cn.json",
            "hk4e_bilibili.json",
            "hkrpg_cn.json",
            "hkrpg_bilibili.json",
            "nap_cn.json",
            "nap_bilibili.json",
            "bh3_cn.json",
            "hyg_cn.json",
        ]
        self.assertEqual(repo["manifests"], expected_manifests)
        self.assertFalse((self.root / "abc_cn.json").exists())

        for filename in expected_manifests:
            with self.subTest(manifest=filename):
                manifest = self.read_json(filename)
                assert_shape(self, manifest, GAME_MANIFEST, filename)
                self.assertEqual(f"{manifest['biz']}.json", filename)
                self.assertFalse(manifest["extra"]["steam_import_config"]["enabled"])
                self.assertEqual(manifest["extra"]["preload"], {})

        # Verify launcher bundle caching: jGHBHlcOq1 fetched only once (3 endpoints),
        # plus 3 Bilibili launchers (9 endpoints) = 12 HYP calls total.
        hyp_calls = [u for _, u in self.fetch_calls if u.startswith(generator.HYP_BASE)]
        self.assertEqual(len(hyp_calls), 12)

        # Verify BH3 CN specifics (asb + game, no audio, linux runner override).
        bh3 = self.read_json("bh3_cn.json")
        self.assertEqual(len(bh3["game_versions"][0]["game"]["full"]), 2)
        self.assertEqual(bh3["game_versions"][0]["audio"], {"full": [], "diff": []})
        self.assertTrue(bh3["extra"]["compat_overrides"]["override_runner"]["linux"]["enabled"])

        # Verify ZZZ CN specifics (extra chunks sorted, split voice mapped to 5-char lang, mini excluded).
        nap = self.read_json("nap_cn.json")
        nap_v0 = nap["game_versions"][0]
        full_game_urls = [item["file_url"] for item in nap_v0["game"]["full"]]
        self.assertEqual(
            [url.rsplit("/", 1)[-1] for url in full_game_urls],
            ["manifest_x6znKlJ0xK_10101", "manifest_x6znKlJ0xK_10202", "manifest_x6znKlJ0xK_game"],
        )
        full_audio_langs = [(item["language"], item["file_url"].rsplit("/", 1)[-1]) for item in nap_v0["audio"]["full"]]
        self.assertEqual(
            full_audio_langs,
            [
                ("en-us", "manifest_x6znKlJ0xK_en-us"),
                ("zh-cn", "manifest_x6znKlJ0xK_zh-cn"),
                ("ko-kr", "manifest_x6znKlJ0xK_ko-kr"),
                ("ja-jp", "manifest_x6znKlJ0xK_ja-jp"),
                ("en-us", "manifest_x6znKlJ0xK_en-us-10101"),
                ("zh-cn", "manifest_x6znKlJ0xK_zh-cn-10101"),
                ("zh-cn", "manifest_x6znKlJ0xK_zh-cn-10202"),
            ],
        )
        self.assertEqual(nap["assets"]["game_live_background"], "https://img.example.invalid/x6znKlJ0xK_bg.mp4")

        # Verify HSR screenshot_dir_relative_to and compat overrides.
        hsr = self.read_json("hkrpg_cn.json")
        self.assertEqual(hsr["paths"]["screenshot_dir_relative_to"], "data_dir")
        self.assertTrue(hsr["extra"]["compat_overrides"]["stub_wintrust"])
        self.assertTrue(hsr["extra"]["compat_overrides"]["block_first_req"])

    def test_deterministic_ordering_prevents_spurious_diffs(self):
        self.assertEqual(self.run_generator("--apply")[0], 0)
        first_snapshot = self.snapshot()

        self.reverse_nap_order = True
        code, _, _, output = self.run_generator("--apply")
        self.assertEqual(code, 0)
        self.assertIn("changed=false", output)
        self.assertEqual(self.snapshot(), first_snapshot)

    def test_dry_run_writes_nothing(self):
        code, stdout, _, output = self.run_generator()
        self.assertEqual(code, 0)
        self.assertIn("Dry run", stdout)
        self.assertIn("changed=true", output)
        self.assertEqual(self.snapshot(), {})

    def test_new_release_preserves_version_history_and_preload(self):
        self.assertEqual(self.run_generator("--apply")[0], 0)

        self.versions["64kMb5iAWu"] = ("4.8.0", ["4.7.0"])
        self.preloads["64kMb5iAWu"] = ("4.9.0", ["4.8.0"])
        code, _, stderr, output = self.run_generator("--apply")
        self.assertEqual(code, 0, stderr)
        self.assertIn("hkrpg_cn 4.8.0", output)

        hsr = self.read_json("hkrpg_cn.json")
        self.assertEqual(hsr["latest_version"], "4.8.0")
        self.assertEqual(
            [v["metadata"]["version"] for v in hsr["game_versions"]],
            ["4.8.0", "4.7.0"],
        )
        preload = hsr["extra"]["preload"]
        assert_shape(self, preload, PRELOAD_FULL, "hkrpg_cn.extra.preload")
        self.assertEqual(preload["metadata"]["version"], "4.9.0")
        self.assertEqual(preload["metadata"]["versioned_name"], "Honkai: StarRail 4.9.0 Preload (CN Official)")

    def test_optional_server_activates_when_branch_becomes_live(self):
        self.assertEqual(self.run_generator("--apply")[0], 0)
        self.assertFalse((self.root / "abc_cn.json").exists())

        self.include_abc_branch = True
        code, _, stderr, output = self.run_generator("--apply")
        self.assertEqual(code, 0, stderr)
        self.assertIn("abc_cn 1.0.0", output)
        self.assertTrue((self.root / "abc_cn.json").exists())
        abc = self.read_json("abc_cn.json")
        assert_shape(self, abc, GAME_MANIFEST, "abc_cn.json")
        repo = self.read_json("repository.json")
        self.assertIn("abc_cn.json", repo["manifests"])

    def test_refuses_downgrade_and_writes_nothing_on_failure(self):
        self.assertEqual(self.run_generator("--apply")[0], 0)
        before = self.snapshot()

        self.versions["1Z8W5NHUQb"] = ("7.1.0", ["7.0.0"])
        code, _, stderr, _ = self.run_generator("--apply")
        self.assertEqual(code, 1)
        self.assertIn("refusing downgrade", stderr)
        self.assertEqual(self.snapshot(), before)

    def test_failure_on_one_server_leaves_all_files_untouched(self):
        self.assertEqual(self.run_generator("--apply")[0], 0)
        before = self.snapshot()

        self.versions["1Z8W5NHUQb"] = ("7.3.0", ["7.2.0"])
        self.fail_game_id = "HXAFlmYa17"
        code, _, stderr, _ = self.run_generator("--apply")
        self.assertEqual(code, 1)
        self.assertIn("simulated build failure", stderr)
        self.assertEqual(self.snapshot(), before)


class RepositoryFilesTest(unittest.TestCase):
    def test_committed_repository_and_manifests_match_twintail_schema(self):
        repo_path = PROJECT / "repository.json"
        self.assertTrue(repo_path.exists(), "repository.json is missing")
        repo = json.loads(repo_path.read_text(encoding="utf-8"))
        assert_shape(self, repo, REPOSITORY_MANIFEST, "repository.json")
        self.assertTrue(repo["manifests"], "repository.json has no manifests")

        for filename in repo["manifests"]:
            manifest_path = PROJECT / filename
            if not manifest_path.exists():
                self.fail(f"{filename} listed in repository.json does not exist")
            with self.subTest(manifest=filename):
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                assert_shape(self, manifest, GAME_MANIFEST, filename)
                self.assertEqual(f"{manifest['biz']}.json", filename)
                if manifest["extra"]["preload"]:
                    assert_shape(self, manifest["extra"]["preload"], PRELOAD_FULL, f"{filename}.extra.preload")


if __name__ == "__main__":
    unittest.main()
