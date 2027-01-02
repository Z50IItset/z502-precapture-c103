<p align="right"><b>English</b> | <a href="README.zh-CN.md">简体中文</a></p>

# z502-precapture-c103 — Open-Source Firmware Plugin Suite for Nikon Z50II (C1.03)

Clean-room persistent NOR firmware plugins (`.zplugin`, SAPLUGIN v6 via **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** / SAPP for one-click install & stock revert) for the **Nikon Z50II running official firmware C1.03**.

All **7 releases below ship as prebuilt clean-room `.zplugin` packages** (`0` unmodified stock firmware bytes, `0` third-party model weights, `0` ELF#2)—as long as your camera is on official C1.03, **no unpacked firmware file is required on your computer**. Most users should install the latest all-in-one **[`v4.3.0` Clean-Room Release](../../releases/tag/v4.3.0)** (`Z50II-C103-CleanRoom-v4.3.0.zplugin`):

| Plugin | Version | Distribution | Hardware Status | Summary |
|---|---|---|---|---|
| **1. C15 / C30 14-bit RAW Pre-Capture** | **`V1.1`** *(exp. `V1.2`)* | **Prebuilt download** (`releases/`) | **Live-verified** | Native 14-bit `.NEF` in C15/C30 + direct ACR support |
| **2. All-Profile Battery `%` HUD** | **`v19`** *(legacy `v18`)* | **Prebuilt download** ([`v1.4` / `v1.3` Release](../../releases)) | **Live-verified** | Smoothed `XX%` on Photo/Video LCD & EVF; `v19` adds anti-sag |
| **3. Rebootless Bird Model Hot-Swap** | **`v1.3` clean-room** / **`v3.9.2` source** | **Prebuilt (`v1.4`/`v1.3`)** + **Source (`src/hotswap/`)** | **Live-verified + QEMU** | Hold `AE-L/AF-L + ISO` to hot-swap models; `v3.9.2` adds Boot Auto-B6, sliced Core 2 Slot 36/37 & E7AT v5 EXIF |
| **4. EXPEED 7 Full-Width PDAF Opt** | **`v1.4` clean-room** | **Prebuilt download** ([`releases/v1.4-cleanroom-pdaf-20261223/`](releases/v1.4-cleanroom-pdaf-20261223/RELEASE-README.md)) | **Live-verified** | 7-word PDAF fix: anti-twig PairClu, vertical eye `#0x60`, 2× eye-head gate |
| **5. Bird AF Servo & Spatial Hooks + E7AT v5 Decoder** | **`v3.9.2` clean-room** | **Prebuilt (`v3.9.2` Release)** + **Builder (`tools/build_v39_2.py`)** | **Unicorn 97/97 + `Z50II-QEMU` verified** | 5 Bird-AF hooks (#4/#5/#7/#8/#16 `S1-W + S1+G`) + PDAF + Hot-Swap + E7AT v5 EXIF & `ShotInfo 0806` decoder |
| **6. All-in-One Telephoto Photo/Video + Stock-Styled 3-Row `i`-Menu + SNOR Persistence** | **`v4.1.4` clean-room** | **Prebuilt ([`v4.1.4` Release](../../releases/tag/v4.1.4))** | **Unicorn 11/11 + `Z50II-QEMU` (cold-reboot & dual-screen visual audit) verified** | Stock-matched `64×38` bold icons & LCD/EVF typography, 3rd-party lens (Tamron 150-500) HUD fix, mode-split 3-row `i`-menu (D-pad/OK/dials/touch), 8/8 SNOR power-off persistence, V1.2 Pre-Cap, Multi-Log + View Assist + Log NR, Gyroflow, Bitrate, Orient + full `v3.9.2` Bird AF |
| **7. Bird AF `bird_sd.inc` Fix + N-Log EVF Fix + No Standby Toggle (`R3[4]`)** | **`v4.3.0` clean-room** *(Latest)* | **Prebuilt (`Z50II-C103-CleanRoom-v4.3.0.zplugin`) + Source ([`v4.3.0` Release](../../releases/tag/v4.3.0))** | **Unicorn 5/5 + `Z50II-QEMU` PASS** | Prebuilt `539,386 B` clean-room `.zplugin` (`0` stock literals / `0` weights / `0` ELF#2): single-pass `24x64 KB` SD streaming (`V5.1`/`V4_CAL`/`RADAR1`), N-Log EVF View Assist fix, `R3[4]` No Standby (`0x7028` / `0x2559`) |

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
  - **`v19` (recommended latest):** Clean-room standalone `.zplugin` available directly in **[GitHub Releases](../../releases)** (source: `tools/build_battery_v19.py`).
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

### Plugin 3: In-Camera Rebootless Bird Model Hot-Swap (`v1.3` Clean-Room Package)

- **Status & Distribution:** The clean-room hot-swap engine (`src/hotswap/`, `0x401B0000`, `4,344 B`) is built by `tools/build_hotswap_cleanroom.py` with **`0` embedded model weights and `0` unmodified stock bytes**. Because its HUD delegates idle battery display to `0x401A0000`, **[GitHub Releases](../../releases)** provides two ready-to-flash clean-room bundles:
  - **Clean-Room 3-in-1 (recommended):** `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-E75.zplugin` (`V1.1` Pre-Capture + `v19` Battery + Hot-Swap engine)
  - **Clean-Room Minimal Hot-Swap:** `Z50II-C103-CleanRoom-BattV19-HotSwap3P-E75.zplugin` (`v19` Battery + Hot-Swap engine)
- **Hot-swap operation & HUD feedback:**
  - While not half-pressing the shutter, hold **`AE-L/AF-L + ISO`** to stream the next `Z8M1` `PCNNP744` body from SD root via `FILESRV` RPC into DRAM `0x0A0124C0B0` with CRC-32 verification, a lock-free AF submit gate, and automatic NOR rollback on error.
  - Cold-start first press loads `E7.5-preview`, cycling **`E5:5 → V2:2 → V0:S → E5:5`** without reboot; releasing restores the `v19` battery `%` readout. **Power-cycle anytime to restore the stock NOR bird model.**
- **Self-deployment & model sources (required):**
  - **No `.BIN` model weights are distributed in this repository or Releases.** Obtain the weights from their respective upstream sources below (wrapped in `Z8M1` format) and place them in your **SD card root**:
    - `PCNNP744_E75_PREVIEW.BIN` — `E7.5-preview` (HUD `E5:5`), source: **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** (related neural AF research: **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**)
    - `PCNNP744_V2.BIN` — `v2 Sky` high-recall (HUD `V2:2`), source: **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)** (YCX81 & RdWing)
    - `PCNNP744_V0.BIN` *(optional)* — stock C1.03 baseline (HUD `V0:S`); **if omitted, the 3rd press automatically restores the stock bird model directly from camera NOR (`V0:S`) and keeps cycling cleanly**—no reboot required.

---

### Plugin 4–7: All-in-One Telephoto, Bird AF, 3-Row `i`-Menu & `v4.3.0` Clean-Room Suite *(Latest Recommended)*

- **Status & Distribution:** Prebuilt **[`Z50II-C103-CleanRoom-v4.3.0.zplugin`](../../releases/tag/v4.3.0)** (`539,386 B`, `47 x 64 KiB` NOR units, SHA-256 `7cdf39eb9da9ffaae56345a8eaa78224cd63fff38892ad11d9424473a466fa7c`) integrates every feature from `V1.1/V1.2`, `v19`, `v1.4` PDAF, `v3.9.2` Bird AF, `v4.1.4` 3-row `i`-menu, and `v4.3.0` fixes into a single clean-room package (`0 B` stock literals, `0 B` weights, `0 B` ELF#2).
- **What's new in `v4.3.0`:**
  - **Bird AF `bird_sd.inc` real-device SD fix (`v4.3-A`):** Removes the extra 1-byte EOF probe that failed on camera FileService and switches to a 64 B header check plus single-pass `24 x 64 KB` streaming into `HS_BODY_VA` (`0x0A0124C0B0`). Exposes 3 SD IPU models (all sourced from [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models); `V2 Fusion` Core 2 Slot 36/37 requires a local Full self-build with ELF#2). Offline same-pipeline benchmarks on `aoyukkk/forest-bird-af` suggest: **`V5.1`** (`PCNNP744_V0.BIN`) for cluttered forest/branches (held-out `Test 80` `36.63` vs stock `18.21`; avoid for BIF), **`V4_CAL`** (`PCNNP744_E75_PREVIEW.BIN`) for close/mid perched eye lock (`49.0%` eye hit, `2.7%` empty-sky FAR; avoid for BIF), and **`RADAR1`** (`PCNNP744_V2.BIN`) for BIF & distant birds (FlowBIF-v5 `STGU-125` `49.12` vs stock `38.23`, `18.8%` empty FAR vs stock `24.5%`).
  - **Video N-Log EVF View Assist fix (`v4.3-B`):** Reverts 2 shared hooks and installs 4 dedicated branch/dirty hooks (`2,064 B` at `0x401D5000`); switching back from N-Log EVF View Assist to Photo M leaves no false color.
  - **No Standby toggle (`v4.3-C`) + custom `R3[4]` icon (`icon_patch`):** Adds Photo `i`-menu `R3[4]` (`No Standby` / `不进入待机`, `492 B` at `0x401CF000`, persisted in `Word4` bit 11 with CRC-8) with dedicated `64x38` icon `0x7028` / control `0x2559` on LCD and EVF.
  - **Built on `v4.1.4` & `v3.9.2`:** Retains stock-styled 3-row `i`-menu (D-pad/OK/dials/touch), 3rd-party telephoto lens HUD fix, SNOR power-off persistence, Multi-Log + View Assist + Log NR, Gyroflow 200 Hz telemetry, Bitrate, Orient, 7-word PDAF (`v1.4`), and 5 Bird-AF hooks (`v3.9.2`).
- **Full release notes & SD model replication table:** [`releases/v4.3.0-cleanroom-20270102/RELEASE_NOTES_v4.3.0.md`](releases/v4.3.0-cleanroom-20270102/RELEASE_NOTES_v4.3.0.md)

---

## Requirements, Install & Stock Revert

### Requirements
- **Camera:** Nikon Z50II running official **C1.03** firmware.
- **Flashing tool:** **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (Windows 11 / macOS 12+, [anyz.cam](https://anyz.cam)) + SD card (or `ZFlashCli` for CLI users).

### Prebuilt Clean-Room `.zplugin` Downloads
All packages below contain **`0` unmodified stock firmware bytes**, **`0` third-party weights**, and **`0` ELF#2**, ready to flash directly:
- **All-in-One `v4.3.0` Clean-Room Suite *(Latest Recommended)*:** [`Z50II-C103-CleanRoom-v4.3.0.zplugin`](../../releases/tag/v4.3.0) (`539,386 B`, `47` NOR units; 3-row `i`-menu, single-pass SD Bird AF hot-swap, N-Log EVF fix, `R3[4]` No Standby, Gyroflow, Multi-Log, Pre-Cap, PDAF & Bird AF hooks)
- **Previous All-in-One `v4.1.4` Clean-Room:** **[`v4.1.4` Release](../../releases/tag/v4.1.4)**
- **Bird AF `v3.9.2` Clean-Room:** **[`v3.9.2` Release](../../releases/tag/v3.9.2)**
- **Clean-Room 4-in-1 / Standalone PDAF (`v1.4`):** [`releases/v1.4-cleanroom-pdaf-20261223/`](releases/v1.4-cleanroom-pdaf-20261223/RELEASE-README.md) (`39,129 B` 4-in-1 / `493 B` standalone PDAF)
- **Legacy Minimal Bundles (`v1.3` / `v19` / `v1.1`):** **[GitHub Releases](../../releases)** and [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md) (standalone `V1.1` Pre-Capture `6,444 B` / standalone `v19` Battery HUD)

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

## Test Status

| Plugin | Check | Result |
|---|---|---|
| **Pre-Capture `V1.1`** | `verify_a2_map.py` + `tests/test_a2_unicorn_b2.py` (27 Unicorn tests) | **passed (27/27)** |
| **Pre-Capture `V1.1`** | Z50II hardware C15 (`AUTO`/`U2` 1 s) & C30 (1 s) `.NEF`, playback zoom, ACR, 14-bit (`15,394` levels) | **passed** |
| **Pre-Capture `V1.2`** | `test_v12_unicorn.py` (`a2_pre_count` C15 3 s / C30 2 s — experimental) | **passed offline (32/32)** |
| **Battery `v18` / `v1.1`** | Z50II 4-profile rendering + `V1.1 + v18` flash (`13` units, `13/13` readback `diff = 0`) | **passed (sealed)** |
| **Clean-Room Hot-Swap + `v19`** | `src/hotswap/` build gates (`.data/.bss/.got = 0`, `0` relocations) + bidirectional replay check | **passed offline (`apply_sim: PASS`)** |
| **`v3.9.2` Bird AF (`src/af_step1/` + Slot 36/37 + E7AT v5)** | Capstone (`0` FP/SIMD/LLSC/reloc) + Unicorn (**97/97**) + `Z50II-QEMU` cold boot/LCD-EVF/menu/single-shot/C15 `18` HE NEF | **passed (97/97 + QEMU + field-tested)** |
| **`v4.1.4` Telephoto + 3-Row `i`-Menu + SNOR Persist** | Unicorn (**11/11**) + `Z50II-QEMU` cold-reboot & dual-screen LCD/EVF visual audit | **passed (11/11 + QEMU)** |
| **`v4.3.0` Clean-Room Suite (`Z50II-C103-CleanRoom-v4.3.0.zplugin`)** | Three-zeros audit (`0` stock literals / `0` weights / `0` ELF#2) + Unicorn (**5/5**) + WSL `Z50II-QEMU` LiveView / Photo `i`-Menu / `R3[0]` / `R3[4]` (`0x7028`) smoke (`NACK=0`, `UNMODELLED=0`) | **passed (5/5 + QEMU + three-zeros)** |

See [CHANGELOG.md](CHANGELOG.md) for the full `v3.9.2` technical breakdown (Boot Auto-B6, sliced Core 2 Slot 37 `BIRDNP_V2` with `150 ms` cooldown / `300 ms` UI yield, 5 Bird-AF hooks `#4/#5/#7/#8/#16` with `Shadow-S1+G` guards, and `tools/decode_v39_exif_e7at.py`).

---

<details>
<summary>Developer & Offline Source Builds (requires local C1.03 firmware & toolchain)</summary>

To rebuild clean-room `.zplugin` packages from source—or to locally build the extended Single-Point AF / Dynamic-Area AF (S/M/L) + embedded EXPEED 7 model combo (see [docs/af-singlepoint-dyn-models.md](docs/af-singlepoint-dyn-models.md))—you need Python 3.10+ (`unicorn`, `keystone-engine`, `capstone`), WSL (Ubuntu) `aarch64-linux-gnu-gcc-14`, and your own local `eg2295_0103d0.bi` (ignored by `.gitignore`):

```sh
# 1. Clean-room base modules & hot-swap packages
python tools/verify_a2_map.py --eg /path/to/eg2295_0103d0.bi
python tools/build_a2.py --eg /path/to/eg2295_0103d0.bi --out build/a2
python tools/build_battery_v18.py --eg /path/to/eg2295_0103d0.bi --out build/v18/eg-batt-icon-v18.bi
python tools/build_battery_v19.py --eg /path/to/eg2295_0103d0.bi --out build/v19/eg-batt-icon-v19.bi
python tools/build_combo.py --eg /path/to/eg2295_0103d0.bi --out build/combo
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode batt-hotswap --out build/hotswap_cleanroom_batt
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom-3in1 --out build/hotswap_cleanroom_3in1

# 2. v3.9.2 Unified Builder — Clean-Room (redistributable) & Local Full (self-build only)
# Clean-Room: V1.1 Pre-Capture + v19 Battery + 7-word PDAF + 5 Bird-AF Hooks + Hot-Swap + E7AT v5 EXIF
python tools/build_v39_2.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom --out build/v39_2_cleanroom

# Local Full (adds your own YCX81/z8-extended ELF#2 Core 2 Slot 36/37 & optional ROM High-Recall V2)
python tools/build_v39_2.py --eg /path/to/eg2295_0103d0.bi --mode full --z8-extended /path/to/z8-extended --bird-v2 /path/to/PCNNP744_V2.BIN --out build/v39_2_full

# v4.1.x Local Full Assembler (overlays user-supplied upstream weights/ELF#2/arena onto public CleanRoom-v4.1.4.zplugin; personal use only, do NOT redistribute)
#   --z8-arena /path/to/arena_v35.bin: optional, enables Single-Point AF subject detection + Dynamic-Area AF S/M/L (South-Bridge/z8-single-point-subject-detection)
python tools/build_v41_2_full.py \
  --eg /path/to/eg2295_0103d0.bi \
  --cleanroom-zplugin /path/to/Z50II-C103-CleanRoom-v4.1.4-Telephoto-Log-Gyro-iMenu-Persist.zplugin \
  --z8-extended /path/to/z8-extended \
  --e7-models /path/to/expeed7-models \
  --bird-v2 /path/to/PCNNP744_V2.BIN \
  --z8-arena /path/to/arena_v35.bin \
  --out build/v41_4_local_full

# 3. Extended local build (legacy v3.2)
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --batt v19 --hotswap --ipu-keys 740,744,754 --bird v4 --out build/v32 --emit-zplugin Z50II-C103-COMBO-v3.2-PreCapV11-BattV19-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754-HotSwap3P-E75.zplugin

# 4. Offline regression suites
python tests/test_a2_unicorn_b2.py
python tests/test_dynappend_unicorn.py
python tests/test_af_combo_verify.py
```

</details>

---

## Disclaimer

This is an unofficial, independent project. It is **not affiliated with, authorized, or endorsed by Nikon Corporation** or Adobe Inc. "Nikon" and "Z50II" are trademarks of Nikon Corporation, and "Adobe Camera Raw" is a trademark of Adobe Inc.; trademarks are used solely to describe compatibility.

This repository and its GitHub Releases contain **no Nikon firmware**, no decrypted or modified `.bi` images, no NOR flash dumps, no `.NEF`/`.DNG` captures, no third-party `.BIN` model weights, **no cryptographic keys**, **no exploits**, and **no firmware decryption tools**. Released clean-room `.zplugin` files contain only differential SAPLUGIN v6 patch records (`0` unmodified stock firmware bytes). Users supply their own camera and are responsible for complying with applicable laws in their jurisdiction.

The software is provided **as is, without warranty of any kind**. Modifying camera NOR firmware can void your warranty and carries risk of data loss, card corruption, or hardware failure. **Do not install it on a camera you cannot afford to recover or service.**

---

## Acknowledgements

This project builds on insights, tooling, and open-source research shared by the Nikon camera modding community—sincere thanks to all authors and maintainers:

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** — inspired the Table-Free 5-Hook A2 pre-capture architecture (`mark` / `keep` / `re-store` / `fill` / `release`).
- **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** — provided the Single-Point AF subject detection arena, dual-box coexistence stub, and `06-dynamic-area.md` Dynamic-Area AF research.
- **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) (YCX81 & RdWing)** & **[YCX81/z8-extended](https://github.com/YCX81/z8-extended)** — provided the retrained EXPEED 7 subject-detection IPU weights (`PCNNP744_V5_1/RADAR1/V4/V3/V2.BIN`, `PCNNP740.BIN`, `PCNNP754.BIN`), Core 2 Slot 36/37 architecture (`BIRD_V4L_576_V1` / `BIRDNP_V2`), and measurement tooling.
- **[aoyukkk/forest-bird-af](https://github.com/aoyukkk/forest-bird-af)** — sincere thanks for open-sourcing the forest-bird and Bird-in-Flight evaluation suites (Benchmark 500 Hard, Benchmark 1500 `v2-HQ` brand-neutral SAM 2.1 re-annotation with `hierarchical-af-ap-v1` 3-tier AF AP, and FlowBIF-v5 Open 40 `STGU-125`), providing objective, reproducible benchmarks for Z50II `v4.3.0` SD model selection.
- **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** & **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)** — heartfelt thanks to **NNIIYYYX** and **KFusen** for training and sharing next-generation EXPEED 7 bird detection preview weights (`PCNNP744_E75_PREVIEW.BIN`) and neural AF research, enabling rebootless SD-card hot-swapping on the Z50II.
- **[Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)** — empirical EXPEED 7 continuous bird AF micro-drift study and read-only AF telemetry reference.
- **[BCLWC/Z502-Patch](https://github.com/BCLWC/Z502-Patch)** — inspired and informed Z50II native bilingual menu integration, LCD/EVF Lens Info HUD, ICM-42605 200 Hz gyroscope telemetry (Gyroflow `.MOV` / `.gcsv`), video bitrate scaling, and `tkhd` rotation matrix modules.
- **[QHXWL/zf-mods](https://github.com/QHXWL/zf-mods)**, **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** & **`QHXWL/zf-battery`** — informed Multi-Log (`N-Log / S-Log3 / Log3G10` + View Assist + Log High-ISO NR unlock), Open Gate bottom-16-row descriptor fix, TicoRAW CBR length estimation, Adobe Camera Raw `0xC7D5` metadata compatibility, preview `SubIFD` population, and native HUD battery percentage layout/anti-flicker design.
- **[Wayne-u/z52-fxcore](https://github.com/Wayne-u/z52-fxcore)** — informed same-generation EXPEED 7 SNOR power-off persistence, FXCore ABI v3 resident loader & dynamic SD hot-patch architecture, USB/PTP live debugging, and H.265 3:2 Open Gate porting.
- **[GoldJohnKing/z8-modfusion](https://github.com/GoldJohnKing/z8-modfusion)** — multi-module conflict-free integration, model verification, and license-compliant distribution reference.
- **[WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra)** — non-invasive Nikon Z-series extension framework and foundational community research.
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** — foundational Nikon Z-series firmware patching research, tooling, and ecosystem references.
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (`ZFlashCore`) & **[AnyZcam/zplugin-examples](https://github.com/AnyZcam/zplugin-examples)** — SAPLUGIN v6 `.zplugin` format, service-boot loader, and cross-platform GUI/CLI tool enabling one-click flashing and stock recovery.

---

## License

Licensed under the **GNU Affero General Public License v3.0 or later** ([AGPL-3.0-or-later](LICENSE)), requiring preservation of copyright and attribution notices, source disclosure (including network/service use), and copyleft distribution under the same license.

- External flashing tools (`ZFlashKit` / `ZFlashCore`, `CC BY-NC-SA 4.0`) remain separate external programs and are not bundled or linked into this repository's source code.
- See [NOTICE.md](NOTICE.md) for upstream credits, license boundaries, and intellectual property notices.
