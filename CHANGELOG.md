# Changelog

All notable changes to **z502-precapture-c103** are documented in this file.

## [v4.3.0] — 2027-01-02

### Highlights / 核心更新

- **Bird AF `bird_sd.inc` real-device SD fix & i-Menu fixes (`v4.3-A`)**:
  - Removed the extra 1-byte EOF `HS_SD_READ` probe that returned non-zero on real FileService and replaced 1,508-call 1 KB two-pass pre-read with a 64 B header check plus single-pass `24 x 64 KB` streaming into `HS_BODY_VA` (`0x0A0124C0B0`).
  - Fixed cold-boot `Word4=3` (`V2联合`) volume readiness retry, acknowledged terminal SD/CRC failures without overwriting `Word4`, and allowed `z502_bird_model_set()` before `HS_STATE_VA` init.
  - 中文。移除实机精确 EOF 试读报错，改为 64 B 头部校验加单遍 `24x64 KB` 流式加载；修复冷启动 `Word4=3` 等待 `A:` 挂载、失败 ack 不改写 `Word4` 以及未初始化先入邮箱。
- **Video N-Log EVF View Assist fix (`v4.3-B`)**:
  - Fixed N-Log View Assist color path using live DRAM truth tables (`2,064 B` at `0x401D5000..0x401D5810`); switching back to Photo M leaves no false color.
- **No Standby toggle (`v4.3-C`) & custom `R3[4]` icon (`icon_patch`)**:
  - Added Photo i-Menu `R3[4]` (`不进入待机` / `No Standby`, `492 B` at `0x401CF000..0x401CF1EC`), persisted in `Word4` bit 11 (`0x00000800`) with CRC-8.
  - Added custom `64x38` grayscale icon `0x7028` and control `0x2559` on LCD and EVF so `R3[4]` no longer shares lens icon `0x7023`.
- **Prebuilt clean-room `.zplugin` & model guide**:
  - Ships prebuilt **`Z50II-C103-CleanRoom-v4.3.0.zplugin`** (`539,386 B`, SHA-256 `7cdf39eb9da9ffaae56345a8eaa78224cd63fff38892ad11d9424473a466fa7c`, EG SHA-256 `477d7400ed680f0021e0fec1fd93addffcb6b86d60d6fc4ec5a4f1d45e264cfe`, `coalesce_gap = 0`, `13,888` records, `47 x 64 KiB` NOR units), passing three-zeros compliance (`0` stock literals / `0` model weights / `0` ELF#2), Unicorn `5/5 PASS`, and WSL `Z50II-QEMU` smoke `PASS`.
  - CleanRoom exposes the 3 SD IPU models (`V5.1`, `V4_CAL`, `RADAR1`); `V2 Fusion` (Core 2 Slot 36/37) requires a local Full self-build with ELF#2.

## [v4.1.4] — 2026-12-30

### Highlights / 核心更新

- **Stock-Matched `i`-Menu Row 3 Icons & Dual-Screen Typography (`v4.1.4`)**:
  - **Nikon-Style `64×38` Bold Icons**: Redrew all 8 custom `i`-menu icons (`bird`, `raw`, `burst`, `lens`, `log`, `gyro`, `bitrate`, `orient`, `6,040 B` @ `0x401DA000`) with 4× supersampled bold strokes matching the visual weight and footprint of stock Row 1–2 icons on both LCD and EVF.
  - **4 Independent `FONT_RECORD` Slots & LCD/EVF Size Scaling**: Separated tile value (`0x2520+col`), header title (`0x2530`), description (`0x2531`), and full value (`0x2532`) into 4 dedicated 16 B font records (moving `STATE_SLOT` to slot `231` / `0xA0340C6F0`, well below `0xA0340C7E0`), eliminating same-frame font overwrite and matching native title glyph heights (LCD **34 px vs stock 34 px**, EVF **25 px vs stock 26 px**).
  - **Full-Width Header Alignment**: Expanded LCD detail header (`[0, 98, 720, 110]`) and aligned EVF detail header (`[224, 428, 576, 96]`) to stock `wid=0x2199`, completely eliminating the EVF gray-bar step with zero clipping or overlap.
- **3rd-Party Telephoto Lens Info HUD Fix (`v4.1.3`, included in `v4.1.4`)**:
  - **Tamron 150-500mm & 3rd-Party Lens Support**: Fixed focal length reading to properly fall back to `LV_INFO + 0x318` when `+0x316 == 0`, and removed erroneous `LV_INFO + 0x3C1` `is_inf` check that broke single-mode Focal / Distance display on 3rd-party lenses.
  - **Dynamic `view 0x3B` Width & Background Clear**: Dynamically widens `view 0x3B item[0]` rect when `BOTH` (Focal + Distance) is active (LCD `44..212`, EVF `234..450`; restored to stock `108 / 310` on `OFF`) and invokes stock background clear (`0x4042B300(0x3B, 0)`), fixing text truncation and character overlap on the `"m"` suffix.
- **Local Self-Build Script Fix (`tools/build_v41_2_full.py`)**:
  - Fixed `--z8-arena` to properly relocate `arena_v35.bin` (`0x401E4000`), apply all **16/16** `single_point_patches`, compile/install `dynappend` (`0x401E5DC0`), and apply all **13/13** `dynamic_af.patches` (Single-Point AF subject detection + Dynamic-Area AF S/M/L). Works with both `CleanRoom-v4.1.2` and `CleanRoom-v4.1.4`.

### Verification Summary / 验证摘要

- **Clean-Room Compliance (`CleanRoom-v4.1.4.zplugin`)**: `472,184 B`, **`0` unmodified stock firmware bytes (`coalesce_gap = 0`)**, **`0` third-party model weights**, **`0` ELF#2 bytes**, `44` NOR units, SAPLUGIN v6 CRC32 PASS, `apply_sim` / `revert_sim` PASS (exact stock SHA-256 `824b1cfb…7ef7a8`), `0 B` overlap with FXCore high cave (`0x408D4000..0x408FFFFF`).
- **Binary Redlines**: `.data/.bss/.got = 0`, `0` relocations, `0` FP/SIMD, `0` LL/SC, `87` Simplified Chinese UI strings (`0` missing glyphs), inline `dc civac + dsb sy` only.
- **Unicorn & Real-RTOS QEMU (`Z50II-QEMU`) + Independent Cross-Review**:
  - Unicorn **`11/11 PASS`** (`test_imenu_v412_unicorn` 8/8 + `test_lens_hud_v413_unicorn` 3/3).
  - QEMU same-package verification: still JPG + 14-bit HE NEF decode PASS; C15 `15+3` (`18` unique 14-bit HE NEF / `0` JPG, `V1.2` 18/18/18) PASS; 8/8 SNOR power-off + same-`nand.img` cold reboot PASS; LCD & EVF settled screenshots verified (`0/0/0/0` EVF stripe transitions across all 4 Row 3 tiles, `unmodelled=0`, `guest_writes=false`).

## [v4.1.2] — 2026-12-28

### Highlights / 核心更新

- **Mode-Split 3-Row `i`-Menu GUI with Camera-Style Icons, Full Physical Controls & Yellow Focus Highlight**:
  - **Photo `i`-menu Row 3 (4 tiles)**: **Bird AF Model** (`Stock / V0 / V2 / V2 Fusion`), **RAW Pre-Capture** (`V1.2` On/Off), **Pre-Capture Duration** (`Stock / 2× / Max`: C15 up to 45 frames / 3 s, C30 up to 60 frames / 2 s), **Lens Info HUD** (`Off / Focal / Dist. / Both`, visible on both LCD & EVF).
  - **Video `i`-menu Row 3 (5 tiles)**: **Log Profile** (`N-Log / S-Log3 / Log3G10`), **Gyroscope Data** (`Off / Embed in MOV / GCSV / Both`), **Video Bitrate** (`0.5×..2.0×`, capped at 600 Mbps), **Video Orientation** (`Off / Auto / 90° CW / 270° CCW / 180°`), **Lens Info HUD**.
  - **Full Physical Button & Command Dial Support (`v4.1.2`)**: D-pad cross-row navigation & wrap-around (`0x404D7640 → 0x404D6160`), unified Photo (`0x59`) & Video (`0xB3`) OK/activate (`0x4045AFDC`: `0x27` / `0x1C`), **Main Command Dial (`0x48 / 0x49`)** and **Sub Command Dial (`0x4A / 0x4B`)**, plus touchscreen tap-to-select/cycle. Hides stock Row 1–2 yellow cursor when Row 3 is focused and draws native Nikon yellow highlight on both LCD & EVF.
- **True Power-Off SNOR Persistence for All 8 Plugin Settings (`v4.1.2`)**:
  - All 8 custom settings (`Word1–4`, preserving stock low bytes) now invoke stock SNOR commit (`0x40FE11F8` posting `0x1000` → `0x40FE0A44` batch flush) so settings survive full power-off and cold reboot.
  - **Bird AF Model** preference is independently persisted in `Word4` and restored on cold boot ahead of Auto-B6.
- **Telephoto Video Suite & Multi-Log (`v4.0`)**:
  - **Multi-Log + View Assist + Log High-ISO NR Unlock**: 5-stage G8 ISP (`N-Log` / `S-Log3` / `Log3G10`), 4-hook View Assist, and unlocked High-ISO NR menu under 10-bit H.265 N-Log.
  - **Gyroflow Telemetry (`ICM-42605` 200 Hz FIFO)**: Auto-calibration (0.5 s stationary window) + lossless 64-bit `mdat` + `meta/gpmd` tail-embed in `.MOV` and/or `.gcsv` sidecar.
  - **Video Bitrate Scaling & `tkhd` Rotation Matrix**: Safe `CheckEncOpenParam` rollback on out-of-range bitrate; zero-transcode `tkhd` orientation tag.
  - **Dual-Screen Lens Info HUD (LCD + EVF)** & native Simplified Chinese glyph-audited UI (`0` missing glyphs).
- **Retains Full `v3.9.2` Bird AF Core**: 5 Bird-AF servo/spatial hooks (`#4/#5/#7/#8/#16 S1-W + Shadow-S1+G`), full-width PDAF opt, `v19` Battery HUD, and E7AT v5 EXIF telemetry.

### Verification Summary / 验证摘要

- **Clean-Room Compliance (`CleanRoom-v4.1.2.zplugin`)**: `467,899 B`, **`0` unmodified stock firmware bytes (`coalesce_gap = 0`)**, **`0` third-party model weights**, **`0` ELF#2 bytes**, SAPLUGIN v6 **`12,122/12,122`** CRC32 PASS, `apply_sim` / `revert_sim` PASS (exact stock SHA-256 `824b1cfb…7a8`).
- **Binary Redlines**: `.data/.bss/.got = 0`, `0` relocations, `0` FP/SIMD, `0` LL/SC, inline `dc civac + dsb sy` only, `0 B` overlap with FXCore high cave (`0x408D4000..0x408FFFFF`).
- **Unicorn & Real-RTOS QEMU (`Z50II-QEMU`)**:
  - Unicorn `8/8` input/dial/persistence tests PASS (covering Photo & Video contexts and both Main/Sub command dials) + full baseline regression.
  - QEMU full power-off + same-`nand.img` cold reboot verified **8/8 settings preserved** (including Bird AF Model runtime restore), LCD & EVF Row 3 yellow focus verified visually, still JPG + 14-bit HE NEF decode PASS, C15 `15+3` (`18` unique 14-bit HE NEF / `0` JPG) timing & pixel decode PASS.

## [v3.9.2] — 2026-12-27

### Highlights / 核心更新

- **Boot Auto-B6 & 4-Slot Bird Hot-Swap Cycle (`src/hotswap/`)**:
  - Updated `AE-L/AF-L + ISO` 4-slot cycle to **`E5:5 → V0:? → V2:2 → B6:V2`** with instant HUD auto-clear on key release.
  - Added 8-tick debounced **Boot Auto-B6** to automatically launch Core 2 Slot 36 (`576×384` live fusion, `BIRD_V4L_576_V1.BIN`) in Bird AF mode with one-shot graceful fallback when SD files are absent.
- **Core 2 Slot 37 `BIRDNP_V2` Bird ROI Verifier with Sliced Stem & UI Yield (`src/hotswap/`)**:
  - Added pure-integer ARM64 NV12 cropper, Stem v2, 2×2 bridge, Head v2, and 3-way LUT DSNT on Core 2 Slot 37 (`BIRDNP_V2.BIN`) with strict `c2_owner` frame-serial mutex against Slot 36 and 3-level independent fallback (`Level 3 → Level 2 → Level 1`).
  - **Anti-stutter scheduling (`v3.9.2`)**: sliced Stem v2 across `6 + 12 + 8` ticks (`S0` 8 rows/tick, `S1` 2 rows/tick, `S2` 8 channels/tick), added **`150 ms` trigger cooldown** and **`300 ms` key/dial UI quiet window** so AF-area switching and model hot-swap remain responsive.
- **5 Hardware-Verified Bird AF Servo & Spatial Hooks (`src/af_step1/`)**:
  - Ported Z50II C1.03 anchors (Bird-mode whitelisted `[0xA0393CC00+0x90]+0x138 == 5`, 100% bypass in People/Auto/Animal/Vehicle modes):
    - **Hook #4** (`0x40E10BFC`): Static aperture-linked deadband (`5.0×F μm`) to suppress perched-bird micro-hunting.
    - **Hook #5** (`0x40E00724`): Subject/AF mode tap.
    - **Hook #7** (`0x40E21E2C`): `R19` 3×3 spatial depth consistency voting on `29×17` Grid A.
    - **Hook #8** (`0x40E00D50`): `R19` occlusion coasting.
    - **Hook #16** (`0x40E18684`): `S1-W` eye-distance multi-cell fusion with **Study 2.2 `Shadow-S1+G` guards** (`st >= 2` forced fallback to stock `T_raw`, `st == 1` down-weighting, zero temporal lag, compact `HEAD_SUBBOX` center protection) and shared read-only telemetry slot (`0x0A0340C070`).
- **E7AT v5-Grade Read-Only EXIF Blackbox & Decoder (`tools/decode_v39_exif_e7at.py`)**:
  - Upgraded `AFInfo2[12..59]` (48 B) telemetry to record `t_cell_eye`, `t_cell_win`, `t_raw_spatial`, `st_cell_eye`, `ipu_subbox_src`, Hook #16 hit status, and Slot 37 refine/veto stats alongside `v3.7` fields.
  - Added `tools/decode_v39_exif_e7at.py` supporting both `v3.7` and `v3.9 E7AT` `.JPG`/`.NEF` decoding, `ShotInfo 0806` AF-area decryption, grouped `P05/P50/P95` statistics, and CSV export.

### Verification Summary / 验证摘要

- **Static & Binary Audit**: `0` `.data/.bss/.got`, `0` relocations, `0` FP/SIMD, `0` LL/SC; both payloads fit within a single `64 KiB` NOR erase sector (`0x401B0000..0x401C0000`), incremental code delta `11/20` NOR units; SAPLUGIN v6 `707/707` CRC32 PASS & exact stock `revert_sim`.
- **Unicorn ARM64 E2E**: **`97/97 PASS`** (including `BN11` bit-exact sliced Stem equivalence, cooldown/UI yield, AF hooks, PDAF gates, and `Hook #16 → AFInfo2 → decode_v39_exif_e7at.py` round-trip).
- **Real-RTOS QEMU (`Z50II-QEMU`)**: Verified cold boot, LCD↔EVF switch, native menus, still JPG + 14-bit HE NEF capture, and C15 `15+3` (`18` 14-bit HE NEF / `0` JPG) with independent pixel decode.

> **Compliance Note**: This public repository contains **source code, telemetry tools, and documentation only** — zero Nikon firmware images (`.bi`), zero third-party `.BIN` model weights, and zero weight-embedded `.zplugin` packages.
