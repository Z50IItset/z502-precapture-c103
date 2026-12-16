# Nikon Z50II C1.03 Sealed Release (`V1.1 + v18`)

- **Release Date:** 2026-12-15
- **License:** [AGPL-3.0-or-later](../../LICENSE) (full source in `src/a2/` and `tools/build_*.py`)
- **Target Camera & Firmware:** Nikon Z50II, Stock **C1.03** (`eg2295_0103d0.bi`, `80,017,781 B`, SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`, 64 KiB NOR sectors, JEDEC `c8:68:1b`)
- **Hardware Status:** `V1.1` Pre-Capture verified PASS; `v18` Battery HUD four-profile rendering PASS *(experimental voltage-based estimate; see caveats in `README.md`)*.

---

## 1. Release Packages

| File | Size | SHA-256 (prefix) | Description |
| :--- | ---: | :--- | :--- |
| `Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin` | 23,566 B | `dfac793742f7713b...` | **Main Combo Package:** C15 + C30 (30 fps) 14-bit RAW Pre-Capture (`V1.1`) + Smooth Battery % HUD (`v18`, 13 NOR units) |
| `standalone/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30.zplugin` | 6,444 B | `78c66398f667837d...` | **Pre-Capture Only (`V1.1`):** C15 + C30 RAW Pre-Capture without modifying the stock battery icon (5 NOR units `[26,230,231,245,246]`) |
| `standalone/Z50II-C103-Battery-Icon-Pct-AllProfiles-v18.zplugin` | 17,378 B | `5845400b38953df3...` | **Battery HUD Only (`v18`, experimental):** Four-profile smooth voltage-derived battery % (9 NOR units `[26,65,66,911,913,914,916,917,1182]`) |

> Note: Raw `64 KiB` stock NOR sector preimage `.bin` backups are omitted from this public package directory for firmware copyright compliance. `.zplugin` files store differential patch records (newly modified bytes + CRC-32/SHA-256 verification digests) and zero unmodified vendor firmware bytes. Always back up your own NOR sectors with `ZFlashCli nor-pull` / ZFlashKit before flashing.

---

## 2. Flashing & Reverting

- **Recommended (GUI):** Use **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** (`anyz.cam`): prepare SD card → hold **Picture Control + AE-L/AF-L + Full Shutter Press ~2 s** on Z50II power-on → connect USB → choose `.zplugin` → click **Install** (or **Revert / Remove** later).
- **Hard Rule:** Always confirm no other plugin is currently `ACTIVE` (revert back to stock `state=empty` first). Never stack plugins.

### Optional Manual CLI (`ZFlashCli`)

```powershell
# Verify stock clean state
ZFlashCli.exe --tty COM6 hello
ZFlashCli.exe --tty COM6 history

# Install
ZFlashCli.exe --tty COM6 upload  Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin
ZFlashCli.exe --tty COM6 check
ZFlashCli.exe --tty COM6 install
ZFlashCli.exe --tty COM6 history   # ACTIVE, units=13, revertable=yes

# Revert to stock C1.03
ZFlashCli.exe --tty COM6 revert
ZFlashCli.exe --tty COM6 history   # state=empty
```
