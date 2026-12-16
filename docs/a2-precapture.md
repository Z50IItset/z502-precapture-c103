<p align="right"><b>English</b> | <a href="a2-precapture.zh-CN.md">简体中文</a></p>

# Nikon Z50II C1.03: Table-Free 5-Hook A2 C15/C30 14-bit RAW Pre-Capture (`V1.1`)

Technical notes behind the C15 (`15 fps`) and C30 (`30 fps`) RAW pre-capture patch in `z502-precapture-c103` (`V1.1`, included in the live-verified combo package). All addresses are EXPEED virtual addresses in **stock Nikon Z50II firmware C1.03** (`eg2295_0103d0.bi`, image base `0x40160000`).

---

## Architecture Comparison: Table-Free A2 vs Dynamic Ring-Table Hooks

Early research (as well as RAM-resident `.wlm` modules such as `zf-burst` on the Zf) maintained a private DRAM frame table (`0x38000 B`), background writer state machines, manual `DB_ADD` / `DB_CANCEL` / `DB_REMAIN` management, and custom `.NEF` header builders.

Instead, **Table-Free A2** (inspired by `RdWing/z63patch`) reuses the Z50II's own C1.03 HSFC encoding ring (`Pool 0x3E`, `0x41019104`) and stock DCF/NEF assembly pipeline via five surgical lifecycle hooks and zero static data (`1,752 B` total payload, `.data = 0`, `.bss = 0`, `.got = 0`, `-ffixed-x18`):

- **Standalone cave:** `0x401a0000` (`5` NOR units: `[26, 230, 231, 245, 246]`)
- **Combo cave (`V1.1 + v18`):** `0x401ac000..0x401ae000` (`5` A2 NOR units + `v18` units = `13` units total; `0 B` byte overlap with `v18`'s `0x401a0000..0x401a0e15`)

---

## Mode Gating (`HSFC_MODE`)

In C1.03, firmware writes the active High-Speed Frame Capture selector to global `HSFC_MODE` (`0x0a03ce7a48`), accepting modes `3..6` (`sub #3; cmp #3; b.hi` at `0x40f62c1c` and `0x40f63594`):

| `HSFC_MODE` value | Camera Mode | `V1.1` Action |
|---|---|---|
| `6` | **C15** (`15 fps`) | **Active** (RAW pre-capture enabled) |
| `3` | **C30** (`30 fps`) | **Active** (RAW pre-capture enabled) |
| `4` | C120 | **Passthrough** (stock JPEG) |
| `5` | C60 | **Passthrough** (stock JPEG) |
| `0` / other | Single, CL, CH, H+, Video | **Passthrough** (100% stock) |

If `gate_ok()` returns `0`, all five wrappers execute unmodified stock control flow and make zero writes to descriptors or MakerNote metadata.

---

## Five-Role Hook Lifecycle (`12` Firmware Hook Sites)

The builder (`tools/build_a2.py`) checks every hooked word and surrounding guard instructions in [`config/c103-a2-five-role-map.json`](../config/c103-a2-five-role-map.json) before relocating and encoding `±128 MiB` AArch64 branches (combo max `|delta| = 14,369,688 B`).

| Role | Hook Sites (VA) | Link? | Wrapper (`V1.1` combo) | Stock Target | Behavior When Gated (`C15` / `C30`) |
|---|---|---|---|---|---|
| **`mark`** (`×7`) | `0x40f510c4`, `0x40f514b4`, `0x40f5698c`, `0x40f56ae0`, `0x40f5733c`, `0x40f57480`, `0x40f60398` | `BL` | `a2_mark` (`0x401ac000`) | `0x40f516d0` | Checks `M+0 == 3 && M+0x28c == 3`; temporarily swaps `M+0 = 1` across `0x40f516d0` so the request marks TicoRAW retention, then restores `M+0 = 3`. |
| **`keep`** (`×1`) | `0x40e74760` | `BL` | `a2_keep` (`0x401ac070`) | `0x4101f3e0` | Reads `E = [R+0x540]` (TicoRAW granule handle); stashes `E` onto caller stack (`orig_sp` scratch slot) and **skips** `0x4101f3e0` early ring-free when `E != 0`. |
| **`re_store`** (`×1`) | `0x40e7476c` | `BL` | `a2_restore` (`0x401ac0e8`) | `0x40c7cbf8` | Executes stock timestamp capture (`0x40c7cbf8`, `CNTPCT_EL0`) first; restores stashed `E` back to `[R+0x540]` only if `[R+0x540] == 0`. |
| **`fill0` / `fill1`** (`×2`) | `0x40e7ca40` (after `0x40e7ca3c`), `0x40e7cf5c` (after `0x40e7cf58`) | **`B`** (post-call) | `a2_fill0` (`0x401ac1d0`), `a2_fill1` (`0x401ac264`) | `0x40e7ca98` (call before hook) | Replays displaced `mov w21, w0` / `mov w22, w0`, runs `fill` (RAW + preview + `0xC7D5` setup), and exits via direct **`B`** to continuation (`0x40e7ca44` / `0x40e7cf60`) rather than `ret`. |
| **`release`** (`×1`) | `0x40e6fd14` | `BL` | `a2_release` (`0x401ac15c`) | `0x4101f3e0` | Forwards to stock `0x4101f3e0 -> 0x410185c8` teardown (releasing `R+0x470`, `R+0x540`, `R+0x4a0` once cleanly, even on half-press cancel). |

> [!IMPORTANT]
> Why `fill0` / `fill1` must exit via **`B`**, not `ret`: the two post-call hooks sit immediately after `bl 0x40e7ca98`, so `x30` still holds `0x40e7ca40` / `0x40e7cf5c` when entering the thunk. Exiting via `ret` would branch back into the hook infinitely (observed as a watchdog reset during early Phase C-2 bring-up). Unconditional direct branches (`B 0x40e7ca44` / `B 0x40e7cf60`) after `THUNK_LEAVE` fix this permanently. Also, `a2_fill1` uses stack offset `0xa0` so `w22` restore never collides with the thunk's `x30` slot at `0x98`.

---

## Inside `fill`: RAW Stream, Preview Slots, and `0xC7D5` Compatibility

When gated (`HSFC_MODE` in `{3, 6}`), `M+0x2f4 != 1` (`0`/`other` photo write selector), and `S+0x58..+0x77` is currently zero:

1. **CBR RAW Size & Stream Descriptor (`S+0x58..0x77`):**
   Reads packed frame dimensions from `E+0x38` and computes a `3.0 bpp` High Efficiency TicoRAW aligned stream length:
   $$\text{len} = \left\lfloor \frac{30 \times w \times h}{80} \right\rfloor \mathbin{\&} \sim 511$$
   For `5568×3712`, this produces `0x764400` (`7,750,656 B`); in real C15/C30 `5600×3728` `.NEF` files, SubIFD1 RAW encodes as `7,828,480 B` (`Compression = 34713`, `BitsPerSample = 14`). Inspected DNG conversion (`DSC_9179.NEF` -> DNG) spans `868..16383` with black level `1008`, white level `15892`, and `15,394` contiguous levels.

2. **Preview Slots (`S+0x100`, `S+0x120`, `S+0x140` via `pv_one`):**
   For each candidate preview descriptor slot, `pv_one` verifies:
   - Destination 4-qword block (`yd-8`, `yd`, `yd+8`, `yd+0x10`) is currently empty (zero).
   - Source stream type `u32` equals `1u` (`PV_TYPE`; earlier `0x01000000u` caused `subIFD0`/`subIFD2` to emit empty zero-length previews).
   - `1 <= len <= cap`.
   When valid, the descriptor is copied so stock NEF assembly writes full-resolution (`subIFD0`, ~2.5–5.2 MB) and medium (`subIFD2`, ~247–433 KB) JPEG previews, enabling normal playback and zoom on the camera LCD/EVF. (`subIFD3` remains `0×0`, which is unused by ACR.)

3. **Adobe Camera Raw `0xC7D5` MakerNote Fix (`M+0x2a4` & `M+0x278`):**
   Diagnostic binary bisection between stock NEF and early C15 captures showed ACR requires valid `0xC7D5` tags `0x000b` (CropArea / sensor window) and `0x000d` (NEFCompression) with valid CRC-16. Rather than modifying NOR unit 110 or hand-rolling CRC-16, `fill` sets two scalar state fields inside `M`:
   - `M+0x2a4 = 2` -> instructs stock `0x406ef9d0` to write `0xC7D5 tag 0x000d = 13` (Nikon HE) + CRC-16.
   - `M+0x278 = 0x0e8815d000080010` -> instructs stock `0x406ef82c` to write `0xC7D5 tag 0x000b = (16, 8, 5568, 3712)` + CRC-16.
   With those two fields set, ACR imports `.NEF` captures directly without external DNG conversion or EXIF fixups.

---

## Experimental Offline `V1.2` Extension (`src/a2/` — Not Hardware Tested)

The current `src/a2/logic.c` and `src/a2/payload.S` sources also include an experimental `a2_pre_count` hook (`0x40f672cc`, plus 3 UI string table entries in offline tests) that maps `d3` presets `{0.5s, 1.0s, Max}` to:
- **C15**: `{15, 15, 45}` frames (`3.0 s` on `Max`)
- **C30**: `{15, 30, 60}` frames (`2.0 s` on `Max`)

This `V1.2` extension passes `32/32` Unicorn checks offline, but has **not** been tested on a real Z50II camera (note Pool `0x3E` theoretical capacity constraints in C30). Treat `V1.2` as offline-only until hardware testing is explicitly completed.
