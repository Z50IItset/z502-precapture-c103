# Changelog

All notable changes to **z502-precapture-c103** are documented in this file.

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
