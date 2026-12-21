<p align="right"><b>English</b> | <a href="af-singlepoint-dyn-models.zh-CN.md">简体中文</a></p>

# Nikon Z50II C1.03: Single-Point AF Subject Detection, Dynamic-Area AF (S/M/L) & EXPEED 7 Model Upgrades

Technical notes for the AF enhancements ported to **Nikon Z50II firmware C1.03** (`eg2295_0103d0.bi`, image base `0x40160000`) and built locally via [`tools/build_af_combo.py`](../tools/build_af_combo.py).

> **Clean-room source policy:** This repository ships only original `AGPL-3.0-or-later` source, compatibility maps, and tests. Provide your own local clone of `South-Bridge/z8-single-point-subject-detection` (`--z8-arena`) and `YCX81/expeed7-models` (`--e7-models`) when assembling `.zplugin` packages on your workstation.

---

## 1. Non-Overlapping Code Cave & Memory Layout

All four active features coexist inside stock zero-filled code caves and touch disjoint instruction/weight ranges:

| Feature | Cave / Region (`VA`) | Size | Touched 64 KiB NOR Units (combined) | Source / Origin |
|---|---|---:|---|---|
| **Battery HUD `v18`** | `0x401A0000..0x401A0E16` | `3,606 B` | 9 units | Clean-room C1.03 (`tools/build_battery_v18.py`) |
| **Pre-Capture `V1.1`** | `0x401AC000..0x401AE000` | `1,752 B` | 5 units | Clean-room C1.03 (`src/a2/`) |
| **Single-Point AF** | `0x401E4000..0x401E5DB0` | `7,600 B` | +12 units (with hooks) | Relocated from `South-Bridge/z8-single-point-subject-detection` (`GPL-3.0`) |
| **Dynamic-Area AF (S/M/L)** | `0x401E5DC0..0x401E5E50` | `144 B` | 0 extra units | Clean-room C1.03 (`src/af/dynappend.S`) + `D1..D6` + `S1` allowlist |
| **IPU Models (`740/744/754`)** | `0x422200B0..`, `0x423400B0..`, `0x425E00B0..` | `~4.05 MB` | +66 units | `YCX81/expeed7-models` (`PCNNP740`, `PCNNP744_V4/V3/V2`, `PCNNP754`) |

Total combined **5-in-1 (`V4`)** package: `91` physical 64 KiB NOR erase units, `359` SAPLUGIN v6 records, single-command `ZFlashCli revert` back to `state=empty`.

---

## 2. Single-Point AF Subject Detection + Dual-Box Coexistence (`S1` + `S2`)

Ported from **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** (`Z8 C3.11` -> `Z50II C1.03`) by remapping all 35 external branches, 35 64-bit `movz/movk` address constants, and 16 in-place AF mask/gate patches defined in [`config/c103-af-singlepoint-dyn-map.json`](../config/c103-af-singlepoint-dyn-map.json):

- **Verified Z50II C1.03 struct-offset deltas vs Z8 C3.11:**
  - Producer `x20` fields at offsets `>= 0x13c` are `-0x10` in Z50II (`0x13c -> 0x12c`, `0x148 -> 0x138`, `0x178 -> 0x168`, `0x1a0 -> 0x190`, `0x1a8 -> 0x198`).
  - `S1` producer shim (`0x40E0074C -> bl 0x401E4000`): `[x9, #0x9e0] -> #0xa58`, `[x9, #0x58] -> #0x60`, `sub x9, x21, #0x298 -> #0x270`.
  - `S2` dual-box stub (`0x4038934C -> b 0x401E5D50`): `R = 0x0A033681BC`, `[x23, #0x48] -> #0x4c`, `[x23, #0xa0/#0xa4] -> #0xac/#0xb0`.
- **On-camera behavior:** In `AF-C + Single-Point AF` with subject detection (`Bird / Animal / Airplane / People / Vehicle`), both the native single-point AF square and the white subject/eye box render simultaneously when the subject falls near the AF point.

---

## 3. Dynamic-Area AF (S / M / L) Subject Detection (`dynappend.S`)

Stock Z50II firmware handles **Dynamic-Area AF (S / M / L)** under shared mode code `2` (UI states `2 / 3 / 4` in primitive handler `0x40384388`) and blocks it at multiple gates. To enable subject detection **without destroying the native dynamic frame and assist points**:

1. **Gate widening (`D1`–`D6`):** widen publish masks (`0x40DB9904`, `0x40DB994C`, `0x40DB9D98`), AF-23 valid-type gate (`0x40EE38EC`: `0x305a -> 0x305e`), request gate (`0x40E38E6C`: `0x305a -> 0x305e`), and flags merge (`0x40EF7D58`: `#2 -> #6`) to admit mode `2`.
2. **`S1` producer shim allowlist (`0x401E4118..0x401E412C`):**
   - Upstream `arena_v35.bin` originally gated the `S1` producer strictly to `mode == 1` (single-point) or `mode == 12` (C1), rejecting `mode == 2`.
   - Patched at build time (`sub w11, w10, #1; cmp w11, #1; b.ls 0x401e412c; cmp w10, #0xc`) so `mode == 1`, `mode == 2`, and `mode == 12` all execute the ported producer path.
3. **Display-append stub (`src/af/dynappend.S` at `0x401E5DC0`, hooked at `0x40384490`):**
   - When detection count `R+0x324 == 0`: replays `ldr w8, [x20, #4]` and resumes unmodified stock execution at `0x40384494`.
   - When `R+0x324 > 0`: saves `R+0x14`, temporarily sets `R+0x14 = 5` (category needed for visible primitive types), invokes stock list builder `0x403845DC(R, count, 7, out)` to append kind `7` detection boxes, restores `R+0x14`, sets group kind `[x21] = 7` with subtype `1/2/3`, and jumps to `0x40384594`.
- **Verified real-camera granularity (`Z50II C1.03`):**
  - **Dynamic S & Dynamic M:** native dynamic AF box + assist points + **eye-level box** ✅
  - **Dynamic L:** native dynamic AF box + assist points + **coarse head/body box** (matching the upstream Z8 `v10` observation documented in `z8-single-point-subject-detection/docs/06-dynamic-area.md` §6; not an eye-level ROI).

---

## 4. Selective EXPEED 7 IPU Model Upgrades (`740` / `744` / `754`)

Instead of blindly replacing all 7 models, the `v2.0` release upgrades only the 3 dedicated IPU models below (validated 100% byte-identical stock headers against `YCX81/expeed7-models/e7_weights/ipu/`), leaving **People (`700`)**, **Vehicle (`750`)**, and **Auto-mode NeuPro-S (`QDATA_ANI` / `QDATA_VEH`)** completely stock:

- **Bird `PCNNP 744` (`0x42340000`, body `1,543,726 B`):** defaults to **`PCNNP744_V4.BIN`** (*Pose-Balanced* — strong frontal dual-eye, tucked-neck, and dark plumage performance with `11.1x` fewer non-bird false positives than stock).
  - Need maximum dense-foliage false-positive rejection (`PCNNP744_V3.BIN`) or maximum open-sky distant recall (`PCNNP744_V2.BIN`)? Rebuild with `tools/build_af_combo.py --bird v3` or `--bird v2` using a local clone of `YCX81/expeed7-models`.
- **Animal `PCNNP 740` (`0x42220000`, body `1,165,636 B`):** upgraded with `PCNNP740.BIN` (`+8.4 pp` clean mAP, `+15.5 pp` low-light, `9.2x` `<64px` small target recall).
- **Airplane `PCNNP 754` (`0x425E0000`, body `1,540,550 B`):** upgraded with `PCNNP754.BIN` (`+21.8 pp` low-light mAP, cockpit AP `0.513 -> 0.649`).

---

## 5. In-Camera Rebootless Tri-Profile Bird Hot-Swap (`v3.2`, `0x401B0000`)

Added in `v3.2` (`src/hotswap/` + `config/c103-hotswap-hooks.json`, `4,344 B` freestanding C + AArch64 payload at `0x401B0000`; automatically falls back to NOR `0x423400B0` if `PCNNP744_V0.BIN` is absent on SD):

- **3-file SD card root setup** (no weights are redistributed here—obtain from the upstream sources below in `Z8M1` format, and remove old `PCNNP744_V4.BIN` / `PCNNP744_V3.BIN` from SD root):
  - `PCNNP744_E75_PREVIEW.BIN` (`E7.5-preview`, `variant 8`, HUD `E5:5`) — source: **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** (related neural AF research: **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**)
  - `PCNNP744_V2.BIN` (`v2 Sky`, `variant 2`, HUD `V2:2`) — source: **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)** (YCX81 & RdWing)
  - `PCNNP744_V0.BIN` (stock C1.03, `variant 0`, HUD `V0:S`) — source: extracted locally from your own stock Z50II C1.03 firmware `eg2295_0103d0.bi` (`PCNNP 744`, `0x423400B0`)
- **Combo gesture (`AE-L/AF-L + ISO`):** while not half-pressing the shutter, holding **`AE-L/AF-L + ISO`** streams the next `Z8M1` `PCNNP744` body from SD root via `FILESRV` RPC (`0x402E2C60` / `0x402E2D60` / `0x402E2CC0`) directly into DRAM `0x0A0124C0B0` (`dc cvac` via `0x40D305FC`), guarded by a lock-free AF submit gate (`0x40C90E40`) and automatic rollback to NOR `0x423400B0` on read/CRC failure.
- **Cycle order & HUD feedback:** cold-start begins with `active = 2` so the **first press** loads **`E7.5-preview` (`E5:5`)**, cycling **`E5:5 → V2:2 → V0:S → E5:5`**. Releasing the combo automatically restores the `v19` battery `%` readout.
