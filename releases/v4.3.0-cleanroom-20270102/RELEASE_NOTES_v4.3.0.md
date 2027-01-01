# Nikon Z50II C1.03 v4.3.0 Clean-Room Release / 洁净室发布说明

## 简体中文

本版本发布针对 **Nikon Z50II 固件 C1.03**（`eg2295_0103d0.bi`，`80,017,781 B`，SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`）的 **`v4.3.0` 纯洁净室源码包、自绘图标、验证脚本与 SD 模型复刻指南**。

### 合规与发布范围

- 本次 Release 仅包含原创源码、构建脚本、9 张自绘 `64x38` 灰度 PNG 图标、测试脚本与文档。
- 含 **`0 B`** 尼康原厂固件（`.bi`）、**`0 B`** 第三方模型权重（`.BIN`）、**`0 B`** ELF#2，不包含 `COMBO-v4.3.0-Full.zplugin`。
- **关于暂未附带预编译 `CleanRoom-v4.3.0.zplugin` 的说明**。`v4.3-A` 适配器补丁直接引用了 `COMBO-v4.2.0-Full` 中 `hotswap.bin` 的 3 个偏移（`0x401B3060`、`0x401B5C68`、`0x401B5F84`）以及 `0x40F871E0`。因 `CleanRoom-v4.2.0.zplugin` 使用 `HS_CLEANROOM_NO_ELF2` 编译，`hotswap.bin` 区间差异为 `30,991 B`，无法直接套用 `Full` 版差异。后续需基于 `CleanRoom-v4.2.0` 符号表重编并通过 Unicorn 与 QEMU 验证后，再补充合规的预编译 `CleanRoom-v4.3.0.zplugin`。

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

This release publishes the **`v4.3.0` clean-room source code, custom icon assets, verification scripts, and SD card model replication guide** for **Nikon Z50II firmware C1.03** (`eg2295_0103d0.bi`, `80,017,781 B`, SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`).

### Legal and clean-room scope

- Distributes **only original source code, build scripts, 9 custom `64x38` grayscale PNG icons, test scripts, and documentation** (`0 B` Nikon firmware `.bi`, `0 B` third-party `.BIN` weights, `0 B` ELF#2, no `COMBO-v4.3.0-Full.zplugin`).
- **Why no prebuilt `CleanRoom-v4.3.0.zplugin` is attached yet**. `v4.3-A` patches 3 offsets inside the `COMBO-v4.2.0-Full` `hotswap.bin` layout (`0x401B3060`, `0x401B5C68`, `0x401B5F84`) plus `0x40F871E0`. `CleanRoom-v4.2.0.zplugin` compiles `hotswap.bin` with `HS_CLEANROOM_NO_ELF2`, so that region differs by `30,991 B` and cannot accept `Full` pre-images. Shipping a prebuilt `CleanRoom-v4.3.0.zplugin` requires rebasing `v4.3-A` onto `CleanRoom-v4.2.0` symbols and re-running Unicorn and QEMU verification.

### Changes in v4.3.0

- **Bird AF switching and i-Menu (`v4.3-A`)**. Cold-boot `Word4=3` waits for volume `A:`; `bird_hs_poll_c()` acknowledges terminal failures without changing `Word4`; `z502_bird_model_set()` accepts calls before `HS_STATE_VA` init. `src/v43_a/bird_sd.inc` removes the extra 1-byte EOF read that failed on real FileService and switches to a 64 B header check plus single-pass `24 x 64 KB` streaming into `HS_BODY_VA` (`0x0A0124C0B0`).
- **Video N-Log EVF View Assist fix (`v4.3-B`)**. Reverted 2 shared hooks, added 2 branch hooks, and updated 2 dirty hooks (`0x401D5000..0x401D5810`, `2,064 B`). Switching back to Photo M leaves no false color.
- **No Standby toggle (`v4.3-C`) and custom `R3[4]` icon (`icon_patch`)**. Added Photo i-Menu `R3[4]` (`492 B` at `0x401CF000..0x401CF1EC`), persisted in `Word4` bit 11 (`0x00000800`) with CRC-8, and custom `64x38` icon `0x7028` / control `0x2559` (LCD `0x401DC000`, EVF `0x401DD000`).

### Included clean-room files

- `src/v43_a/`, `src/v43_b/`, `src/v43_c/`, `src/icon_patch/`, `SHA256SUMS.txt`.

### Safety and license

- Always run `ZFlashCli revert` (or **Revert / Remove** in `ZFlashKit`) to return to `state=empty` before installing any `.zplugin`. Never stack `.zplugin` packages.
- Licensed under **AGPL-3.0-or-later**. No warranty is provided.
