# Nikon Z50II C1.03：EXPEED 7 PDAF 全框宽优化与 `AFInfo2` EXIF 黑匣子技术说明

本文档说明 `v1.4` 新增的两项核心能力：
1. **纯洁净室 EXPEED 7 PDAF 四大弱点优化**（7 条指令，仅 1 个 NOR 单元，提供即装即用 `.zplugin`）；
2. **源码级 Core 2 576×384 实时融合 + 64 槽连拍零错帧 `AFInfo2[12..59]` EXIF 黑匣子**（纯源码发布于 `src/hotswap_live_bb/`，附零依赖解码器 `tools/decode_v37_exif_bb.py`）。

---

## 一、EXPEED 7 PDAF 全框宽优化（7 条指令 / `unit 224`）

经对标 Z8 C3.11（[Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)）与 Z50II C1.03（`eg2295_0103d0.bi`），证实两款机身在 EXPEED 7 内部归一化 AF 坐标系下共用同一套 `29×17` Grid A 拓扑与空间选点常数。

| 补丁 ID | Z50II C1.03 VA | 原厂指令 | `v1.4` 指令 | 作用 |
|---|---|---|---|---|
| `PDAF1_COLSPAN_MIN_A` | `0x40E0C59C` | `cmp w11, #4` | **`cmp w11, #2`** | 将 `col_span = 3..4` 移出裸 `MIN` 路径 |
| `PDAF2_COLSPAN_MIN_B` | `0x40E0C760` | `cmp w11, #4` | **`cmp w11, #2`** | 第二入口一致化 |
| `PDAF3_FULLWIDTH_PAIR` | `0x40E0C778` | `b.ne #0x40e0c830` | **`nop`** | `col_span >= 3` 全框宽走原厂 `PairClu (0x40E0CEB0)` 两格抱团均值（防细枝拉前 + 防宽框 `P33` 背景拉穿） |
| `PDAF4_EYE1_HEIGHT_60` | `0x40E0B178` | `cmp w8, #0xc0` | **`cmp w8, #0x60`** | 竖拍眼 1 高度门限 `192 → 96`（对齐 1 条垂直 PDAF 带） |
| `PDAF5_EYE2_HEIGHT_60` | `0x40E0B1EC` | `cmp w8, #0xc0` | **`cmp w8, #0x60`** | 竖拍眼 2 高度门限 `192 → 96` |
| `PDAF6_EYEHEAD_LO_2X` | `0x40E0B524` | `mov w11, #0x5e00` | **`mov w11, #0xbc00`** | 眼-头一致性门控放宽 2×（`0x15E00 → 0x2BC00` = `179,200`） |
| `PDAF7_EYEHEAD_HI_2X` | `0x40E0B52C` | `movk w11, #1, lsl #16` | **`movk w11, #2, lsl #16`** | 眼-头一致性门控高 16 位 |

- **离线构建与验证：**
```sh
python tools/build_pdaf_opt.py --eg /path/to/eg2295_0103d0.bi --mode pdaf-only --out build/pdaf_only
python tools/build_pdaf_opt.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom-4in1 --batt v19 --out build/cleanroom_4in1
python tests/test_pdaf_opt_unicorn.py --eg /path/to/eg2295_0103d0.bi
```
- **实拍建议**：机身 **AF 微调保持 `0`**；可通过隔前景细枝（牙签/细铁丝）拍鸟眼、竖拍远景小鸟眼及杂乱林地场景对比验证。

---

## 二、Core 2 576px 实时融合与 `AFInfo2[12..59]` EXIF 黑匣子（纯源码）

`src/hotswap_live_bb/` 完整开源了在 Z50II C1.03 上实机验证的 Core 2 Slot 36 `576×384` 双 NPU 融合引擎与 100% 只读 EXIF 黑匣子：

- **关键 Z50II C1.03 锚点**（详见 `config/c103-exif-pdaf-map.json`）：
  - `P8_LIVE_TAP`（`0x40E65DE8`, `bl 0x40CD9C64`）：实时取景 NV12 帧抓取（经 `WS_TO_CPU 0x41151468` 转缓存别名）。
  - `P9_HOOK_B1`（`0x410C0848`, `bl 0x410DB370`）：驱动 `hs_live_tick`（`96` 行/tick、半按持续刷新、`b6_seq 255→0` 无缝回绕）并在框龄 `<= 250ms` 时将 Core 2 576px 检出融合进 `0x1D28` AF 主体包。
  - `P10_EXIF_SITEA`（`0x40E98E74`）+ `P11_EXIF_SITEC`（`0x406F5948`）：快门瞬间 `SiteA` 将 48 字节快照写入 `0x0A0240A000` 64 槽 DRAM 环，仅在安全的 `[x19 + 0x1C..+0x23]`（36 B 窗口内）写入 8 B 令牌；`SiteC` 按令牌精准回填至 `AFInfo2[12..59]` 恒零区（带 CRC-16/CCITT-FALSE），实现高速连拍零错帧。
- **零依赖 EXIF 解码**：
```sh
python tools/decode_v37_exif_bb.py /path/to/photos_or_single.NEF
```
- **一键本地构建完整版 `COMBO-v3.8.2` 插件（含 Core 2 576px + EXIF 黑匣子 + PDAF 全框宽 + 预拍 + 电量 + 可选单点/动态 AF 与 IPU 模型）：**
  1. 在本地准备官方 `eg2295_0103d0.bi`，并克隆上游仓库：
     - [YCX81/z8-extended](https://github.com/YCX81/z8-extended)（提供 Core 2 ELF#2 Slot 36/37 补丁）
     - [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)（可选：提供 IPU 模型与 SD 卡 `BIRD_V4L_576_V1.BIN`）
     - [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)（可选：提供 `data/arena_v35.bin` 单点/动态 AF）
  2. 运行构建脚本（自动完成 WSL 编译、Capstone 静态审计、SAPLUGIN v6 `apply/revert` 全量 CRC-32 校验）：
```sh
# 完整全家桶版（对应 COMBO-v3.8.2）
python tools/build_combo_v38_2.py \
  --eg /path/to/eg2295_0103d0.bi \
  --z8-extended /path/to/z8-extended \
  --z8-arena /path/to/z8-single-point-subject-detection/data/arena_v35.bin \
  --e7-models /path/to/expeed7-models \
  --batt v19 \
  --out build/combo_v38_2

# 轻量版（无需 arena_v35.bin 与内嵌 IPU 模型，仅含 预拍 + 电量 + Core2 576px + EXIF 黑匣子 + PDAF）
python tools/build_combo_v38_2.py \
  --eg /path/to/eg2295_0103d0.bi \
  --z8-extended /path/to/z8-extended \
  --out build/combo_v38_2_lite
```
  3. **SD 卡部署**：将 `BIRD_V4L_576_V1.BIN`（以及可选热切模型 `PCNNP744_E75_PREVIEW.BIN`、`PCNNP744_V2.BIN`）拷贝至 SD 卡根目录；开机按住 `AE-L/AF-L + ISO` 切至第 4 档看到 **`B6:ON`**（松手即消）即开启 576×384 双 NPU 实时融合。
- **版权边界说明**：本仓库仅提供开源构建脚本与洁净室源码，不分发任何上游二进制或模型权重。
