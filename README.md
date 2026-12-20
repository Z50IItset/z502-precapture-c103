<p align="right"><b>English</b> | <a href="README.zh-CN.md">简体中文</a></p>

# z502-precapture-c103 — Open-Source Firmware Plugin Suite for Nikon Z50II (C1.03)

Persistent NOR firmware patches (`.zplugin`, SAPLUGIN v6 via **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** / SAPP for one-click install & stock revert) and reproducible clean-room builders for the **Nikon Z50II, stock firmware C1.03** (`eg2295_0103d0.bi`).

This repository provides **4 conflict-free plugins** isolated in non-overlapping NOR code caves (installable standalone or combined locally):

| Plugin | Module Version | Distribution | Hardware Status | Summary |
|---|---|---|---|---|
| **1. C15 / C30 14-bit RAW Pre-Capture** | **`V1.1`** *(exp. `V1.2`)* | **Prebuilt download** (`releases/`, no `.bi` needed) | **Live-verified** | Native 14-bit `.NEF` in C15/C30 + direct ACR support |
| **2. All-Profile Battery `%` HUD** | **`v19`** *(legacy `v18`)* | **Prebuilt download** (`v19` in [Releases](../../releases), no `.bi` needed) | `v18` verified / `v19` awaiting field feedback | Smoothed `XX%` on Photo/Video LCD & EVF; `v19` adds anti-sag |
| **3. Single-Point + Dynamic AF & EXPEED 7 Models** | Bundled in **`v2.0`** | **Local source build** (requires local `.bi`) | **Live-verified** | Single-Point dual-box + Dynamic S/M/L + `744 V4 / 740 / 754` |
| **4. Rebootless 3-Profile Bird Hot-Swap** | Clean-room pkg / **`v3.2`** | **Clean-room pkg in [Releases](../../releases)** (no `.bi` needed) or local `v3.2` + **SD self-deploy** | `apply_sim: PASS` (pending field feedback) | Hold `AE-L/AF-L + ISO` to cycle `E5:5 → V2:2 → V0:S` |

> [!NOTE]
> **Which plugins work WITHOUT a local `eg2295_0103d0.bi` file?**
> As long as your Z50II is already running official **C1.03**, you do **not** need `eg2295_0103d0.bi` on your computer to flash any prebuilt clean-room `.zplugin`: **Plugin 1 (`V1.1` Pre-Capture)**, **Plugin 2 (`v19`/`v18` Battery HUD)**, and **Plugin 4's Clean-Room Hot-Swap packages** (`BattV19 + Hot-Swap` or `PreCapV11 + BattV19 + Hot-Swap` 3-in-1; SD-card `.BIN` models are still self-deployed). Only **Plugin 3 (Single-Point/Dynamic AF + embedded models)** and **local `v2.0`/`v3.2` source rebuilds** require a local `eg2295_0103d0.bi`.
>
> **Versioning at a glance (module versions vs. combined build versions):**
> - **Per-module versions:** Pre-Capture is `V1.1` (offline experimental `V1.2`); Battery HUD is `v18` → **`v19`**; clean-room Hot-Swap packages are built via `tools/build_hotswap_cleanroom.py`.
> - **Combined build versions:** **`v1.1`** (Pre-Capture `V1.1` + Battery `v18`, sealed prebuilt) → **`v2.0`** (5-in-1: adds Single-Point/Dynamic AF + IPU models, local build) → **`v3.2`** (6-in-1: upgrades Battery to `v19` + adds 3-profile Bird Hot-Swap, local build).

> [!WARNING]
> `.zplugin` patches modify non-volatile SPI NOR flash (`64 KiB` sectors) and execute with EL1 privileges.
> **Never stack two `.zplugin` packages—always `revert` to stock `state=empty` before installing anything else.** Use at your own risk; see [Disclaimer](#disclaimer) and [NOTICE.md](NOTICE.md).

---

## Plugins (Detailed Breakdown)

### Plugin 1: C15 / C30 14-bit RAW Pre-Capture (`V1.1`)

- **Status & Distribution:** **Live-verified on Nikon Z50II C1.03**; standalone and `V1.1 + v18` prebuilt packages live in [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md) (source: `src/a2/`, `tools/build_a2.py`).
- **What it does:**
  - Stock C1.03 restricts C15 / C30 to JPEG only; `V1.1` enables native **14-bit TicoRAW HE `.NEF`** output at **15 fps (`C15`)** and **30 fps (`C30`)** with pre-capture (`d3` `0.3 / 0.5 / 1.0 s`), passing all other modes through untouched.
  - Populates full `subIFD0` / `subIFD2` previews for on-camera zoom and valid CRC-16 `0xC7D5` MakerNote tags so **Adobe Camera Raw opens `.NEF` files directly**.
  - **Table-Free 5-Hook A2 Architecture:** `1,752 B` freestanding payload at `0x401AC000` (`.data/.bss/.got = 0`), reusing stock `Pool 0x3E` and DCF writer; verified 15,394 contiguous 14-bit levels on `DSC_9179.NEF`.
- **Notes & offline extension:**
  - Fixed to TicoRAW HE (`3.0 bpp`, ~7.8 MB/frame); ensure Pre-Release Capture is enabled (`1 s`) in `U1 / U2 / U3` before shooting.
  - `src/a2/` also contains an offline experimental `V1.2` (`a2_pre_count` for C15 `3 s` / C30 `2 s`) that passes `32/32` Unicorn tests but has **not** been tested on a real camera and is not in prebuilt releases.
- **Technical docs:** [docs/a2-precapture.md](docs/a2-precapture.md)

---

### Plugin 2: All-Profile Smooth Battery Percentage HUD (`v19` / legacy `v18`) — *Experimental*

- **Status & Distribution:**
  - **`v19` (recommended latest):** Clean-room standalone `.zplugin` available directly in **[GitHub Releases](../../releases)** (`0` unmodified stock firmware bytes, `0` third-party weights; source: `tools/build_battery_v19.py`), and integrated into `v3.2`.
  - **`v18` (legacy baseline):** Live-verified across all 4 display profiles; sealed standalone package in [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md) (source: `tools/build_battery_v18.py`).
- **What it does:**
  - Resides at `0x401A0000` and converts the stock 5-bar battery icon (`item[2]` across views `0x15..0x18`) in-place into a smoothed **`XX%`** readout on **Photo LCD, Photo EVF, Video LCD, and Video EVF** without touching `[ 8.8k ]` or `[43m41s]`.
  - **What's new in `v19` vs. `v18`:**
    1. Raises the `0%` floor to **`6500 mV`** (11-point LUT: `[6500, 6860, 7080, 7170, 7250, 7330, 7420, 7550, 7720, 7910, 8150]` mV) to match real EN-EL25a low-battery warnings;
    2. Stronger anti-burst/recording sag filtering (slower EMA `asr #8` + 16-frame step-down hysteresis);
    3. Smooth **`+1%` recovery** every 20 frames once voltage stabilizes (`filt_pct - disp_pct >= 3`).
- **Accuracy caveat:** Stock `BatteryCheckService` reads raw terminal voltage (`F3EC`) rather than a hardware Coulomb counter; treat the readout as an experimental reference. For stock battery reliability, use the standalone `V1.1` Pre-Capture package.
- **Technical docs:** [docs/battery-pct-hud.md](docs/battery-pct-hud.md)

---

### Plugin 3: Single-Point AF + Dynamic-Area AF (S/M/L) + EXPEED 7 Models (`v2.0`, Local Build)

- **Status & Distribution:** **`v2.0` 5-in-1 (`91` NOR units) is live-verified on Z50II C1.03**. Because it incorporates external upstream binaries/weights, it is **not distributed prebuilt** under `AGPL-3.0-or-later`—compile locally via `tools/build_af_combo.py`.
- **What it does:**
  - **Single-Point AF Subject Detection + Dual-Box (`0x401E4000`):** Relocated from **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** (`arena_v35.bin`), rendering both the native single-point box and white subject/eye box in `AF-C`.
  - **Dynamic-Area AF (S/M/L) Subject Detection (`0x401E5DC0`):** Clean-room `src/af/dynappend.S` + `D1..D6` + `S1` mode-2 allowlist; preserves native dynamic frame & assist points (**`S`/`M`: eye box; `L`: head/body box**).
  - **Selective EXPEED 7 IPU Upgrades:** Weights from **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)** (YCX81 & RdWing), upgrading **Bird `PCNNP744_V4`** (pose-balanced, `11.1×` lower FP than stock; optional `V3`/`V2`), **Animal `PCNNP740`**, and **Airplane `PCNNP754`**, keeping People (`700`), Vehicle (`750`), and Auto NeuPro-S 100% stock.
- **Technical docs:** [docs/af-singlepoint-dyn-models.md](docs/af-singlepoint-dyn-models.md)

---

### Plugin 4: In-Camera Rebootless 3-Profile Bird Hot-Swap (Clean-Room Pkg / `v3.2` 6-in-1)

- **Two ways to install:**
  - **Option A — Clean-Room Hot-Swap packages (no `.bi` needed, **[GitHub Releases](../../releases)**):** Built by `tools/build_hotswap_cleanroom.py` with **`0` `arena_v35.bin` bytes, `0` embedded weights, and `0` unmodified stock bytes**. Because `hs_hud_wrap` delegates idle battery display to `0x401A0000`, two clean-room packages are offered: `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-E75.zplugin` (`V1.1` Pre-Capture + `v19` Battery + Hot-Swap 3-in-1) and `Z50II-C103-CleanRoom-BattV19-HotSwap3P-E75.zplugin` (`v19` Battery + Hot-Swap only).
  - **Option B — Full `v3.2` 6-in-1 (local build):** Builds on `v2.0` (Single-Point/Dynamic AF + embedded models) with `v19` Battery HUD and `src/hotswap/` (`0x401B0000`, `3,968 B`); passed **`apply_sim: PASS`** and byte-exact rebuild (`4,228,191 B`, `363` records, `94` NOR units, `SHA-256: 57a91496...`). Build locally via `tools/build_af_combo.py --batt v19 --hotswap`.
- **Hot-swap operation & HUD feedback:**
  - While not half-pressing the shutter, hold **`AE-L/AF-L + ISO`** to stream the next `Z8M1` `PCNNP744` body from SD root via `FILESRV` RPC into DRAM `0x0A0124C0B0` with CRC-32 verification, a lock-free AF submit gate, and automatic NOR rollback on error.
  - Cold-start first press loads `E7.5-preview`, cycling **`E5:5 → V2:2 → V0:S → E5:5`** without reboot; releasing restores the `v19` battery `%` readout.
- **Self-deployment & model sources (required):**
  - **No `.BIN` model weights are distributed in this repository or Releases.** Obtain the weights from their respective upstream sources below (wrapped in `Z8M1` format) and place **only these 3 files in your SD card root** (remove old `PCNNP744_V4.BIN` / `PCNNP744_V3.BIN`):
    - `PCNNP744_E75_PREVIEW.BIN` — `E7.5-preview` (HUD `E5:5`), source: **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** (related neural AF research: **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**)
    - `PCNNP744_V2.BIN` — `v2 Sky` high-recall (HUD `V2:2`), source: **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)** (YCX81 & RdWing)
    - `PCNNP744_V0.BIN` — stock C1.03 baseline (HUD `V0:S`), source: extracted locally from your own stock Z50II C1.03 firmware `eg2295_0103d0.bi` (`PCNNP 744`, `0x423400B0`; if you do not have `.bi`, you can deploy just the first two models and power-cycle anytime to restore the stock NOR bird model)
- **Technical docs:** [docs/af-singlepoint-dyn-models.md](docs/af-singlepoint-dyn-models.md#5-in-camera-rebootless-tri-profile-bird-hot-swap-v32-0x401b0000)

---

## Requirements, Install & Stock Revert

### Requirements
- **Camera & firmware:** Nikon Z50II running stock **C1.03** (**no local `eg2295_0103d0.bi` is required** if you only flash prebuilt clean-room `.zplugin` packages; local rebuilds require stock `eg2295_0103d0.bi`, SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`).
- **Flashing tool:** **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (Windows 11 / macOS 12+, [anyz.cam](https://anyz.cam)) + SD card (or `ZFlashCli` for CLI users).
- **Local rebuilding (only for `v2.0` / `v3.2` or rebuilding clean-room packages):** Python 3.10+ (`unicorn`, `keystone-engine`, `capstone`), WSL (Ubuntu) `aarch64-linux-gnu-gcc-14`, and your own local `eg2295_0103d0.bi`.

### Prebuilt Clean-Room `.zplugin` Downloads (No `eg2295_0103d0.bi` Needed)
All packages below contain **`0` unmodified stock firmware bytes**, **`0` `arena_v35.bin` bytes**, and **`0` third-party weights**:
- **Clean-Room 3-in-1 (`V1.1` Pre-Capture + `v19` Battery + Hot-Swap Engine, recommended):** `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-E75.zplugin` (**[GitHub Releases](../../releases)**; self-deploy SD models)
- **Clean-Room Minimal Hot-Swap (`v19` Battery + Hot-Swap Engine):** `Z50II-C103-CleanRoom-BattV19-HotSwap3P-E75.zplugin` (**[GitHub Releases](../../releases)**; self-deploy SD models)
- **Standalone Battery HUD `v19` (latest anti-sag):** `Z50II-C103-Battery-Icon-Pct-AllProfiles-v19.zplugin` (**[GitHub Releases](../../releases)**, `9` NOR units)
- **Sealed `v1.1` Combo (`V1.1` Pre-Capture + `v18` Battery):** [`releases/v1.1-combo-c15c30-battv18-20261215/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md) (`23,566 B`, `13` NOR units)
- **Sealed Standalone Pre-Capture (`V1.1` only — stock battery icon):** `releases/v1.1-combo-c15c30-battv18-20261215/standalone/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30.zplugin` (`6,444 B`, `5` NOR units)
- **Sealed Standalone Battery HUD (legacy `v18`):** `releases/v1.1-combo-c15c30-battv18-20261215/standalone/Z50II-C103-Battery-Icon-Pct-AllProfiles-v18.zplugin` (`17,378 B`, `9` NOR units)

### Method A: One-Click Install / Revert with ZFlashKit (Recommended)
1. **Prepare the SD card:** Insert your camera's SD card and let ZFlashKit write the service boot files automatically.
2. **Boot into SAPP service mode:** Insert the card into the Z50II and power on while holding **Picture Control + AE-L/AF-L + Full Shutter Press** for ~2 seconds.
3. **Install:** Connect via USB, choose your `.zplugin` (**if an older plugin is active, click Revert first**), and click **Install**.
4. Power-cycle cleanly to use; re-enter SAPP and click **Revert / Remove** anytime to restore stock C1.03.

### Method B: Advanced / CLI (`ZFlashCli`)

<details>
<summary>Show manual <code>ZFlashCli.exe</code> commands</summary>

```powershell
# Pre-flight check (MUST report state=empty before installing)
ZFlashCli.exe --tty COM6 hello
ZFlashCli.exe --tty COM6 history
ZFlashCli.exe --tty COM6 nor-id    # Expect JEDEC c8:68:1b
ZFlashCli.exe --tty COM6 nor-stat  # Expect geometry=00010000 (64 KiB), poisoned=0

# Flash .zplugin
ZFlashCli.exe --tty COM6 upload  <your-plugin.zplugin>
ZFlashCli.exe --tty COM6 check
ZFlashCli.exe --tty COM6 install
ZFlashCli.exe --tty COM6 history   # Confirm ACTIVE, revertable=yes

# Revert to stock C1.03 anytime
ZFlashCli.exe --tty COM6 revert
ZFlashCli.exe --tty COM6 history   # Confirm state=empty
```

</details>

---

## Build & Test (Offline)

Supply your own local `eg2295_0103d0.bi` (ignored by `.gitignore`):

```sh
# 1. Clean-room base modules & hot-swap packages (0 stock bytes, 0 arena_v35.bin, 0 embedded weights)
python tools/verify_a2_map.py --eg /path/to/eg2295_0103d0.bi
python tools/build_a2.py --eg /path/to/eg2295_0103d0.bi --out build/a2
python tools/build_battery_v18.py --eg /path/to/eg2295_0103d0.bi --out build/v18/eg-batt-icon-v18.bi
python tools/build_battery_v19.py --eg /path/to/eg2295_0103d0.bi --out build/v19/eg-batt-icon-v19.bi
python tools/build_combo.py --eg /path/to/eg2295_0103d0.bi --out build/combo
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode batt-hotswap --out build/hotswap_cleanroom_batt
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom-3in1 --out build/hotswap_cleanroom_3in1

# 2. v2.0 5-in-1 (requires local South-Bridge/z8-single-point-subject-detection & YCX81/expeed7-models)
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --ipu-keys 740,744,754 --bird v4 --out build/af_v4 --emit-zplugin Z50II-C103-COMBO-PreCapV11-BattV18-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754.zplugin

# 3. v3.2 6-in-1 (Batt v19 + 3-profile Bird Hot-Swap E5:5/V2:2/V0:S + Single-Point/Dynamic AF + Models)
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --batt v19 --hotswap --ipu-keys 740,744,754 --bird v4 --out build/v32 --emit-zplugin Z50II-C103-COMBO-v3.2-PreCapV11-BattV19-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754-HotSwap3P-E75.zplugin

# 4. Offline regression suites (run after every code change)
python tests/test_a2_unicorn_b2.py
python tests/test_dynappend_unicorn.py
python tests/test_af_combo_verify.py
```

---

## Test Status

| Plugin / Suite | Check | Result |
|---|---|---|
| **Pre-Capture `V1.1`** | `verify_a2_map.py` + `tests/test_a2_unicorn_b2.py` (27 Unicorn tests) | **passed (27/27)** |
| **Pre-Capture `V1.1`** | Z50II hardware C15 (`AUTO`/`U2` 1 s) & C30 (1 s) `.NEF`, playback zoom, ACR, 14-bit (`15,394` levels) | **passed** |
| **Pre-Capture `V1.2`** | `test_v12_unicorn.py` (`a2_pre_count` C15 3 s / C30 2 s — experimental) | **passed offline (32/32)** |
| **Battery `v18` / `v1.1`** | Z50II 4-profile rendering + `V1.1 + v18` flash (`13` units, `13/13` readback `diff = 0`) | **passed (sealed)** |
| **AF & Models (`v2.0`)** | `tests/test_dynappend_unicorn.py` (3/3) + Z50II hardware 5-in-1 (`91` units: Single-Point dual-box, Dynamic S/M/L, `744 V4`/`740`/`754`) | **passed** |
| **Hot-Swap + `v19` (`v3.2`)** | `tests/test_af_combo_verify.py` + `apply_sim` & byte-exact source rebuild (`4,228,191 B`, `94` units, `SHA-256: 57a91496...`) | **passed offline (`apply_sim: PASS`)** |

---

## Disclaimer

This is an unofficial, independent project. It is **not affiliated with, authorized, or endorsed by Nikon Corporation** or Adobe Inc. "Nikon" and "Z50II" are trademarks of Nikon Corporation, and "Adobe Camera Raw" is a trademark of Adobe Inc.; trademarks are used solely to describe compatibility.

This repository and its GitHub Releases contain **no Nikon firmware**, no decrypted or modified `.bi` images, no NOR flash dumps, no `.NEF`/`.DNG` captures, no third-party `.BIN` model weights, **no cryptographic keys**, **no exploits**, and **no firmware decryption tools**. Released clean-room `.zplugin` files contain only differential SAPLUGIN v6 patch records (`0` unmodified stock firmware bytes). Users supply their own camera and stock firmware and are responsible for complying with applicable laws in their jurisdiction.

The software is provided **as is, without warranty of any kind**. Modifying camera NOR firmware can void your warranty and carries risk of data loss, card corruption, or hardware failure. **Do not install it on a camera you cannot afford to recover or service.**

---

## Acknowledgements

This project builds on insights, tooling, and open-source research shared by the Nikon camera modding community—sincere thanks to all authors and maintainers:

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** — inspired the Table-Free 5-Hook A2 pre-capture architecture (`mark` / `keep` / `re-store` / `fill` / `release`).
- **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** — provided the Single-Point AF subject detection arena, dual-box coexistence stub, and `06-dynamic-area.md` Dynamic-Area AF research ported to Z50II C1.03.
- **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) (YCX81 & RdWing)** — provided the retrained EXPEED 7 subject-detection IPU weights (`PCNNP744_V4/V3/V2.BIN`, `PCNNP740.BIN`, `PCNNP754.BIN`) and benchmark methodology.
- **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** & **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)** — heartfelt thanks to **NNIIYYYX** and **KFusen** for training and sharing next-generation EXPEED 7 bird detection preview weights (`PCNNP744_E75_PREVIEW.BIN`) and neural AF research, enabling rebootless SD-card hot-swapping on the Z50II.
- **[Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)** — empirical EXPEED 7 continuous bird AF micro-drift study and read-only AF telemetry reference.
- **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** & **`QHXWL/zf-battery`** — informed TicoRAW CBR length estimation, Adobe Camera Raw `0xC7D5` metadata compatibility, preview `SubIFD` population, and native HUD battery percentage layout/anti-flicker design.
- **[GoldJohnKing/z8-modfusion](https://github.com/GoldJohnKing/z8-modfusion)** — multi-module conflict-free integration, model verification, and license-compliant distribution reference.
- **[WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra)** — non-invasive Nikon Z-series extension framework and foundational community research.
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** — foundational Nikon Z-series firmware patching research, tooling, and ecosystem references.
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (`ZFlashCore`) & **[AnyZcam/zplugin-examples](https://github.com/AnyZcam/zplugin-examples)** — SAPLUGIN v6 `.zplugin` format, service-boot loader, and cross-platform GUI/CLI tool enabling one-click flashing and stock recovery.

---

## License

Licensed under the **GNU Affero General Public License v3.0 or later** ([AGPL-3.0-or-later](LICENSE)), requiring preservation of copyright and attribution notices, source disclosure (including network/service use), and copyleft distribution under the same license.

- External flashing tools (`ZFlashKit` / `ZFlashCore`, `CC BY-NC-SA 4.0`) remain separate external programs and are not bundled or linked into this repository's source code.
- See [NOTICE.md](NOTICE.md) for upstream credits, license boundaries, and intellectual property notices.
