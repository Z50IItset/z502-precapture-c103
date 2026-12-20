<p align="right"><b>English</b> | <a href="README.zh-CN.md">简体中文</a></p>

# z502-precapture-c103 — C15 / C30 14-bit RAW Pre-Capture, Battery % HUD (`v19`), Single-Point / Dynamic AF & Rebootless Bird Hot-Swap (`v3.2`) on Nikon Z50II

Persistent NOR patches (`.zplugin`, SAPLUGIN v6 via `ZFlashKit` / SAPP) and reproducible clean-room builders for the **Nikon Z50II, firmware C1.03** (`eg2295_0103d0.bi`).

- **Clean-Room Prebuilt GitHub Releases:**
  - **Standalone Battery `%` HUD (`v19`):** Raises the `0%` floor to `6500 mV` with anti-burst-sag filtering and smooth `+1%` recovery—available directly in [GitHub Releases](../../releases) (`0` unmodified stock firmware bytes, `0` third-party weights, reproducible from `AGPL-3.0-or-later` source).
  - **Sealed `v1.1` Release ([`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)):** Conflict-free **Pre-Capture `V1.1` + Battery `v18`** combo and standalone `.zplugin` packages.
- **Source-Only 6-in-1 AF + Rebootless Hot-Swap Builder (`v3.2`, `tools/build_af_combo.py` + `src/af/` + `src/hotswap/`):** Local builder combining `V1.1` + **`Battery v19`** + **Single-Point AF Subject Detection** + **Dynamic-Area AF (S/M/L) Subject Detection** + **EXPEED 7 IPU Model Upgrades (`Bird 744 V4`, `Animal 740`, `Airplane 754`)** + **In-Camera Rebootless Tri-Profile Bird Hot-Swap (`E5:5 → V2:2 → V0:S → E5:5`)**, compiled locally from your own stock firmware + upstream clones with **new SD-card hot-swap models deployed by the user** *(no stock firmware, third-party binaries, or neural-network weights are hosted in this repository or Releases; see [NOTICE.md](NOTICE.md))*.

| Feature | Stock Nikon Z50II (C1.03) | `v1.1` / `v19` *(Prebuilt Release)* · `v3.2` *(Local Build + Self-Deployed Models)* |
|---|---|---|
| **C15 / C30** (*High-Speed Frame Capture +*) | 15 / 30 fps, **JPEG only** (pre-capture `d3` `0.3 / 0.5 / 1.0 s`) | **15 / 30 fps native `.NEF` (14-bit TicoRAW HE)** with full previews (`subIFD0`/`subIFD2`), pre-capture working (`1 s` verified in `AUTO` / `U2`), **opens directly in Adobe Camera Raw** *(in `v1.1` & `v3.2`)* |
| **Battery Indicator** *(experimental / try-out)* | 5-bar battery icon only | **Voltage-estimated smoothed `XX%` percentage** (`0..100%`) across Photo LCD/EVF and Video LCD/EVF (`v18` in `v1.1`; **standalone `v19` anti-sag `.zplugin` in Releases** & integrated in `v3.2`) |
| **Single-Point AF** | No subject detection | **Single-Point AF Subject Detection + Dual-Box Coexistence** *(built locally via `tools/build_af_combo.py`)* |
| **Dynamic-Area AF (S / M / L)** | No subject detection | **Dynamic-Area AF (S / M / L) Subject Detection** keeping native frame & assist points (`S`/`M`: eye box, `L`: head/body box) *(built locally via `tools/build_af_combo.py`)* |
| **EXPEED 7 Subject Models + Hot-Swap** | Stock C1.03 weights | Upgraded **Bird (`744 V4`)**, **Animal (`740`)**, **Airplane (`754`)** IPU weights + **hold `AE-L/AF-L + ISO`** to hot-swap **`E5:5 → V2:2 → V0:S → E5:5`** without reboot *(local build; SD-card models self-deployed)* |

> [!WARNING]
> `.zplugin` patches modify non-volatile SPI NOR flash (`64 KiB` sectors) and execute with full EL1
> privileges inside the camera firmware. Flashing over an already-active plugin, hardware faults, or
> mismatched firmware can freeze the camera or fail to boot. **Never stack two `.zplugin` packages—always
> `revert` to `state=empty` before installing anything else.** You use this at your own risk; see
> [Disclaimer](#disclaimer) and [NOTICE.md](NOTICE.md).

---

## What's New (`v3.2` & `Battery v19`)

- **Battery Percentage HUD upgraded to `v19` (`tools/build_battery_v19.py`):**
  - Raises the `0%` cutoff floor to `6500 mV` (11-point LUT: `[6500, 6860, 7080, 7170, 7250, 7330, 7420, 7550, 7720, 7910, 8150]` mV) to match real EN-EL25a low-battery warnings.
  - Improves anti-burst/recording sag filtering (slower EMA `asr #8` + 16-frame step-down hysteresis) and adds smooth `+1%` rebound every 20 frames once voltage recovers (`filt_pct - disp_pct >= 3`).
  - **The standalone `v19` Battery HUD `.zplugin` is eligible for direct download from GitHub Releases** (100% clean-room `AGPL-3.0-or-later` source build, `0` unmodified stock firmware bytes and `0` third-party weights; also reproducible locally via `tools/build_battery_v19.py`).
- **In-Camera Rebootless Tri-Profile Bird Hot-Swap (`v3.2`, `src/hotswap/` + `config/c103-hotswap-hooks.json`, `0x401B0000`, `3,968 B`):**
  - While not half-pressing the shutter, hold **`AE-L/AF-L + ISO`** to cycle **`E5:5 → V2:2 → V0:S → E5:5`** without rebooting (cold-start first press loads `E7.5-preview`), and release to restore the `v19` battery `%` readout.
  - **Self-deployment required for new models on SD card:** To strictly comply with `AGPL-3.0-or-later` and copyright boundaries, **no model weights (`.BIN`) are bundled in this repository or GitHub Releases**. Obtain them from their upstream developers and place only these 3 files in your SD card root (remove old `PCNNP744_V4.BIN` / `PCNNP744_V3.BIN`):
    - `PCNNP744_E75_PREVIEW.BIN` (`E7.5-preview`, HUD `E5:5`)
    - `PCNNP744_V2.BIN` (`v2 Sky` high-recall, HUD `V2:2`)
    - `PCNNP744_V0.BIN` (stock C1.03 baseline, HUD `V0:S`)

---

## Live-Verified vs Source-Only / Experimental Scope

- **Live-Verified Clean-Room Prebuilt Release (`releases/v1.1-combo-c15c30-battv18-20261215/`) & Clean-Room GitHub Releases:**
  - **Pre-Capture `V1.1`**, **Battery HUD `v18` / `v19` *(experimental try-out)***, and the combined **`V1.1 + v18`** package (`v1.1` uses `13` NOR units, `632` records, `0` unmodified stock bytes, `13/13` unit readback `diff = 0`; standalone `v19` Battery HUD is likewise a clean-room differential `.zplugin`).
- **Source-Only 6-in-1 AF & `v3.2` Hot-Swap Builder (`tools/build_af_combo.py`, `src/af/`, `src/hotswap/`, `tools/build_battery_v19.py`):**
  - Extends `V1.1 + v18/v19` with **Single-Point AF Subject Detection** (`0x401E4000`), **Dynamic-Area AF (S/M/L)** (`0x401E5DC0`, clean-room `src/af/dynappend.S` + `D1..D6` + `S1` mode-2 allowlist), **EXPEED 7 IPU Models (`Bird 744 V4`, `Animal 740`, `Airplane 754`)**, and **`v3.2` Tri-Profile Bird Hot-Swap (`0x401B0000`, `3,968 B`)**.
  - `v2.0` (`91` NOR units) was live-verified on Z50II C1.03 hardware. **`v3.2`** (`4,228,191 B`, `363` records, `94` NOR units, `SHA-256: 57a91496...`, `apply_sim: PASS`) has passed offline byte-exact rebuild and replay verification (pending field shooting feedback). Because it incorporates external `arena_v35.bin` and model weights, it is **not distributed as a prebuilt GitHub Release**—build it locally and deploy the SD card hot-swap models yourself. Always `revert` to `state=empty` before flashing. See [docs/af-singlepoint-dyn-models.md](docs/af-singlepoint-dyn-models.md).
- **Experimental / Offline-Only (`V1.2` currently in `src/a2/`):**
  - `src/a2/` currently contains an experimental `a2_pre_count` extension (`V1.2`, extending the `Max` `d3` preset to `3 s` in C15 and `2 s` in C30). `V1.2` passes `32/32` Unicorn emulation checks offline, but has **not** been tested on a real camera and is **not** part of the sealed `V1.1 + v18` release.

---

## Features

### 1. C15 / C30 14-bit TicoRAW Pre-Capture (`V1.1`, [docs/a2-precapture.md](docs/a2-precapture.md))

Instead of allocating large DRAM ring tables and rewriting DCF queues from scratch, the **Table-Free 5-Hook A2 Architecture** leverages the Z50II's own C1.03 HSFC RAW encoding and DCF NEF assembly path:

- **Native `.NEF` output at 15 fps (`C15`) and 30 fps (`C30`):** gates strictly on `HSFC_MODE` (`0x0a03ce7a48 == 6` for C15 or `== 3` for C30). All other modes (`C60`, `C120`, `CL`, `CH`, `S`, video) pass through unmodified to stock behavior.
- **Zero private RAM allocation / zero manual DCF locks:** uses a `1,752 B` freestanding AArch64 payload (`.data = 0`, `.bss = 0`, `.got = 0`, `-ffixed-x18`) stored in a zeroed NOR code cave (`0x401ac000` in the combo build). Reuses the camera's own `Pool 0x3E` (`0x41019104`) and stock DCF writer (`DB_ADD` / `DB_CANCEL` / ring teardown).
- **Full preview slots (`subIFD0` + `subIFD2`) & native Adobe Camera Raw support:**
  - Validates and copies preview stream descriptors (`S+0x100`, `S+0x120`, `S+0x140`, stream `type == 1`), producing full FHD (`subIFD0`) and medium (`subIFD2`) JPEG previews inside the `.NEF` so on-camera playback and zoom work properly.
  - Populates `M+0x2a4 = 2` and `M+0x278 = 0x0e8815d000080010` during `fill`, causing stock MakerNote writers (`0x406ef9d0` / `0x406ef82c`) to write valid `0xC7D5` `tag 0x000d = 13` (HE) and `tag 0x000b = (16, 8, 5568, 3712)` with valid CRC-16 checksums so **Adobe Camera Raw opens `.NEF` files directly**.
- **Verified 14-bit tonal domain:** `DSC_9179.NEF` (converted to DNG and inspected) spans raw sensor values `868..16383` (black level `1008`, white level `15892`), with **15,394 contiguous levels** and midtone step size `1`.

#### Limits & trade-offs (`V1.1`)

- **RAW format:** fixed to High Efficiency **TicoRAW HE (`3.0 bpp`, ~7.8 MB RAW payload)** computed as `((30 * w * h) / 80) & ~511` (`0x764400` for `5568×3712`; `5600×3728` active sensor frame). Companion `subIFD3` (`384×256` tiny thumbnail) stays empty (`0×0`), which does not affect camera playback or ACR.
- **Pool `0x3E` theoretical margin in C30:** static numbers give `0x3b5c000 / 0x782400 ≈ 7.9` frames vs `~30` frames at `30 fps × 1 s`; however, live camera verification passed C30 with `1 s` pre-capture cleanly without errors. Longer windows (`V1.2` `2 s / 3 s`) remain unverified on hardware.
- **Usage note for `U1 / U2 / U3` modes:** C15/C30 in custom modes requires **Pre-Release Capture** to be set non-zero (e.g., `1 s`) in camera settings; otherwise C15 captures normal non-pre-capture bursts.

### 2. All-Profile Smooth Battery Percentage HUD (`v18`, [docs/battery-pct-hud.md](docs/battery-pct-hud.md)) — *Experimental / Try-Out*

- **In-place replacement across views `0x15..0x18`:** converts `item[2]` pack records (`0x1f4a`, `0x1f4d`, `0x1f56`) from icon (`kind = 4`) to text (`kind = 2`) bound to unused stock `TEXT_INIT` slot `0xC0`, displaying `XX%` cleanly in Photo LCD, Photo EVF, Video LCD, and Video EVF without touching `[ 8.8k ]` or `[43m41s]`.
- **Voltage LUT + monotonic anti-bounce filter:** reads terminal millivolts (`F3EC`) against an 11-point LUT (`6020..8150 mV`), applies `EMA >> 5` + 6-frame step-down hysteresis (and 32-frame `≥ +8%` unlock for charging) in unused slot `0xC1`.
- **Important accuracy note (why it is experimental):** Stock C1.03 `BatteryCheckService` exposes raw terminal voltage (`F3EC`), not a hardware Coulomb-counter State-of-Charge (`SoC`). Voltage varies under load (`I × R_int`), temperature, battery aging, and between `EN-EL25` / `EN-EL25a` / third-party packs; additionally, empirical 4K60 logging only covered `7359 → 6018 mV`, while `> 7360 mV` points were extrapolated. **Treat the readout as a rough experimental reference; if you want strict stock reliability, use the standalone `V1.1` Pre-Capture-only `.zplugin`. Contributions for load/temperature-compensated OCV or SubCPU telemetry are welcome!** (See [docs/battery-pct-hud.md](docs/battery-pct-hud.md#accuracy-limitations--improvement-ideas-contributions-welcome).)

---

## How it works

1. **Pre-Capture `V1.1` (`0x401ac000..0x401ae000`):** hooks 12 firmware instruction words across 5 roles (`mark` ×7, `keep` ×1, `re_store` ×1, `fill` ×2 post-call branches, `release` ×1). Before any binary patch is emitted, `tools/build_a2.py` checks every hooked address against the stock C1.03 instruction words in [`config/c103-a2-five-role-map.json`](config/c103-a2-five-role-map.json).
2. **Battery HUD `v18` (`0x401a0000..0x401a0e15`):** patches the 4 `item[2]` draw calls (`0x4041f6c4`) in views `0x15..0x18`, updates 3 pack records + 4 `RWData` slots (`0xC0`), and shifts the 4 EVF container-list references (`0xA02834440 -> 0xA02834444`).
3. **Conflict-free merge:** `V1.1` changes `[26, 230, 231, 245, 246]` (`1,612 B` in combo) and `v18` changes `[26, 65, 66, 911, 913, 914, 916, 917, 1182]` (`1,474 B`), with **`0 B` intersection** (`3,086 B` total across `13` NOR sectors).

---

## Requirements

- **Nikon Z50II** running stock firmware **C1.03** (`eg2295_0103d0.bi`, SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`).
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (Windows 11 / macOS 12+ desktop app — also available at [anyz.cam](https://anyz.cam)) and an SD memory card to install or remove `.zplugin` packages directly over USB. (Advanced users can alternatively use `ZFlashCli` from `ZFlashCore`.)
- Optional for rebuilding / running offline checks:
  - Python 3.10+ with `unicorn` and `keystone-engine`
  - WSL (Ubuntu) with `aarch64-linux-gnu-gcc-14` / `binutils`
  - Your own locally supplied `eg2295_0103d0.bi` (never included in this repo).

---

## Install & Revert (`.zplugin`)

Prebuilt clean-room `.zplugin` packages are included in [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md):

- **Main Combo (`V1.1 + v18`):** `Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin` (`23,566 B`, `13` NOR units)
- **Standalone Pre-Capture (`V1.1` only — stock battery icon):** `standalone/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30.zplugin` (`6,444 B`, `5` NOR units)
- **Standalone Battery HUD (`v18` only — experimental):** `standalone/Z50II-C103-Battery-Icon-Pct-AllProfiles-v18.zplugin` (`17,378 B`, `9` NOR units)
- **Full AF Upgrade (`Single-Point AF + Dynamic-Area AF S/M/L + EXPEED 7 Models + V1.1 + v18`):** build locally via `tools/build_af_combo.py` (see [Build & Test](#build--test-offline) and [docs/af-singlepoint-dyn-models.md](docs/af-singlepoint-dyn-models.md)).

### Method A: One-Click Install / Remove with ZFlashKit (Recommended)

Use **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** on Windows 11 or macOS:

1. **Prepare the SD card:** Insert your camera's SD card into your computer and let **ZFlashKit** prepare the service boot files automatically.
2. **Boot the camera into SAPP service mode:** Put the card back into the Z50II and power it on while holding the button combination shown in ZFlashKit (**Picture Control + AE-L/AF-L + Full Shutter Press** for ~2 seconds).
3. **Install the `.zplugin`:** Connect the camera via USB, select your `.zplugin` file inside ZFlashKit (confirm no older plugin is active first — revert first if one is installed), and click **Install**.
4. Power-cycle the camera cleanly, then test C15/C30 RAW pre-capture and the HUD.
5. **To remove / restore stock C1.03:** Re-enter SAPP mode with ZFlashKit and click **Revert / Remove**.

### Method B: Advanced / CLI (`ZFlashCli`)

<details>
<summary>Show manual <code>ZFlashCli.exe</code> commands</summary>

Confirm stock state (`history` must report `state=empty` — back up sectors via `nor-pull` if desired):

```powershell
ZFlashCli.exe --tty COM6 hello
ZFlashCli.exe --tty COM6 history   # MUST report state=empty before installing
ZFlashCli.exe --tty COM6 nor-id    # Expect JEDEC c8:68:1b
ZFlashCli.exe --tty COM6 nor-stat  # Expect geometry=00010000 (64 KiB), poisoned=0
```

Flash or revert:

```powershell
# Flash
ZFlashCli.exe --tty COM6 upload  Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin
ZFlashCli.exe --tty COM6 check
ZFlashCli.exe --tty COM6 install
ZFlashCli.exe --tty COM6 history   # Confirm ACTIVE, units=13, revertable=yes

# Revert back to stock C1.03 at any time
ZFlashCli.exe --tty COM6 revert
ZFlashCli.exe --tty COM6 history   # Confirm state=empty
```

</details>

---

## Build & test (offline)

All source code and builders needed to reproduce every `.zplugin` package are included in this repository (`src/a2/`, `tools/build_a2.py`, `tools/build_battery_v18.py`, `tools/build_combo.py`). Supply your own `eg2295_0103d0.bi` locally (ignored by `.gitignore`).

Verify hook guards & mapping against `eg2295_0103d0.bi`:
```sh
python tools/verify_a2_map.py --eg /path/to/eg2295_0103d0.bi
```

Build the standalone A2 `enable0` / `V1.1` candidates (`tools/build_a2.py`, WSL `aarch64-linux-gnu-gcc-14`):
```sh
python tools/build_a2.py --eg /path/to/eg2295_0103d0.bi --out build/a2
```

Build the experimental Battery Percentage HUD (`v18`, reproducible SHA-256 `f88d3db8...`) and the sealed `V1.1 + v18` combo image (reproducible SHA-256 `d10fe90b...`):
```sh
python tools/build_battery_v18.py --eg /path/to/eg2295_0103d0.bi --out build/v18/eg-batt-icon-v18.bi
python tools/build_combo.py --eg /path/to/eg2295_0103d0.bi --out build/combo
```

Build & test the `v2.0` AF combo locally (`V1.1 + v18 + Single-Point AF + Dynamic-Area AF + optional EXPEED 7 models`; clone external upstreams locally first):
```sh
# 1. Code-only AF combo (requires local South-Bridge/z8-single-point-subject-detection arena_v35.bin)
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --out build/af_code --emit-zplugin Z50II-C103-COMBO-PreCapV11-BattV18-SinglePointAF-DynAF.zplugin

# 2. Full 5-in-1 (`v2.0`: Bird V4 + Animal 740 + Airplane 754, requires local YCX81/expeed7-models clone)
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --ipu-keys 740,744,754 --bird v4 --out build/af_v4 --emit-zplugin Z50II-C103-COMBO-PreCapV11-BattV18-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754.zplugin

# 3. Full 6-in-1 (`v3.2`: Batt v19 + HotSwap3P E75/V2/V0 + Bird V4 + Animal 740 + Airplane 754)
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --batt v19 --hotswap --ipu-keys 740,744,754 --bird v4 --out build/v32 --emit-zplugin Z50II-C103-COMBO-v3.2-PreCapV11-BattV19-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754-HotSwap3P-E75.zplugin

# 4. Run Dynamic-Area AF Unicorn tests & local AF combo / v3.2 builder verification
python tests/test_dynappend_unicorn.py
python tests/test_af_combo_verify.py
```

Run the 27-case A2 Unicorn emulation suite against the freshly built `enable0` and combo images:
```sh
python tests/test_a2_unicorn_b2.py
```

Package or verify `.zplugin` / `.zplugin.dryrun` bidirectional apply/revert hashes using external `ZFlashCore-main/host`:
```sh
python tools/zc_sappatch_guard.py --help
```

---

## Test status

| Check | Result |
|---|---|
| `verify_a2_map.py` (stock C1.03 SHA-256, 7 `mark` callers, 2 `fill` callers, `keep` / `re_store` / `release` guards, 4 negative offset checks, NOR unit mapping) | **passed** |
| `tests/test_a2_unicorn_b2.py` (27 Unicorn AArch64 tests: `enable0` passthrough, non-HSFC passthrough, C15 & C30 full 5-role chains, real `x30` return flow, `0xC7D5` setup, `pv_one` preview slots, single-free teardown) | **passed (27/27)** |
| `test_v12_unicorn.py` (32 Unicorn tests covering offline `V1.2` `a2_pre_count` C15 `3 s` / C30 `2 s` & menu text swaps — **offline emulation only**) | **passed offline (32/32)** |
| Nikon Z50II C1.03 real camera — **C15 (`AUTO` & `U2`, 1 s pre-capture)** `.NEF` output, playback zoom, native **Adobe Camera Raw** import, **14-bit tonal domain** (`15,394` contiguous levels) | **passed** |
| Nikon Z50II C1.03 real camera — **C30 (`30 fps`, 1 s pre-capture)** live shooting (`V1.1`) | **passed** |
| Nikon Z50II C1.03 real camera — **Battery Percentage HUD (`v18`)** rendering across Photo LCD, Photo EVF, Video LCD, Video EVF *(voltage-based accuracy limited)* | **passed (rendering)** |
| Combined **`V1.1 + v18` `.zplugin`** flash (`13` NOR units, `632` records, `3,086` B) -> `13/13` readback `diff = 0` & `HISTORY ACTIVE, revertable=yes` | **passed** |
| `tests/test_dynappend_unicorn.py` (Dynamic-Area AF stub Unicorn AArch64 checks: S/M/L active append, count=0 passthrough, boundary states) | **passed (3/3 suites)** |
| `tests/test_af_combo_verify.py` (local source-rebuild & SAPLUGIN replay verification for `v2.0` code-only, `Bird V4`, & `v3.2` `Batt v19 + HotSwap3P-E75` builds) | **passed** |
| Z50II C1.03 `v3.2` (`4,228,191 B`, `94` NOR units, `SHA-256: 57a91496...`, `3,968 B` hotswap payload, `Batt v19`) — `apply_sim` & byte-exact source rebuild | **passed (`apply_sim: PASS`)** |
| Nikon Z50II C1.03 real camera — **Locally built `v2.0` 5-in-1 Combo (`Bird V4`, `91` NOR units)**: Single-Point AF dual-box (`AF-C`), Dynamic-Area `S/M` eye box + `L` head/body box (assist points preserved), Animal `740` / Airplane `754` / Bird `744 V4`, Pre-Capture `V1.1`, Battery `v18` | **passed** |

**Not yet tested on a real camera:** `V1.2` extended pre-capture durations (`3 s` in C15 / `2 s` in C30 via `a2_pre_count`).

---

## Disclaimer

This is an unofficial, independent project. It is **not affiliated with, authorized, or endorsed by Nikon Corporation** or Adobe Inc. "Nikon" and "Z50II" are trademarks of Nikon Corporation, and "Adobe Camera Raw" is a trademark of Adobe Inc.; trademarks are used solely to describe compatibility.

This repository contains **no Nikon firmware**, no decrypted or modified `.bi` images, no NOR flash dumps, no `.NEF`/`.DNG` captures, **no cryptographic keys**, **no exploits**, and **no firmware decryption tools**. Released `.zplugin` files contain only differential SAPLUGIN v6 patch records (newly authored/modified bytes, target offsets, and CRC-32/SHA-256 verification digests) plus minimal pre-patch guard words to prevent flashing mismatched firmware. Users supply their own camera and stock firmware and are responsible for complying with applicable laws in their jurisdiction.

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
