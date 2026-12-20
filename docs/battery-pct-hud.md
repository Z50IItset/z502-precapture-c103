<p align="right"><b>English</b> | <a href="battery-pct-hud.zh-CN.md">简体中文</a></p>

# Nikon Z50II C1.03: All-Profile Smooth Battery Percentage HUD (`v18`) — Experimental

Technical notes behind the `v18` battery percentage HUD patch (included in both the standalone `v18` `.zplugin` and the sealed `V1.1 + v18` combo `.zplugin`). All addresses refer to **Nikon Z50II stock firmware C1.03** (`eg2295_0103d0.bi`).

> [!NOTE]
> Because stock Z50II C1.03 exposes raw terminal voltage (`F3EC`) rather than a hardware Coulomb counter, percentage accuracy is inherently limited. Treat `v18` as an **experimental / best-effort reference**. See [Accuracy Limitations & Improvement Ideas](#accuracy-limitations--improvement-ideas-contributions-welcome) below.

---

## Design Overview

Instead of adding an extra overlay element that risks colliding with remaining-shots (`[ 8.8k ]`) or video remaining-time (`[43m41s]`) fields, `v18` converts the stock battery icon (`item[2]`) in-place into a text control across the four active display view handlers (`0x15..0x18`), leaving all other HUD widgets untouched (`1,474 B` total modified across `9` NOR units: `[26, 65, 66, 911, 913, 914, 916, 917, 1182]`).

- **Cave location:** `0x401a0000..0x401a0e15` (`v15` core `0x401a0000..0x401a0347` + 22-byte LUT at `0x401a0e00`, built reproducibly by `tools/build_battery_v18.py`; `v19` refinement in `tools/build_battery_v19.py`).
- **Combo compatibility:** zero bytes shared with `V1.1` (`0x401ac000..0x401ae000`) or `v3.2` Hot-Swap (`0x401b0000..0x401b0f80`).

> [!TIP]
> **`v19` Refinement (`tools/build_battery_v19.py`, used in `v3.2`):** raises the `0%` floor to `6500 mV` (`[6500, 6860, 7080, 7170, 7250, 7330, 7420, 7550, 7720, 7910, 8150]` mV), slows EMA tracking (`asr #8` + 16-frame drop hysteresis) during recording/burst voltage sag, and allows smooth `+1%` rebound every 20 frames when `filt_pct - disp_pct >= 3`.

---

## View Handlers, Pack Records, and `TEXT_INIT` Slots

### 1. Hooked View Handlers (`item[2]` Draw Sites)

Each of the four main shooting/playback battery view handlers draws `item[2]` via `bl 0x4041f6c4(view, 2, icon_id, color)`. Those four `BL` instructions are redirected to `0x401a0000` with `w0` (`view_id`) preserved:

| View ID | Handler VA | View Ctx | Item Array Base | Pack Record | Replaced `BL 0x4041f6c4` |
|---|---|---|---|---|---|
| `0x15` | `0x4042409c` | `0xa028355d0` | `0xa02837b08` | `0x1f4a` (`0x4391bcf4`) | `0x404241b0` |
| `0x16` | `0x40424294` | `0xa028355e0` | `0xa02837c98` | `0x1f4d` (`0x4391be48`) | `0x404243a8` |
| `0x17` | `0x40424498` | `0xa028355f0` | `0xa02837e28` | `0x1f4d` (`0x4391be48`) | `0x40424594` |
| `0x18` | `0x4042469c` | `0xa02835600` | `0xa02837fb8` | `0x1f56` (`0x4391bf9c`) | `0x40424740` |

### 2. Pack Record Conversion (`kind 4 -> kind 2`) & `RWData` Slot Binding

Pack records `0x1f4a`, `0x1f4d`, and `0x1f56` are modified using the stock `kind=2` text record layout (`0x1f42` template):

- `+0x04`: `kind` changed from `4` (icon) to `2` (text), `+0x3e`: `0x20 -> 0`.
- `+0x18` (`sel0`, LCD rect): `(1134, 914, 1226, 954)` (92×40 box matching the stock battery icon; no overlap with ISO `x <= 956` or remaining shots `x <= 1083`).
- `+0x20` (`sel1`, EVF rect): `(802, 1114, 894, 1154)` (`0x1f4a` / `0x1f56`) and `(802, 966, 894, 1006)` (`0x1f4d`).
- Initializer table entries (`RWData` `item[2]+0x1C` at `0xa02837bc4`, `0xa02837d54`, `0xa02837ee4`, `0xa02838074`) are bound to unused stock `TEXT_INIT` slot **`0xC0`**.

Stock `TEXT_INIT` (`0x403f7300..0x403f7434`) initializes `0xA034015F8 + slot * 0x18` (`max stock item+0x1C` is `94`), leaving **`0xC0`** (`0xa0340bf28`, 51 B) and **`0xC1`** (`0xa0340bf5b`, 51 B) completely unused:
- **`0xC0`** holds the rendered `"XX%"` / `"---%"` string.
- **`0xC1`** holds a 24-byte filter state struct (`+0x00 v_filt_q8`, `+0x04 disp_pct`, `+0x08 drop_streak`, `+0x0C rise_streak`, `+0x10 init_flag`, `+0x14 0`). If the buffer pointer in `0xC1` is ever null, the payload safely degrades to displaying raw LUT percentage without dereferencing null.

---

## EN-EL25a LUT, Smoothing Filter, and Status Colors

1. **Voltage Source & LUT (`0x401a0e00`):** reads battery millivolts (`v_raw`) via `F3EC` (invalid `0` or `> 9999` renders `"---%"`). Piecewise-linear 11-point LUT calibrated around **EN-EL25a** discharge measurements (`0%..100%` in `10%` steps):
   `[6020, 6800, 7080, 7160, 7230, 7300, 7360, 7530, 7710, 7900, 8150]` mV.
2. **EMA & Monotonic Hysteresis:**
   - Filters millivolts in Q8 fixed-point: `v_filt_q8 += ((v_raw << 8) - v_filt_q8) >> 5`.
   - Converts smoothed voltage through the LUT (`filt_pct`) while enforcing a monotonic ratchet so brief shutter/burst voltage drops do not bounce back upward:
     - **Step down (`-1%`):** requires **`6` consecutive frames** where `filt_pct < disp_pct` (or direct tracking when critical low `v_raw < 6500 mV`).
     - **Step up:** blocked during normal discharge; unlocks only when `filt_pct - disp_pct >= 8` is sustained for **`32` consecutive frames** (USB charging / battery swap recovery).
3. **Color Attribute Selection & Draw Call:**
   - Normal (`0x3a`), highlight (`0x1b` when `[0xA034145D9] == 2`), charging (`0x35` when `[0xA03413BB8+0x183] == 1`), critical low battery (`0x3e` red when `v_raw < 6500 mV`).
   - Calls stock text emitter `0x4042B620(0xC, view_id, 2, formatted_buf, attr)` while preserving `x19..x28` and `SP`.

---

## `v18` EVF Visibility Fix (`0xA02834440 -> 0xA02834444`)

During bring-up (`v17`), views `0x15..0x18` appeared normally on the rear LCD while the EVF battery position stayed blank. Disassembly of the EVF display-list attachment loop (`0x4041c4f0..0x4041c608`) traced the cause to an 8-byte composite-container view list at `0xA02834440`:

`[0x15, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x2a, 0x55]`

Any view ID in that list skipped attaching `item[2].widget` to `EVF_ROOT` (`0x403ff880`) because stock assumed `item[0]` (`kind=13` container) would render it as a child. Shifting all four firmware references of `0xA02834440` (length `8`) to `0xA02834444` (`[0x19, 0x1a, 0x2a, 0x55]`, length `4`) at `0x4041c3b4`, `0x4041f094`, `0x4042b464`, and `0x4042c3a4` enabled `EVF_ROOT` attachment cleanly across **both Photo EVF and Video EVF**, verified live across all four display profiles.

---

## Accuracy Limitations & Improvement Ideas (Contributions Welcome!)

Disassembly of C1.03 `BatteryCheckService` (`0x40E875E4`, `0x40E872BC`, `0x40E8516C`) shows that the Z50II itself decides battery bars purely by comparing `F3EC` terminal voltage against threshold tables (`[0xA03CAF150]+0x40..`) — there is no built-in fuel-gauge percentage register exposed there. Consequently:

- **Why accuracy is rough right now:**
  1. **Load-dependent voltage sag (`I × R_int`):** Under continuous load (4K60, C30 RAW burst, IBIS/VR), terminal voltage drops `~100–350 mV` relative to standby/playback open-circuit voltage (`OCV`). Because the monotonic ratchet suppresses step-up unless `≥ +8%` persists for 32 frames, a transient heavy load can lock the displayed percentage slightly low until significant recovery occurs.
  2. **Upper-region extrapolation (`70%–100%`):** Empirical 4K60 discharge capture (`7359 mV` down to `6018 mV` auto-shutdown, with `6452 mV` at red-empty) grounded the `0%..60%` breakpoints, whereas `> 7360 mV` points (`7530, 7710, 7900, 8150 mV`) had to be extrapolated rather than calibrated from a full continuous `100% -> 0%` trace.
  3. **Temperature, cell aging, and chemistry:** Cold weather raises internal resistance `R_int`, and `EN-EL25` vs `EN-EL25a` vs third-party cells have distinct discharge plateaus.

- **Promising ways contributors could make it much more accurate:**
  1. **Full continuous `100% -> 0%` multi-load discharge trace:** log `F3EC` from full charge (`~8.35 V` rest / initial load) down to shutdown under both standby and 4K60 recording, building the LUT against true elapsed capacity (`mAh` / time %) rather than discrete bar boundaries.
  2. **Runtime load-compensated OCV (`V_ocv ≈ V_raw + ΔV(state)`):** sample existing firmware state bytes (e.g., idle LCD/EVF vs active video recording `0xA03413BB8+0x2a2` / `0xA034145F9` vs HSFC burst) to add calibrated `ΔV(state)` compensation before applying the LUT.
  3. **Audit SubCPU / `Battery Info` telemetry:** inspect `0xA03CAF150`, `0xA03CAF260`, and neighboring `F3xx` / SubCPU packet fields to see whether pack thermistor temperature or cell ID (`EN-EL25` vs `EN-EL25a` vs third-party) is available for two-curve / thermal compensation.
  4. **Hybrid boot-OCV + load-weighted time integration:** combine boot-time unloaded `OCV` initialization with smooth complementary correction in the flat `7.1–7.4 V` Li-ion mid-plateau.
