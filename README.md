<p align="right"><b>English</b> | <a href="README.zh-CN.md">简体中文</a></p>

# z502-precapture-c103 — C15 / C30 14-bit RAW Pre-Capture & Experimental Battery Percentage HUD on the Nikon Z50II

Persistent NOR patches (`.zplugin`, SAPLUGIN v6 via `ZFlashKit` / SAPP) for the **Nikon Z50II, firmware C1.03** (`eg2295_0103d0.bi`).

This release merges two conflict-free patches into a single installable, single-command-revertable package (`Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin`, also provided as standalone `.zplugin` packages):

| Feature | Stock Nikon Z50II (C1.03) | With this patch (`V1.1 + v18`) |
|---|---|---|
| **C15 / C30** (*High-Speed Frame Capture +*) | 15 / 30 fps, **JPEG only** (pre-capture `d3` `0.3 / 0.5 / 1.0 s`) | **15 / 30 fps native `.NEF` (14-bit TicoRAW HE)** with full-resolution previews (`subIFD0`/`subIFD2`), pre-capture working (`1 s` verified in `AUTO` / `U2`), **opens directly in Adobe Camera Raw** |
| **Battery Indicator** *(experimental / try-out)* | 5-bar battery icon only | **Voltage-estimated smoothed `XX%` percentage** (`0..100%`) in place of the battery icon across Photo LCD/EVF and Video LCD/EVF |

> [!WARNING]
> `.zplugin` patches modify non-volatile SPI NOR flash (`64 KiB` sectors) and execute with full EL1
> privileges inside the camera firmware. Flashing over an already-active plugin, hardware faults, or
> mismatched firmware can freeze the camera or fail to boot. **Never stack two `.zplugin` packages—always
> `revert` to `state=empty` before installing anything else.** You use this at your own risk; see
> [Disclaimer](#disclaimer) and [NOTICE.md](NOTICE.md).

---

## Live-Verified vs Experimental Scope

- **Live-Verified Release (`releases/v1.1-combo-c15c30-battv18-20261215/`):**
  - **Pre-Capture `V1.1`**: C15 (`15 fps`) + C30 (`30 fps`) 14-bit RAW pre-capture via the table-free 5-hook A2 architecture. Verified on real hardware (C15 + U2 `1 s` pre-capture, C30 `1 s` pre-capture, in-camera playback zoom, Adobe Camera Raw direct open, and 14-bit tonal continuity).
  - **Battery HUD `v18` *(experimental / best-effort reference)***: All-profile smooth battery percentage readout (`Photo LCD`, `Photo EVF`, `Video LCD`, `Video EVF`). Verified rendering reliably across all four profiles on hardware; **accuracy is limited because it estimates percentage from terminal voltage (`F3EC`) rather than a hardware Coulomb counter—treat it primarily as an experimental try-out (`以尝试/参考为主`)**. Community PRs/ideas for better SoC estimation are very welcome!
  - **Combined Package (`V1.1 + v18`)**: Relocates A2 to `0x401ac000` while keeping `v18` at `0x401a0000` with `0 B` overlap (`13` NOR units total). Flashed, `13/13` unit readback verified (`diff = 0`), and sealed.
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

Download the sealed, hardware-tested `.zplugin` packages from the repository Releases page or [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md):

- **Main Combo Package (`V1.1 + v18`):** `Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin` (`23,566 B`, 13 NOR units)
- **Standalone Pre-Capture (`V1.1` only — recommended if you prefer stock battery icon):** `standalone/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30.zplugin` (`6,444 B`, 5 NOR units)
- **Standalone Battery HUD (`v18` only — experimental):** `standalone/Z50II-C103-Battery-Icon-Pct-AllProfiles-v18.zplugin` (`17,378 B`, 9 NOR units)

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

**Not yet tested on a real camera:** `V1.2` extended pre-capture durations (`3 s` in C15 / `2 s` in C30 via `a2_pre_count`).

---

## Disclaimer

This is an unofficial, independent project. It is **not affiliated with, authorized, or endorsed by Nikon Corporation** or Adobe Inc. "Nikon" and "Z50II" are trademarks of Nikon Corporation, and "Adobe Camera Raw" is a trademark of Adobe Inc.; trademarks are used solely to describe compatibility.

This repository contains **no Nikon firmware**, no decrypted or modified `.bi` images, no NOR flash dumps, no `.NEF`/`.DNG` captures, **no cryptographic keys**, **no exploits**, and **no firmware decryption tools**. Released `.zplugin` files contain only differential SAPLUGIN v6 patch records (newly authored/modified bytes, target offsets, and CRC-32/SHA-256 verification digests) plus minimal pre-patch guard words to prevent flashing mismatched firmware. Users supply their own camera and stock firmware and are responsible for complying with applicable laws in their jurisdiction.

The software is provided **as is, without warranty of any kind**. Modifying camera NOR firmware can void your warranty and carries risk of data loss, card corruption, or hardware failure. **Do not install it on a camera you cannot afford to recover or service.**

---

## Acknowledgements

This project builds on insights, tooling, and open-source research shared by the Nikon camera modding community—sincere thanks to the authors of these projects:

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** — inspired the Table-Free 5-Hook A2 pre-capture architecture (`mark` / `keep` / `re-store` / `fill` / `release`).
- **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** — informed TicoRAW CBR length estimation, Adobe Camera Raw `0xC7D5` metadata compatibility (`tag 0x000b` / `0x000d`), preview `SubIFD` population, and repository documentation layout.
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** — foundational Nikon Z-series firmware patching research, tooling, and ecosystem references.
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (`ZFlashCore`) — the SAPLUGIN v6 `.zplugin` format, service-boot loader, and cross-platform GUI/CLI tool enabling one-click flashing and stock recovery.

---

## License

Licensed under the **GNU Affero General Public License v3.0 or later** ([AGPL-3.0-or-later](LICENSE)), requiring preservation of copyright and attribution notices, source disclosure (including network/service use), and copyleft distribution under the same license.

- External flashing tools (`ZFlashKit` / `ZFlashCore`, `CC BY-NC-SA 4.0`) remain separate external programs and are not bundled or linked into this repository's source code.
- See [NOTICE.md](NOTICE.md) for upstream credits, license boundaries, and intellectual property notices.
