# Nikon Z50II C1.03 v4.3.0 Clean-Room Release Notes

This release publishes the clean-room source code, icon assets, verification scripts, and SD card model replication guide for **v4.3.0** targeting **Nikon Z50II firmware C1.03** (`eg2295_0103d0.bi`, 80,017,781 B, SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`).

## Legal and clean-room scope

This release distributes **only original source code, build scripts, icon PNG assets, and documentation**.
It contains **0 B** of Nikon stock firmware (`.bi`), **0 B** of third-party neural network weights (`.BIN`), **0 B** of ELF#2 payloads, and **no** prebuilt monolithic `COMBO-v4.3.0-Full.zplugin`.

Why no prebuilt `CleanRoom-v4.3.0.zplugin` is attached yet. The `v4.3-A` adapter patches 4 addresses inside the `COMBO-v4.2.0-Full` `hotswap.bin` layout (`0x401B3060`, `0x401B5C68`, `0x401B5F84`, `0x40F871E0`). Those 4 pre-images differ from `CleanRoom-v4.2.0.zplugin`, so replaying `v4.3.0` onto `CleanRoom-v4.2.0` fails pre-image checks. Users who want a flashable image must keep stock firmware and third-party model weights locally and build from clean-room sources.

## Changes in v4.3.0

### Bird AF model switching and i-Menu (`v4.3-A`)

- Cold boot now restores `Word4` model slot `3` (`V2联合`) only after volume `A:` is mounted. When `A:` is not ready, the hook retries on later ticks without marking `restored`.
- `bird_hs_poll_c()` returns deferred, success, or terminal failure. Terminal SD or CRC failures still acknowledge the request and leave `Word4` unchanged without retrying or rewriting saved state.
- `z502_bird_model_set()` accepts valid model indices before `HS_STATE_VA` initialization. The periodic hook calls `HS_ENSURE()` before consuming the mailbox request.
- Real-device SD fix in `src/v43_a/bird_sd.inc`. Removed the extra 1-byte `HS_SD_READ` probe past EOF (`1,543,726 B`) that returned non-zero on real FileService and triggered `ER` / `SD失败,保留当前模型`.
- Replaced the 1,508-call 1 KB two-pass pre-read with a 64 B header check followed by single-pass `24 x 64 KB` (`0x10000`) streaming directly into `HS_BODY_VA` (`0x0A0124C0B0`). Mid-stream read errors or body CRC mismatches fall back to ROM `HS_STOCK_BODY_VA` and stop alias scanning.
- Adapter size dropped by 216 B to `5,664 B` (`[0x401E2000, 0x401E3620)`). `imenu.bin` is `6,496 B` (`[0x401E0000, 0x401E1960)`). Overlap with `v4.3-B`, `v4.3-C`, and `icon_patch` is `0 B`.
- Verified `v43_hotkey_detour` passes `w20` strictly in `0..3` (`3 -> 0 -> 1 -> 2 -> 3`), matching `bird_paths[]` and `imenu_catalog.h` (`0=V0/V5.1`, `1=E75/V4_CAL`, `2=V2/RADAR1`, `3=V2联合`).

### Video N-Log EVF View Assist fix (`v4.3-B`)

- Fixed N-Log View Assist color handling across LCD and EVF using live DRAM state truth tables captured on real Z50II hardware.
- Reverted 2 shared hooks (`0x402D9450`, `0x402D9638`), added 2 branch hooks (`0x402D94F4`, `0x402D974C`), and updated 2 dirty hooks (`0x402D5A90`, `0x402DD130`) inside cave `0x401D5000..0x401D5810` (`2,064 B`).
- Switching from video N-Log with EVF View Assist back to Photo M mode no longer leaves false-color LUT output on LCD or EVF.

### No Standby toggle (`v4.3-C`, W4-D B1-a)

- Added Photo i-Menu tile `R3[4]` (`不进入待机` / `No Standby`) backed by `492 B` pure code in `0x401CF000..0x401CF1EC`.
- Hooks `0x40D61B14` (`bl 0x401CF000`) and `0x4038C794` (`bl 0x401CF048`) to override `c3` standby timer to `No limit` when enabled.
- Persists state in `Word4` bit 11 (`0x00000800`) with CRC-8 protection. All `Word4` bitfields remain mutually disjoint.

### Custom R3[4] icon (`icon_patch`)

- Added the 9th 64x38 grayscale icon `0x7028` (crossed crescent moon) and control `0x2559` on LCD (`0x401DC000`) and EVF (`0x401DD000`).
- Photo i-Menu `R3[3]` (`镜头信息显示`) and `R3[4]` (`不进入待机`) no longer share icon `0x7023`. Video `R3[4]` keeps control `0x2558`.

## Verification status

| Check | Scope | Result |
| --- | --- | --- |
| Real device (first build) | N-Log EVF, Photo M no false color, R3[4] No Standby toggle, i-Menu icons | PASS |
| Real device (re-test pending) | Combo hotkey and i-Menu bird switching after `bird_sd.inc` EOF and 64 KB streaming fix | Pending hardware re-test |
| Unicorn (`test_v430_bird_unicorn.py`) | 7 cases including non-zero EOF read stub, 64 B probe plus single-pass 24x64 KB stream, `touched` ROM fallback, hotkey `3->0->1->2->3`, cold-boot `Word4=3`, uninitialized `HS_STATE_VA` | PASS (7/7) |
| Offline replay (`verify_v430_combo.py`) | ZPLUGIN v6 772/772 records, 30 expected regions (31,352 B), 0 unintended `v4.2.0` edits | PASS |
| WSL QEMU smoke (`qemu_v430_smoke.py`) | LiveView, Photo i-Menu 5 custom icons, R3[0] and R3[4] focus and toggle, `NACK=0`, `UNMODELLED=0` | PASS |

## SD card model names, locations, checksums, and sources

Place these 5 files in the **root directory of your SD card** (`A:\` in camera). This repository does **not** redistribute any `.BIN` weights.

| SD root filename | UI label (`imenu_catalog.h`) | Slot / index | Size (B) | Body CRC-32 (`w5`) | Header `w8` | File SHA-256 | Exact upstream source |
| --- | --- | --- | ---: | --- | ---: | --- | --- |
| `PCNNP744_V0.BIN` | `V5.1` / `V0 (V5.1)` | Hot-swap target `0` | 1,543,790 | `0x73091afe` | `0` | `47635a40df11edc9f81182e1889db912e755a3c6d0c563a94cdc532d699ae04a` | [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) `optimized_models/ipu/PCNNP744_V5_1.BIN` (same body, upstream `w8=6`, repacked header `w8=0`) |
| `PCNNP744_E75_PREVIEW.BIN` | `V4_CAL` / `E75 (V4_CAL)` | Hot-swap target `1` | 1,543,790 | `0x36aa22e8` | `8` | `863cd0b37ec20209e4292b81603419ad1684e196b99bd09512488af3958bd582` | Derived from [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) `optimized_models/ipu/PCNNP744_V4.BIN` using `measurement/head_bias.py` with anchor offsets `[+0.75, +0.25, +0.25, 0.0, 0.0]`, header `w8=8` |
| `PCNNP744_V2.BIN` | `RADAR1` / `V2 (RADAR1, SD卡)` | Hot-swap target `2` | 1,543,790 | `0x8c00d73f` | `2` | `406b9825eb460a4e5fc6f6415d1cb0e6b1259dd30c6ea109805acba5b52282bc` | [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) `optimized_models/ipu/PCNNP744_RADAR1.BIN` (same body, upstream `w8=6`, repacked header `w8=2`) |
| `BIRD_V4L_576_V1.BIN` | `V2联合` (Core 2 Slot 36) | Slot 36 (576x384 fusion) | 1,150,528 | `0xdef5fa52` (`BC2U`) | n/a | `692b5f40e7d01e2cd87a3fc267f2896d56e1cd66eab8fc87a026614f3e45792e` | [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) `optimized_models/core2_hd/BIRD_V4L_576_V1.BIN` (exact byte match) |
| `BIRDNP_V2.BIN` | `V2联合` (Core 2 Slot 37) | Slot 37 (ROI verifier) | 1,116,992 | `0x70689b58` (`Z8M1`) | `0` | `144873ec35165a36bc5de12ea01fd09d07e8560ca05c0e04c5da07ccdd15c52c` | [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) `optimized_models/neupro_s/BIRDNP_V2.BIN` (exact byte match) |

Note on `Z8M1` header repacking. `bird_sd.inc` verifies `words[0]==0x314D385A` (`Z8M1`), `words[1]==1`, `words[2]==0`, `words[4]==1,543,726`, `words[6]==0`, `words[7]==0xB0`, header CRC-32 `words[15]==~crc32(hdr[:0x3C])`, variant `words[8]`, and body CRC-32 `words[5]==~crc32(body)`. When repacking `PCNNP744_V5_1.BIN` as `PCNNP744_V0.BIN` or `PCNNP744_RADAR1.BIN` as `PCNNP744_V2.BIN`, update `words[8]` (`0` or `2`) and recompute `words[15]`.

## Model characteristics and when to use each slot

Metrics below are from [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) `README.zh-CN.md`.

| Scenario | Recommended slot | SD file(s) | Key characteristics |
| --- | --- | --- | --- |
| Daily mixed birding, front-facing, tucked-neck, dark plumage (crows, doves) | `V4_CAL` (slot `1`) | `PCNNP744_E75_PREVIEW.BIN` | Eye-recall calibrated from `PCNNP744_V4.BIN` (`[+0.75, +0.25, +0.25, 0.0, 0.0]`). Base `V4` leads total Eye AP30 (`0.5934`), front-facing (`44.0%`), tucked-neck (`59.1%`), dark plumage (`79.7%`), and non-bird clean rate (`91.0%`, `92.5%` with `BIRDNP`). |
| Dense forest, twigs, reeds, high false-positive risk | `V5.1` (slot `0`) | `PCNNP744_V0.BIN` | Hard-negative reinforced IPU0 detector (`384x256` FP16). Neg800 clean rate `94.9%` idle and `89.4%` during AF-ON, field recall `2,510/2,963`. |
| Distant tiny birds, sky or open-water search lock-on | `RADAR1` (slot `2`) | `PCNNP744_V2.BIN` | BA2-safe surgical calibration of `PCNNP744_TRUNK1.BIN` (`9,749` frames, `0` unsafe FP16 overflow). Small-bird Top-1 `235/355`, tiny-bird (`12-32 px`) Top-1 `50/103`, twig single-eye false positives `0`. |
| Distant birds needing high-res verification and twig filtering | `V2联合` (slot `3`) | `BIRD_V4L_576_V1.BIN` + `BIRDNP_V2.BIN` | Core 2 Slot 36 (`576x384` `BC2U`, `27.6 ms` / `22.9 FPS`) for high-res crop verification plus Slot 37 (`96x96` INT16 NeuPro-S, `pcs<=16`, `0` wrap) for sub-pixel eye localization and twig rejection. |

## Included clean-room files

- `src/v43_a/`. Bird AF V2, i-Menu, and `bird_sd.inc` real-device EOF and 64 KB streaming fix.
- `src/v43_b/`. Video N-Log EVF View Assist fix, build script, and Unicorn tests.
- `src/v43_c/`. W4-D B1-a No Standby toggle, build script, glyph validator, and Unicorn tests.
- `src/icon_patch/`. 9 custom 64x38 grayscale icons (`*.png`) and generator scripts (`gen_icons_v430.py`, `build_imenu_v430_icon.py`).
- `SHA256SUMS.txt`. SHA-256 manifest for every staged file.

## Safety and flashing reminder

- Always run `ZFlashCli revert` (or **Revert / Remove** in `ZFlashKit`) to return to `state=empty` before installing any `.zplugin`.
- Never stack `.zplugin` packages.
- License is **AGPL-3.0-or-later**. No warranty is provided.
