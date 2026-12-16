# Notice

`z502-precapture-c103` — Nikon Z50II (C1.03) C15/C30 14-bit TicoRAW Pre-Capture (`V1.1`) & All-Profile Smooth Battery Percentage HUD (`v18`).

## License

Licensed under the **GNU Affero General Public License v3.0 or later** (`AGPL-3.0-or-later`, unmodified text in `LICENSE`).

Every `.c`, `.S`, `.ld`, and `.py` source file carries its copyright and `SPDX-License-Identifier: AGPL-3.0-or-later` notice, which must be preserved in all redistributions and derivative works along with full source disclosure (`src/a2/`, `tools/`, `config/`, and `tests/`).

## Attribution, Acknowledgements & Upstream License Boundaries

Sincere thanks to the open-source authors and projects whose research, ideas, and external tools made this Z50II plugin possible. All code in this repository is clean-room original code written for Nikon Z50II C1.03, keeping strict license separation from non-AGPL upstream projects:

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** (`AGPL-3.0`): Inspired the Table-Free 5-Hook A2 Pre-Capture design (`mark` / `keep` / `re-store` / `fill` / `release` lifecycle).
- **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** (`CC BY-NC-SA 4.0` + commercial photography exception): Informed TicoRAW CBR length estimation, Adobe Camera Raw `0xC7D5` compatibility fields, preview `SubIFD` layout, and documentation layout. Conceptual/format reference only; zero `CC BY-NC-SA` code is copied into this repository.
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** (`GPL-3.0-only`): Foundational Z-series firmware research and ecosystem context. Reference only; zero `GPL-3.0-only` code is copied into this repository.
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** & `ZFlashCore` (`CC BY-NC-SA 4.0`): External SAPLUGIN v6 format specification and end-user GUI/CLI flashing tool (`anyz.cam`). Invoked strictly externally; no `ZFlashCore` source code is bundled here.

## Firmware, Anti-Circumvention & Intellectual Property Boundary

- No rights to Nikon trademarks, firmware, cryptographic keys, or proprietary vendor binaries are claimed or granted. This project is not affiliated with, endorsed, or supported by Nikon Corporation or Adobe Inc.
- **No Nikon firmware images, decryption keys, exploits, or bypass/decryption tools are included or distributed.** Users must supply their own camera hardware and legally obtained stock C1.03 EG payload (`eg2295_0103d0.bi`).
- Prebuilt `.zplugin` packages use the SAPLUGIN v6 differential patch format: each package stores only the patch metadata (record offsets, lengths, CRC-32/SHA-256 verification digests) and the newly authored/modified bytes — **zero unmodified stock Nikon firmware bytes are redistributed**.
- All `.bin` NOR sector dumps, raw `.NEF`/`.DNG` captures, decrypted `.bi` images, and compiled build outputs are excluded via `.gitignore` and omitted from releases.
- Minimal 4-byte instruction words and addresses in `config/` and `src/a2/` represent purely functional interface compatibility points needed to verify stock C1.03 identity before patching (fail-closed safety guard).
- Users are solely responsible for ensuring that downloading, compiling, and using hardware patches complies with applicable laws in their jurisdiction (including copyright, interoperability, and anti-circumvention rules).

## Warranty

The software and documentation are provided without warranty, as stated in `LICENSE`. Flashing NOR patches carries risk of data loss, card corruption, or camera malfunction; a successful test on one Z50II unit does not guarantee safe operation on every unit.
