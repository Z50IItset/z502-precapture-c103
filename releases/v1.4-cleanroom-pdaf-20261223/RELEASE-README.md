# Release v1.4 — EXPEED 7 PDAF Full-Width Optimization & Clean-Room 4-in-1 (2026-12-23)

> **100% Clean-Room Distribution (`0` unmodified Nikon stock bytes, `0` third-party `.BIN` model weights, `0` upstream binary arenas).**
>
> ⚠️ **严禁叠包刷机 / Never stack plugins:** 安装前请务必先通过 `ZFlashKit` / `ZFlashCli revert` 恢复至原厂 `state=empty`。

---

## 更新说明（简体中文）

### 1. 新增：EXPEED 7 拍鸟 PDAF 全框宽优化（7 条手术刀级指令 / 1 个 NOR 单元）
基于 [Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization) 揭示的 EXPEED 7 拍照 PDAF 四大结构性弱点，完成 Z8 C3.11 → Z50II C1.03 指令级精确对标（证实 Z50II DX 与 Z8 FX 共享同一套归一化 AF 网格与 `29×17` Grid A 算法常数），通过 **7 条原生 ARM64 指令微调（仅 13 个变更字节，单 NOR 单元 `unit 224`）** 一次修复四项痛点：

1. **防前景细枝拉前 / 消除窄眼框单向近飘**：`0x40E0C59C` & `0x40E0C760`（`cmp w11, #4 → #2`），将 `col_span = 3..4` 移出易受单格细枝干扰的裸 `MIN`，下放至原厂 `PairClu (0x40E0CEB0)` 两格抱团共识均值。
2. **防宽框拉穿至远景背景**：`0x40E0C778`（`b.ne → nop`），使 `col_span >= 3` 全框宽统一走原厂 `PairClu`，在杂乱林鸟场景中保留鸟头双格聚簇，避免 `P33` 种子漏向大面积远背景。
3. **竖拍远景小鸟眼保护**：`0x40E0B178` & `0x40E0B1EC`（`cmp w8, #0xc0 → #0x60`），将竖拍眼框高度下限从 `192` 放宽至 `96`（对齐 1 个垂直 PDAF 条带高度）。
4. **眼-头一致性门控放宽 2×**：`0x40E0B524` & `0x40E0B52C`（`0x15E00 → 0x2BC00` = `179,200`），防止大头框蹭到树枝/背景时一票否决干净的鸟眼框，同时保留极端误检底线。

### 2. 新增：Core 2 576×384 实时融合 + `AFInfo2[12..59]` EXIF 黑匣子纯源码与解码器
- 新增 `src/hotswap_live_bb/`：完整开源 Z50II C1.03 Core 2 Slot 36 `576×384` 双 NPU 实时融合（`96` 行/tick、`B6:ON` 松手即消、半按持续刷新、`250ms` 框龄新鲜度门控、`b6_seq 255→0` 回绕修复）与 `SiteA (0x40E98E74) + SiteC (0x406F5948)` 64 槽连拍零错帧 `AFInfo2[12..59]` EXIF 只读黑匣子源码（需本地搭配上游 `YCX81/z8-extended` 与 `YCX81/expeed7-models` 构建，本仓库不分发任何上游二进制或模型权重）。
- 新增纯标准库零依赖解码器 `tools/decode_v37_exif_bb.py`：直接解析 `.NEF / .JPG` MakerNote Tag `0x00B7`（`AFInfo2[12..59]` 48 字节 + CRC-16/CCITT-FALSE），输出每张实拍照片的档位、Core 2 576px 检出框坐标/置信度、Hook B1 介入统计与框龄 `age_ms`。
- 新增 `config/c103-exif-pdaf-map.json`、`tools/build_pdaf_opt.py` 与离线回归测试 `tests/test_pdaf_opt_unicorn.py`（20/20 Unicorn PDAF 门控 + EXIF 解码器自测 PASS）。

### 3. 预编译纯洁净室 `.zplugin` 包清单

| 包名 | 大小 | NOR 单元 | 包含功能 |
|---|---:|---:|---|
| `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-PdafFullWidth-v1.4.zplugin` | `39,129 B` | `17` | **洁净室 4 合 1 推荐版**：`V1.1` RAW 预拍 + `v19` 电量百分比 + `HotSwap3P` 免重启热切 + **EXPEED 7 PDAF 全框宽优化** |
| `standalone/Z50II-C103-CleanRoom-PdafFullWidth-v1.4.zplugin` | `493 B` | `1` (`unit 224`) | **独立 PDAF 优化版**：仅包含 7 条 PDAF 指令微调，保留其余全部原厂功能 |

### 4. 本地一键自建完整版 `COMBO-v3.8.2` 插件（含 Core 2 576px + EXIF 黑匣子 + PDAF）

如需包含 **Core 2 Slot 36 `576×384` 实时鸟类 AF 融合 + `AFInfo2[12..59]` EXIF 黑匣子 + 单点/动态 AF + IPU 模型** 的完整全家桶版，请使用本仓库新增的 `tools/build_combo_v38_2.py` 在本地构建（需自行准备官方 `eg2295_0103d0.bi` 与上游仓库）：

```sh
python tools/build_combo_v38_2.py \
  --eg /path/to/eg2295_0103d0.bi \
  --z8-extended /path/to/z8-extended \
  --z8-arena /path/to/z8-single-point-subject-detection/data/arena_v35.bin \
  --e7-models /path/to/expeed7-models \
  --out build/combo_v38_2
```

详见 [docs/expeed7-pdaf-and-exif-bb.zh-CN.md](../../docs/expeed7-pdaf-and-exif-bb.zh-CN.md)。

---

## Release Notes (English)

### What's New in `v1.4`
1. **EXPEED 7 Full-Width PDAF Optimization (`tools/build_pdaf_opt.py`, 7 ARM64 words / 13 changed bytes / 1 NOR unit):**
   - Ported all 4 structural bird-AF PDAF fixes documented by [Tony-Liu217](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization) to Z50II C1.03:
     - `0x40E0C59C` & `0x40E0C760`: `cmp w11, #4 -> #2` (moves `col_span 3..4` from bare `MIN` to native `PairClu 0x40E0CEB0` for twig/near-drift rejection).
     - `0x40E0C778`: `b.ne -> nop` (extends native `PairClu` to full width `col_span >= 3`, preventing `P33` background pull on wide boxes).
     - `0x40E0B178` & `0x40E0B1EC`: `cmp w8, #0xc0 -> #0x60` (relaxes vertical eye height floor from 192 to 96 = 1 vertical PDAF strip).
     - `0x40E0B524` & `0x40E0B52C`: `0x15E00 -> 0x2BC00` (2× eye-vs-head consistency tolerance).
2. **Source-Only Core 2 576px Live Fusion + Burst-Safe EXIF Black-Box (`src/hotswap_live_bb/`, `tools/decode_v37_exif_bb.py`):**
   - Clean-room C/ASM sources for Core 2 Slot 36 `576×384` live bird AF fusion (96 rows/tick, instant release-clear `B6:ON`, continuous half-press refresh, 250ms freshness gate, `b6_seq 255->0` wraparound fix) and `SiteA + SiteC` 64-slot DRAM ring EXIF black-box (`AFInfo2[12..59]`, 48 B + CRC-16). Zero upstream binaries or model weights included.
3. **Verification:**
   - `tests/test_pdaf_opt_unicorn.py`: **20/20 Unicorn ARM64 PDAF gate assertions PASS** + EXIF decoder self-test PASS.
   - Both prebuilt `.zplugin` packages verified with `coalesce_gap=0` (`unmodified_stock_literal_bytes == 0`), full pre/post CRC-32, and lossless `revert-sim` to stock C1.03 (`824b1cfb…dd7ef7a8`).
