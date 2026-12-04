# hoyo-manifests

Third-party [TwintailLauncher](https://github.com/TwintailTeam/TwintailLauncher)
game manifests for miHoYo's Chinese PC game clients (Official CN and Bilibili
servers), built for use with
[TwintailLauncher-CN](https://github.com/ParticleG/TwintailLauncher-CN).

## Included Manifests

| Manifest | Game | Server | `biz` | Launcher ID |
|---|---|---|---|---|
| `hk4e_cn.json` | Genshin Impact (原神) | CN Official | `hk4e_cn` | `jGHBHlcOq1` |
| `hk4e_bilibili.json` | Genshin Impact (原神) | CN Bilibili | `hk4e_bilibili` | `umfgRO5gh5` |
| `hkrpg_cn.json` | Honkai: Star Rail (崩坏：星穹铁道) | CN Official | `hkrpg_cn` | `jGHBHlcOq1` |
| `hkrpg_bilibili.json` | Honkai: Star Rail (崩坏：星穹铁道) | CN Bilibili | `hkrpg_bilibili` | `6P5gHMNyK3` |
| `nap_cn.json` | Zenless Zone Zero (绝区零) | CN Official | `nap_cn` | `jGHBHlcOq1` |
| `nap_bilibili.json` | Zenless Zone Zero (绝区零) | CN Bilibili | `nap_bilibili` | `xV0f4r1GT0` |
| `bh3_cn.json` | Honkai Impact 3rd (崩坏3) | CN Official | `bh3_cn` | `jGHBHlcOq1` |
| `hyg_cn.json` | Petit Planet (星布谷地) | CN Official | `hyg_cn` | `jGHBHlcOq1` |

`abc_cn` (Honkai: Nexus Anima / 崩坏：因缘精灵) is pre-configured as an optional
entry in `scripts/update-manifests.py` and will automatically be generated and
added to `repository.json` once miHoYo publishes an active build branch on CN
HoYoPlay.

## Usage

Stock TwintailLauncher 2.x cannot load third-party game repositories properly
([TwintailTeam/TwintailLauncher#379](https://github.com/TwintailTeam/TwintailLauncher/issues/379)).
Use [TwintailLauncher-CN](https://github.com/ParticleG/TwintailLauncher-CN):

1. Install `twintaillauncher-cn` (e.g. from the AUR) or build the fork.
2. Open **Repositories** in the sidebar, click **+**, and add `<owner>/hoyo-manifests`.
3. In **Settings → General**, enable **Auto-update 3rd Party Repos** so new
   game versions are pulled automatically on startup.

## Bilibili Server Caveat

Official CN clients (`*_cn`) work directly from Sophon chunk manifests. For
Bilibili clients (`*_bilibili`), TwintailLauncher 2.x's manifest schema has no
channel SDK field (`getGameChannelSDKs`):

- Importing an existing Bilibili installation works out of the box.
- For a fresh Bilibili install, place the game's Bilibili `PCGameSDK.dll` in
  its `*_Data/Plugins/` directory and set `channel=14` and `sub_channel=0` in
  `config.ini`.

## How the Manifests Are Built

`scripts/update-manifests.py` uses only the Python standard library to query
miHoYo's official CN HoYoPlay (`hyp-api.mihoyo.com`) and Sophon
(`api-takumi.mihoyo.com`) APIs. Manifests only reference official CDNs; this
repository contains no game files.

- Launch, compatibility, and runner settings mirror upstream
  [TwintailTeam/game-manifests](https://github.com/TwintailTeam/game-manifests)
  with CN telemetry hosts and `steam_import_config` disabled.
- Multi-chunk game resources (ZZZ numeric asset chunks, HI3 `asb` chunk) and
  split voice packs (ZZZ `<lang>-<id>` chunks) are included in deterministic
  order to prevent spurious diffs.
- The generator refuses version downgrades and writes nothing if any required
  server fails. Older versions remain in `game_versions` so repairs continue to
  work.
- A GitHub Actions workflow runs unit tests and refreshes manifests every two
  hours on `main`.

## Development

```sh
python3 scripts/update-manifests.py          # dry run
python3 scripts/update-manifests.py --apply  # write updated manifests
python3 -m unittest discover -s tests -v     # run unit tests + schema checks
```

## License

The generator script and tests are licensed under the [0BSD](LICENSE) license.
All games and assets belong to miHoYo. This project is not affiliated with
miHoYo, Bilibili, CollapseLauncher, or TwintailTeam.
