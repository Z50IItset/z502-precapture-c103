# Notice

`z502-precapture-c103` — Nikon Z50II (C1.03) C15/C30 14-bit TicoRAW Pre-Capture (`V1.1`) & All-Profile Smooth Battery Percentage HUD (`v18`).

## License

Licensed under Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International
(CC BY-NC-SA 4.0, unmodified text in `LICENSE`), with the additional commercial
photography permission in `EXCEPTIONS.md`.

## Attribution & Acknowledgements

Sincere thanks to the open-source authors and projects whose work made this Z50II plugin possible:

- **[RdWing/z63patch](https://github.com/RdWing/z63patch):** Table-Free 5-Hook A2 Pre-Capture design (`mark` / `keep` / `re-store` / `fill` / `release` lifecycle).
- **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture):** TicoRAW CBR formula, Adobe Camera Raw `0xC7D5` metadata compatibility, preview `SubIFD` layout, and documentation structure.
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch):** Foundational Z-series firmware patching ecosystem and tooling research.
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** & `ZFlashCore`: SAPLUGIN v6 `.zplugin` format and user-facing installation/revert tool (`anyz.cam`).

## Firmware, Anti-Circumvention & Intellectual Property Boundary

- No rights to Nikon trademarks, firmware, cryptographic keys, or proprietary vendor binaries are claimed or granted. This project is not affiliated with, endorsed, or supported by Nikon Corporation or Adobe Inc.
- **No Nikon firmware images, decryption keys, exploits, or bypass/decryption tools are included or distributed.** Users must supply their own camera hardware and legally obtained stock C1.03 EG payload (`eg2295_0103d0.bi`).
- Prebuilt `.zplugin` packages use the SAPLUGIN v6 differential patch format: each package stores only the patch metadata (record offsets, lengths, CRC-32/SHA-256 verification digests) and the newly authored/modified bytes — **zero unmodified stock Nikon firmware bytes are redistributed**.
- All `.bin` NOR sector dumps, raw `.NEF`/`.DNG` captures, decrypted `.bi` images, and compiled build outputs are excluded via `.gitignore` and omitted from releases.
- Minimal 4-byte instruction words and addresses in `config/` and `src/a2/` represent purely functional interface compatibility points needed to verify stock C1.03 identity before patching (fail-closed safety guard).
- Users are solely responsible for ensuring that downloading, compiling, and using hardware patches complies with applicable laws in their jurisdiction (including copyright, interoperability, and anti-circumvention rules).

## Warranty

The software and documentation are provided without warranty, as stated in `LICENSE`. Flashing NOR patches carries risk of data loss, card corruption, or camera malfunction; a successful test on one Z50II unit does not guarantee safe operation on every unit.
