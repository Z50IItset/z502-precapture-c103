# Notice

`z502-precapture-c103` — Nikon Z50II (C1.03) C15/C30 14-bit TicoRAW Pre-Capture (`V1.1`), All-Profile Smooth Battery Percentage HUD (`v18` / `v19`), and Source-Only AF Subject-Detection, Model Upgrade & Rebootless Hot-Swap Builder (`v2.0`–`v3.2`).

## License

Licensed under the **GNU Affero General Public License v3.0 or later** (`AGPL-3.0-or-later`, unmodified text in `LICENSE`).

Every `.c`, `.S`, `.ld`, and `.py` source file in this repository carries its copyright and `SPDX-License-Identifier: AGPL-3.0-or-later` notice, which must be preserved in all redistributions and derivative works along with full source disclosure (`src/`, `tools/`, `config/`, and `tests/`).

## Attribution, Acknowledgements & Upstream License Boundaries

Sincere thanks to the open-source authors and projects whose research and tools made this Z50II plugin possible. **All files stored in this repository are clean-room original code or pure compatibility descriptors; third-party binary arenas and neural network weights are NOT redistributed here and must be supplied locally by the user from their respective upstream repositories:**

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** (`AGPL-3.0`): Inspired the Table-Free 5-Hook A2 Pre-Capture design (`mark` / `keep` / `re-store` / `fill` / `release` lifecycle).
- **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** (`GPL-3.0`, compatible with `AGPL-3.0-or-later` under GPLv3 §13): Source of the external Z8 `data/arena_v35.bin` Single-Point AF arena (relocated locally at build time via `tools/build_af_combo.py --z8-arena`) and `docs/06-dynamic-area.md` Dynamic-Area AF gate research. Neither `arena_v35.bin` nor any upstream `.bin` is bundled in this repository.
- **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models) (YCX81 & RdWing)** (`CC BY-NC-SA 4.0`), **[YCX81/z8-extended](https://github.com/YCX81/z8-extended)** (`GPL-3.0`, compatible with `AGPL-3.0-or-later` under GPLv3 §13), **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)**, and **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**: Optional external sources for upgraded subject-detection weights (`PCNNP744_V4/V3/V2.BIN`, `PCNNP740.BIN`, `PCNNP754.BIN`, `BIRD_V4L_576_V1.BIN`), Core 2 XM6 runtime reference, neural AF research, and SD-card hot-swap bird models. No model weights, `CC BY-NC-SA` assets, or upstream binaries are redistributed in this repository or in GitHub Releases; users must obtain and deploy them locally onto their own workstation and SD card root.
- **[Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)** (`GPL-3.0`): Empirical EXPEED 7 bird AF PDAF structural weakness analysis (`col_span` PairClu, `#0xC0` vertical eye gate, `#0x15DFF` eye-vs-head gate) and `AFInfo2[12..59]` read-only EXIF black-box methodology that informed `v1.4` PDAF optimization and `src/hotswap_live_bb/` telemetry.
- **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** & **`QHXWL/zf-battery`** (`CC BY-NC-SA 4.0` + commercial photography exception): Informed TicoRAW CBR length estimation, Adobe Camera Raw `0xC7D5` compatibility fields, preview `SubIFD` layout, native HUD battery percentage layout, and documentation layout. Conceptual/format reference only; zero `CC BY-NC-SA` code is copied into this repository.
- **[GoldJohnKing/z8-modfusion](https://github.com/GoldJohnKing/z8-modfusion)** (`AGPL-3.0`): Reference for multi-module integration, model combination verification, and license-compliant distribution boundaries.
- **[WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra)** (`CC BY-NC-SA 4.0` + commercial photography exception): Foundational Nikon Z-series non-invasive extension research. Reference only; zero `CC BY-NC-SA` code is copied into this repository.
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** (`GPL-3.0-only`): Foundational Z-series firmware research and ecosystem context. Reference only; zero `GPL-3.0-only` code is copied into this repository.
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (`ZFlashCore`, `CC BY-NC-SA 4.0`) & **[AnyZcam/zplugin-examples](https://github.com/AnyZcam/zplugin-examples)** (`AGPL-3.0`): External SAPLUGIN v6 format specification and end-user GUI/CLI flashing tool (`anyz.cam`). Invoked strictly externally; no `ZFlashCore` source code is bundled here.

## Firmware, Anti-Circumvention & Intellectual Property Boundary

- No rights to Nikon trademarks, firmware, cryptographic keys, or proprietary vendor binaries are claimed or granted. This project is not affiliated with, endorsed, or supported by Nikon Corporation or Adobe Inc.
- **No Nikon firmware images, decryption keys, exploits, bypass tools, upstream binary arenas, or model weights are included or distributed in this repository or its GitHub Releases.** Users must supply their own camera hardware, legally obtained stock C1.03 EG payload (`eg2295_0103d0.bi`), and any external upstream inputs (`arena_v35.bin`, `expeed7-models`, and SD-card hot-swap `.BIN` weights) locally when building or deploying optional AF upgrades.
- Clean-room prebuilt `.zplugin` packages distributed under `releases/` or GitHub Releases (such as `V1.1` Pre-Capture, standalone `v18` / `v19` Battery Percentage HUD, and `V1.1 + v18/v19` combos) use the exact differential SAPLUGIN v6 format (`0` unmodified stock Nikon firmware bytes and `0` third-party binaries or model weights; built strictly from `AGPL-3.0-or-later` sources in `src/a2/` and `tools/` with complete corresponding source published in the matching tagged release).
- All `.bin` NOR sector dumps, raw `.NEF`/`.DNG` captures, decrypted `.bi` images, and compiled build outputs are excluded via `.gitignore`.
- Minimal 4-byte instruction words and addresses in `config/` and `src/` represent purely functional interface compatibility points needed to verify stock C1.03 identity before patching (fail-closed safety guard).
- Users are solely responsible for ensuring that downloading, compiling, and using hardware patches complies with applicable laws in their jurisdiction (including copyright, interoperability, and anti-circumvention rules).

## Warranty

The software and documentation are provided without warranty, as stated in `LICENSE`. Flashing NOR patches carries risk of data loss, card corruption, or camera malfunction; a successful test on one Z50II unit does not guarantee safe operation on every unit.
