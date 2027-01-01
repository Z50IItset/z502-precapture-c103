# Nikon Z50II C1.03 v4.3.0 Clean-Room Release / 洁净室发布说明

## 简体中文

本版本发布针对 **Nikon Z50II 固件 C1.03**（`eg2295_0103d0.bi`，`80,017,781 B`，SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`）的 **`v4.3.0` 预编译纯洁净室 `.zplugin` 包、原创源码、自绘图标、验证脚本与 SD 模型复刻指南**。

### 预编译洁净室包与三零合规审计

- **预编译包** `Z50II-C103-CleanRoom-v4.3.0.zplugin`（`539,386 B`，SAPLUGIN v6，`coalesce_gap = 0`，`13,888` 条记录，`47 x 64 KiB` NOR 扇区）。
- **包 SHA-256** `7cdf39eb9da9ffaae56345a8eaa78224cd63fff38892ad11d9424473a466fa7c`；**回放 EG SHA-256** `477d7400ed680f0021e0fec1fd93addffcb6b86d60d6fc4ec5a4f1d45e264cfe`。
- **三零合规** 含 **`0 B`** 未修改尼康原厂固件字面量、**`0 B`** 第三方模型权重（`.BIN`）、**`0 B`** ELF#2 修改，**`0 B`** FXCore 保护区冲突。
- **离线验证** Unicorn `5/5 PASS`（含 64 KB 单遍流式加载、`target==3` 安全拒绝、热键与 veto 钩子、不进入待机）+ WSL `Z50II-QEMU` 冒烟 `PASS`（LiveView、照片 i-Menu、`R3[0]` 拍鸟模型、`R3[4]` 不进入待机独立图标 `0x7028` / `0x2559`、`NACK=0`、`UNMODELLED=0`）。
- **洁净室边界** 因不分发 ELF#2，预编译洁净室包在 i-Menu 与热键中提供 3 个 SD IPU 模型（`V5.1`、`V4_CAL`、`RADAR1`），不启用需 ELF#2 的 `V2联合`（Core 2 Slot 36/37）；如需 `V2联合`，请基于本地完整环境自行构建。

### 主要更新内容

- **拍鸟模型切换与 i-Menu（`v4.3-A`）**。冷启动恢复 `Word4` 槽位 `3`（`V2联合`）前先确认 `A:` 卷挂载完成；`bird_hs_poll_c()` 区分延后、成功与终止失败，缺文件或 CRC 错误仍 ack 且不改写 `Word4`；`z502_bird_model_set()` 支持在 `HS_STATE_VA` 初始化前入邮箱。修复 `src/v43_a/bird_sd.inc` 实机 SD 读取报错，移除读满 `1,543,726 B` 后的多余 1 字节 EOF 试读，并将双遍 1 KB 读取改为 64 B 头部校验加单遍 `24 x 64 KB`（`0x10000`）流式写入 `HS_BODY_VA`（`0x0A0124C0B0`）。
- **视频 N-Log EVF View Assist 修复（`v4.3-B`）**。基于真机只读 DRAM 真值表，撤销 2 处共享钩子、新增 2 处分支钩子并更新 2 处 Dirty 钩子（`0x401D5000..0x401D5810`，`2,064 B`）。开启 EVF View Assist 后切回 Photo M 档不再残留假色。
- **不进入待机开关（`v4.3-C`，W4-D B1-a）**。新增照片 i-Menu `R3[4]`（`不进入待机`），`492 B` 纯代码位于 `0x401CF000..0x401CF1EC`，使用 `Word4` bit 11（`0x00000800`）带 CRC-8 断电持久化。
- **独立 `R3[4]` 图标（`icon_patch`）**。新增第 9 个 `64x38` 灰度图标 `0x7028`（禁止月牙符号）与控件 `0x2559`（LCD `0x401DC000` / EVF `0x401DD000`），与 `R3[3]` 镜头图标 `0x7023` 彻底区分。

### SD 卡模型名称、位置、来源与使用场景

将以下 5 个文件放在 **SD 卡根目录**（相机内 `A:\`）。本仓库不分发 `.BIN` 权重。所有模型均源自 [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)。

| SD 根目录文件名 | 菜单标签 | 大小 (B) | Body CRC-32 (`w5`) | `w8` | 上游来源与复刻方式 | 特点与适用场景 |
| --- | --- | ---: | --- | ---: | --- | --- |
| `PCNNP744_V0.BIN` | `V5.1` | 1,543,790 | `0x73091afe` | `0` | `optimized_models/ipu/PCNNP744_V5_1.BIN`（同载荷，重封 `w8=0`） | 硬负样本强化版（Neg800 净帧待机 `94.9%` / AF-ON `89.4%`），适合杂乱林地、枯枝、芦苇防误报。 |
| `PCNNP744_E75_PREVIEW.BIN` | `V4_CAL` | 1,543,790 | `0x36aa22e8` | `8` | `PCNNP744_V4.BIN` + `measurement/head_bias.py` 偏置 `[+0.75, +0.25, +0.25, 0.0, 0.0]`，重封 `w8=8` | 基底 `V4` 总眼部 AP30 第一（`0.5934`），正面/缩颈/暗羽最佳，净帧 `91.0%`，日常综合拍鸟首选。 |
| `PCNNP744_V2.BIN` | `RADAR1` | 1,543,790 | `0x8c00d73f` | `2` | `optimized_models/ipu/PCNNP744_RADAR1.BIN`（同载荷，重封 `w8=2`） | BA2 安全高召回雷达（小鸟 `235/355`，极小鸟 `50/103`，枯枝误报 `0`），适合远景小鸟与天空搜寻。 |
| `BIRD_V4L_576_V1.BIN` | `V2联合`（Slot 36） | 1,150,528 | `0xdef5fa52`（`BC2U`） | 无 | `optimized_models/core2_hd/BIRD_V4L_576_V1.BIN`（逐字节一致） | `576x384` 高清副 NPU（`27.6 ms` / `22.9 FPS`），增强远鸟复核。 |
| `BIRDNP_V2.BIN` | `V2联合`（Slot 37） | 1,116,992 | `0x70689b58`（`Z8M1`） | `0` | `optimized_models/neupro_s/BIRDNP_V2.BIN`（逐字节一致） | `96x96` INT16 NeuPro-S（`pcs<=16`，`0` 回绕），负责鸟眼精定位与滤树枝。 |

---

## English

This release publishes the **prebuilt clean-room `Z50II-C103-CleanRoom-v4.3.0.zplugin` package**, original source code, custom icon assets, verification scripts, and SD card model replication guide for **Nikon Z50II firmware C1.03** (`eg2295_0103d0.bi`, `80,017,781 B`, SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`).

### Prebuilt Clean-Room Package and Three-Zeros Audit

- **Prebuilt package** `Z50II-C103-CleanRoom-v4.3.0.zplugin` (`539,386 B`, SAPLUGIN v6, `coalesce_gap = 0`, `13,888` records, `47 x 64 KiB` NOR sectors).
- **Package SHA-256** `7cdf39eb9da9ffaae56345a8eaa78224cd63fff38892ad11d9424473a466fa7c`; **Replayed EG SHA-256** `477d7400ed680f0021e0fec1fd93addffcb6b86d60d6fc4ec5a4f1d45e264cfe`.
- **Three-zeros compliance** `0 B` unmodified Nikon stock firmware literals, `0 B` third-party `.BIN` model weights, `0 B` ELF#2 changes, `0 B` FXCore overlap.
- **Offline verification** Unicorn `5/5 PASS` (64 KB single-pass streaming, safe `target==3` rejection, CleanRoom hotkey and veto detours, standby toggle) + WSL `Z50II-QEMU` smoke `PASS` (LiveView, Photo i-Menu, `R3[0]` Bird AF, `R3[4]` No Standby icon `0x7028` / `0x2559`, `NACK=0`, `UNMODELLED=0`).
- **Clean-room scope** Because ELF#2 is excluded, the prebuilt CleanRoom package exposes the 3 SD IPU models (`V5.1`, `V4_CAL`, `RADAR1`) in i-Menu and hotkey cycling; `V2 Fusion` (Core 2 Slot 36/37) requires a local Full self-build.

### Changes in v4.3.0

- **Bird AF switching and i-Menu (`v4.3-A`)**. Cold-boot `Word4=3` waits for volume `A:`; `bird_hs_poll_c()` acknowledges terminal failures without changing `Word4`; `z502_bird_model_set()` accepts calls before `HS_STATE_VA` init. `src/v43_a/bird_sd.inc` removes the extra 1-byte EOF read that failed on real FileService and switches to a 64 B header check plus single-pass `24 x 64 KB` streaming into `HS_BODY_VA` (`0x0A0124C0B0`).
- **Video N-Log EVF View Assist fix (`v4.3-B`)**. Reverted 2 shared hooks, added 2 branch hooks, and updated 2 dirty hooks (`0x401D5000..0x401D5810`, `2,064 B`). Switching back to Photo M leaves no false color.
- **No Standby toggle (`v4.3-C`) and custom `R3[4]` icon (`icon_patch`)**. Added Photo i-Menu `R3[4]` (`492 B` at `0x401CF000..0x401CF1EC`), persisted in `Word4` bit 11 (`0x00000800`) with CRC-8, and custom `64x38` icon `0x7028` / control `0x2559` (LCD `0x401DC000`, EVF `0x401DD000`).

### Included clean-room files

- `src/v43_a/`, `src/v43_b/`, `src/v43_c/`, `src/icon_patch/`, `SHA256SUMS.txt`.

### Safety and license

- Always run `ZFlashCli revert` (or **Revert / Remove** in `ZFlashKit`) to return to `state=empty` before installing any `.zplugin`. Never stack `.zplugin` packages.
- Licensed under **AGPL-3.0-or-later**. No warranty is provided.
