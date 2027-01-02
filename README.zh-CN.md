<p align="right"><a href="README.md">English</a> | <b>简体中文</b></p>

# z502-precapture-c103 — Nikon Z50II (C1.03) 开源固件增强插件套件

适用于 **Nikon Z50II 原厂固件 C1.03** 的纯洁净室持久化 NOR 固件插件（`.zplugin`，SAPLUGIN v6，通过 **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** / SAPP 一键刷入与恢复原厂）。

以下 **7 个版本均提供预编译纯洁净室 `.zplugin` 包**（含 `0` 字节未修改原厂固件、`0` 字节第三方模型权重、`0` 字节 ELF#2）——只要相机已升级至官方 C1.03，**电脑端无需任何原厂固件文件即可直接刷入使用**。绝大多数用户直接刷入最新全能合集 **[`v4.3.0` 洁净室 Release](../../releases/tag/v4.3.0)**（`Z50II-C103-CleanRoom-v4.3.0.zplugin`）即可：

| 插件 | 版本 | 获取方式 | 实机状态 | 一句话说明 |
|---|---|---|---|---|
| **1. C15 / C30 14-bit RAW 预拍摄** | **`V1.1`** *(实验 `V1.2`)* | **直接下载**（`releases/`） | **实机通过** | C15/C30 输出原生 14-bit `.NEF` + ACR 直开 |
| **2. 四模平滑电量百分比 HUD** | **`v19`** *(旧版 `v18`)* | **直接下载**（[`v1.4` / `v1.3` Release](../../releases)） | **实机通过** | 拍照/录像 LCD+EVF 原电池位显示 `XX%`，`v19` 抗跌压 |
| **3. 机内免重启鸟类模型热切** | **`v1.3` 纯洁净室包** / **`v3.9.2` 源码** | **直接下载 (`v1.4`/`v1.3`)** + **源码 (`src/hotswap/`)** | **实机 + QEMU 通过** | 按住 `AE-L/AF-L + ISO` 热切；`v3.9.2` 新增 Boot Auto-B6、分片 Core 2 Slot 36/37 与 E7AT v5 黑匣子 |
| **4. EXPEED 7 拍鸟 PDAF 全框宽优化** | **`v1.4` 纯洁净室包** | **直接下载**（[`releases/v1.4-cleanroom-pdaf-20261223/`](releases/v1.4-cleanroom-pdaf-20261223/RELEASE-README.md)） | **实机通过** | 7 条指令修复防细枝拉前、防宽框拉背景、竖拍小鸟眼与眼头门控 |
| **5. 拍鸟 AF 伺服/空间增强钩子 + E7AT v5 解码器** | **`v3.9.2` 纯洁净室包** | **直接下载（[`v3.9.2` Release](../../releases/tag/v3.9.2)）** + **压制脚本（`tools/build_v39_2.py`）** | **Unicorn 97/97 + `Z50II-QEMU` 通过** | 5 处鸟类 AF 钩子（#4/#5/#7/#8/#16 `S1-W + S1+G`）+ PDAF + 热切 + E7AT v5 EXIF 与 `ShotInfo 0806` 解码 |
| **6. 长焦图文全能套件 + 三行原厂风 `i` 菜单 + 全 8 项 SNOR 掉电持久化** | **`v4.1.4` 纯洁净室包** | **直接下载（[`v4.1.4` Release](../../releases/tag/v4.1.4)）** | **Unicorn 11/11 + `Z50II-QEMU`（含关机冷重启与双屏视觉终审）通过** | `64×38` 原厂粗体图标与 LCD/EVF 原厂级字号对齐、修复腾龙 150-500 等副厂镜头双屏焦距/距离 HUD 重叠截断、照片/视频分模三行 `i` 菜单（实键/拨盘/触摸）、全 8 项真掉电持久化、V1.2 预拍、Multi-Log+View Assist+高感降噪解锁、Gyroflow 陀螺仪、码率/方向 + 完整 `v3.9.2` 拍鸟 AF |
| **7. 鸟眼热切 SD 修复 + N-Log EVF 修复 + 不进入待机开关（`R3[4]`）** | **`v4.3.0` 纯洁净室包** *(最新)* | **直接下载（[`v4.3.0` Release](../../releases/tag/v4.3.0)）+ 源码** | **Unicorn 5/5 + `Z50II-QEMU` 通过** | 预编译 `539,386 B` 洁净室 `.zplugin`（三零合规）：单遍 `24x64 KB` SD 流式加载（`V5.1`/`V4_CAL`/`RADAR1`）、N-Log EVF View Assist 修复、`R3[4]` 不进入待机（独立图标 `0x7028` / `0x2559`） |

> [!WARNING]
> `.zplugin` 会修改非易失性 SPI NOR 闪存（`64 KiB` 扇区）并以 EL1 最高权限运行。
> **严禁叠包刷机：安装任何新 `.zplugin` 前，必须先通过 `ZFlashKit` / `ZFlashCli revert` 恢复至原厂 `state=empty`。** 刷机风险由用户自行承担，详见[免责声明](#免责声明)与 [NOTICE.md](NOTICE.md)。

---

## 插件分项介绍

### 插件 1：C15 / C30 14-bit RAW 预拍摄（`V1.1`）

- **状态与获取：** **已真机实测通过**；独立预拍包与 `V1.1 + v18` 合体包位于 [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)（源码位于 `src/a2/`、`tools/build_a2.py`）。
- **核心能力：**
  - 原厂 Z50II C1.03 的 C15 / C30 仅支持 JPEG；刷入 `V1.1` 后在 **C15（15 fps）** 与 **C30（30 fps）** 下直接输出 **14-bit TicoRAW HE 原生 `.NEF`**（支持预拍 `d3` `0.3 / 0.5 / 1.0 s`，其余模式 100% 透传原厂）。
  - 写入完整预览槽（`subIFD0` / `subIFD2`）支持机内回放放大，并补全带合法 CRC-16 的 `0xC7D5` 字段，**Adobe Camera Raw 原生直开**。
  - **无表 5 钩子架构**：`1,752 B` 纯净载荷驻留 `0x401AC000`（`.data/.bss/.got = 0`），直接复用原厂 `Pool 0x3E` 与 DCF 写卡器；实测 `DSC_9179.NEF` 覆盖 15,394 个连续 14-bit 灰度级。
- **使用提示与离线扩展：**
  - RAW 固定为 HE（`3.0 bpp`，单帧码流约 `7.8 MB`）；在 `U1 / U2 / U3` 使用前请先在菜单开启预拍摄时长（如 `1 s`）。
  - `src/a2/` 中另含实验性 `V1.2`（`a2_pre_count` 扩展至 C15 `3 s` / C30 `2 s`），**仅通过离线 32/32 Unicorn 仿真、尚未真机实测**，不包含在预编译包内。
- **技术文档：** [docs/a2-precapture.zh-CN.md](docs/a2-precapture.zh-CN.md)

---

### 插件 2：四模平滑电量百分比 HUD（`v19` / 旧版 `v18`）— *尝鲜参考*

- **状态与获取：**
  - **`v19`（推荐，最新优化版）：** 独立洁净室 `.zplugin` 可直接在 **[GitHub Releases](../../releases)** 下载（源码见 `tools/build_battery_v19.py`）。
  - **`v18`（旧版基线）：** 已真机四模显示验证通过，封版独立包位于 [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)（源码见 `tools/build_battery_v18.py`）。
- **核心能力：**
  - 驻留 `0x401A0000`，将 **拍照 LCD / 拍照 EVF / 录像 LCD / 录像 EVF**（view `0x15..0x18`）的原 5 格电池图标原地替换为平滑 **`XX%`** 百分比（不遮挡 `[ 8.8k ]` 与 `[43m41s]`），含正常 / 高亮 / 充电 / 低电红字配色。
  - **`v19` 相比 `v18` 的改进：**
    1. 将 `0%` 截止电压抬升至 **`6500 mV`**（11 点 LUT：`[6500, 6860, 7080, 7170, 7250, 7330, 7420, 7550, 7720, 7910, 8150]` mV），更贴合 EN-EL25a 实际红电阈值；
    2. 强化连拍/录像抗跌压滤波（慢速 EMA `asr #8` + 16 帧降格滞回）；
    3. 负载回稳（`filt_pct - disp_pct >= 3`）时支持每 20 帧 **`+1%` 平滑回弹**。
- **精度说明：** 原厂 `BatteryCheckService` 仅暴露端电压（`F3EC`）而非库仑计百分比，受负载压降、低温与电芯差异影响，读数以**定性/尝鲜参考**为主；若只需稳定的 RAW 预拍，请单独刷入预拍 `V1.1`。
- **技术文档：** [docs/battery-pct-hud.zh-CN.md](docs/battery-pct-hud.zh-CN.md)

---

### 插件 3：机内免重启鸟类模型热切（`v1.3` 纯洁净室包）

- **状态与获取：** 纯洁净室热切引擎（`src/hotswap/`，驻留 `0x401B0000`，`4,344 B`）由 `tools/build_hotswap_cleanroom.py` 构建，**不含任何内嵌模型权重与未修改原厂字节**。因热切 HUD 在空闲时自动还原至 `0x401A0000` 电量显示，**[GitHub Releases](../../releases)** 提供两个可直接刷入的纯洁净室组合包：
  - **洁净室 3 合 1（推荐）：** `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-E75.zplugin`（`V1.1` 预拍 + `v19` 电量 + 热切引擎）
  - **洁净室最小热切包：** `Z50II-C103-CleanRoom-BattV19-HotSwap3P-E75.zplugin`（`v19` 电量 + 热切引擎）
- **热切操作与 HUD 反馈：**
  - 非半按快门时按住 **`AE-L/AF-L + ISO`**，载荷通过 `FILESRV` RPC 从 SD 卡根目录流式校验 `Z8M1` 头与 CRC-32 并直接覆写 DRAM `0x0A0124C0B0`（带无锁提交门与异常自动回退 NOR 机制）。
  - 冷启动第一下直接切入 `E7.5-preview`，按 **`E5:5 → V2:2 → V0:S → E5:5`** 循环，松手自动还原为 `v19` 电量 `%` 显示；**随时断电重启即可恢复 NOR 内原厂鸟类模型**。
- **SD 卡新模型自行部署与权重来源（必填）：**
  - 本仓库及 Releases **不分发**任何 `.BIN` 模型权重。请从对应上游仓库自行获取模型（按 `Z8M1` 格式封装），放入 **SD 卡根目录**：
    - `PCNNP744_E75_PREVIEW.BIN` — `E7.5-preview`（HUD 显示 `E5:5`），来源：**[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)**（相关神经对焦研究见 **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**）
    - `PCNNP744_V2.BIN` — `v2 天空` 高召回（HUD 显示 `V2:2`），来源：**[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)**（YCX81 & RdWing）
    - `PCNNP744_V0.BIN` *（可选）* — 原厂 C1.03 基准（HUD 显示 `V0:S`）；**若不放置，按第 3 下会自动直接从相机 NOR 恢复原厂鸟类模型（显示 `V0:S`）并继续正常循环**，无需重启也不卡死。

---

### 插件 4：EXPEED 7 拍鸟 PDAF 全框宽优化（`v1.4` 纯洁净室包）

- **状态与获取：** **已实机验证并通过 20/20 Unicorn ARM64 门控测试**；预编译包位于 [`releases/v1.4-cleanroom-pdaf-20261223/`](releases/v1.4-cleanroom-pdaf-20261223/RELEASE-README.md)（构建脚本：`tools/build_pdaf_opt.py`）：
  - **洁净室 4 合 1（经典轻量化）：** `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-PdafFullWidth-v1.4.zplugin`（`39,129 B`，17 单元）
  - **独立 PDAF 优化包：** `standalone/Z50II-C103-CleanRoom-PdafFullWidth-v1.4.zplugin`（仅 **`493 B`**，1 个 NOR 单元 `unit 224`）
- **核心能力（致谢 [Tony-Liu217](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)）：**
  1. **防细枝拉前 + 防宽框背景拉穿**：将 `col_span >= 3` 全框宽统一交由原厂 `PairClu (0x40E0CEB0)` 两格抱团共识均值处理；
  2. **竖拍远景小鸟眼保护**：竖拍眼高门限由 `#0xC0 (192)` 放宽至 `#0x60 (96)`；
  3. **眼-头一致性门控放宽 2×**：`#0x15E00 → #0x2BC00`，防止大头框蹭到前景树枝/背景时一票否决干净的鸟眼框。
- **源码级进阶扩展（不分发上游二进制）：** `src/hotswap_live_bb/` 另提供实机验证通过的 **Core 2 Slot 36 `576×384` 双 NPU 实时融合**与 **`AFInfo2[12..59]` 64 槽连拍零错帧 EXIF 黑匣子**纯源码及零依赖解码器 `tools/decode_v37_exif_bb.py`（详见 [docs/expeed7-pdaf-and-exif-bb.zh-CN.md](docs/expeed7-pdaf-and-exif-bb.zh-CN.md)）。

---

### 插件 5–7：长焦图文全能套件、三行 `i` 菜单与 `v4.3.0` 洁净室合集（最新推荐）

- **状态与获取：** 预编译 **[`Z50II-C103-CleanRoom-v4.3.0.zplugin`](../../releases/tag/v4.3.0)**（`539,386 B`，`47 x 64 KiB` NOR 扇区，SHA-256 `7cdf39eb9da9ffaae56345a8eaa78224cd63fff38892ad11d9424473a466fa7c`）整合了 `V1.1/V1.2`、`v19`、`v1.4` PDAF、`v3.9.2` 拍鸟 AF、`v4.1.4` 三行 `i` 菜单以及 `v4.3.0` 全部修复，严格通过三零合规审计（`0 B` 未修改原厂字节、`0 B` 模型权重、`0 B` ELF#2）。
- **`v4.3.0` 核心更新：**
  - **拍鸟热切 SD 读取修复（`v4.3-A`）：** 移除实机 FileService 报错的多余 1 字节 EOF 试读，改为 64 B 头部校验 + 单遍 `24 x 64 KB` 流式加载至 `HS_BODY_VA`（`0x0A0124C0B0`）。洁净室包在 `i` 菜单与热键中提供 3 个 SD IPU 模型（均源自 [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)；需 ELF#2 的 `V2联合` 仅限本地完整自建）。基于 `aoyukkk/forest-bird-af` 公开集同管线实测建议：**林鸟杂枝防误报切 `V5.1`**（`PCNNP744_V0.BIN`，Hard 留出 `Test 80` `36.63` vs 原厂 `18.21`，勿拍飞板）、**中近距重眼点切 `V4_CAL`**（`PCNNP744_E75_PREVIEW.BIN`，眼点 `49.0%`、空水误报 `2.7%`，勿拍飞板）、**飞板与远距小鸟切 `RADAR1`**（`PCNNP744_V2.BIN`，FlowBIF-v5 `STGU-125` `49.12` vs 原厂 `38.23`，空水误报 `18.8%` 低于原厂 `24.5%`）。
  - **视频 N-Log EVF View Assist 修复（`v4.3-B`）：** 撤销 2 处共享钩子并安装 4 处专用分支/Dirty 钩子（`0x401D5000`，`2,064 B`），开启 EVF View Assist 后切回 Photo M 档无残留假色。
  - **不进入待机开关（`v4.3-C`）+ 独立 `R3[4]` 图标（`icon_patch`）：** 照片 `i` 菜单新增 `R3[4]`（`不进入待机`，`492 B` @ `0x401CF000`，`Word4` bit 11 带 CRC-8 断电持久化），配套独立 `64x38` 图标 `0x7028` / 控件 `0x2559`（LCD 与 EVF 双屏）。
  - **完整继承 `v4.1.4` 与 `v3.9.2`：** 保留原厂风三行 `i` 菜单（实键/拨盘/触摸）、副厂长焦 HUD 修复、SNOR 掉电持久化、Multi-Log + View Assist + 高 ISO 降噪解锁、Gyroflow 200 Hz 陀螺仪、码率/方向、7 字 PDAF 与 5 处拍鸟 AF 钩子。
- **完整发布说明与 SD 模型对照表：** [`releases/v4.3.0-cleanroom-20270102/RELEASE_NOTES_v4.3.0.md`](releases/v4.3.0-cleanroom-20270102/RELEASE_NOTES_v4.3.0.md)

---

## 环境要求与安装 / 一键恢复原厂

### 准备条件
- **相机：** Nikon Z50II，已升级至官方 **C1.03** 固件。
- **刷机工具：** **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)**（Windows 11 / macOS 12+ 桌面工具，[anyz.cam](https://anyz.cam)）+ 一张 SD 存储卡（高级用户亦可用 `ZFlashCli`）。

### 可直接下载的预编译纯洁净室 `.zplugin` 包
以下包均含 **`0` 字节未修改原厂固件**、**`0` 字节第三方权重**与 **`0` 字节 ELF#2**，可直接下载刷入：
- **全能 `v4.3.0` 洁净室合集（最新推荐）：** [`Z50II-C103-CleanRoom-v4.3.0.zplugin`](../../releases/tag/v4.3.0)（`539,386 B`，47 单元；三行 `i` 菜单、单遍 SD 拍鸟热切、N-Log EVF 修复、`R3[4]` 不进入待机、Gyroflow、Multi-Log、预拍、PDAF 与拍鸟 AF 钩子）
- **上一代全能 `v4.1.4` 洁净室包：** **[`v4.1.4` Release](../../releases/tag/v4.1.4)**
- **拍鸟 AF `v3.9.2` 洁净室包：** **[`v3.9.2` Release](../../releases/tag/v3.9.2)**
- **洁净室 4 合 1 / 独立 PDAF（`v1.4`）：** [`releases/v1.4-cleanroom-pdaf-20261223/`](releases/v1.4-cleanroom-pdaf-20261223/RELEASE-README.md)（4 合 1 `39,129 B` / 独立 PDAF `493 B`）
- **历史轻量化组合与独立包（`v1.3` / `v19` / `v1.1`）：** **[GitHub Releases](../../releases)** 与 [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)（独立 `V1.1` 预拍 `6,444 B` / 独立 `v19` 电量 HUD）

### 方式一：使用 ZFlashKit 图形界面安装与恢复（推荐）
1. **准备存储卡：** 将相机 SD 卡插入电脑，按 ZFlashKit 提示自动写入服务引导文件。
2. **进入 SAPP 服务模式：** SD 卡插回相机，关机状态下按住 **Picture Control + AE-L/AF-L + 快门全按 ~2 秒** 开机。
3. **安装插件：** USB 连接相机，在 ZFlashKit 中选择 `.zplugin`（**若已有旧插件处于激活态，必须先点击 Revert 恢复原厂再装新包**），点击 **Install**。
4. 断电重启相机即可使用；随时按同样方式进入 SAPP 点击 **Revert / Remove** 一键恢复原厂 C1.03。

### 方式二：高级 / 命令行模式（`ZFlashCli`）

<details>
<summary>展开手动 <code>ZFlashCli.exe</code> 命令行操作</summary>

```powershell
# 写前门禁检查（必须确认 state=empty 后再安装）
ZFlashCli.exe --tty COM6 hello
ZFlashCli.exe --tty COM6 history
ZFlashCli.exe --tty COM6 nor-id    # 应为 JEDEC c8:68:1b
ZFlashCli.exe --tty COM6 nor-stat  # 应为 geometry=00010000 (64 KiB), poisoned=0

# 安装 .zplugin
ZFlashCli.exe --tty COM6 upload  <your-plugin.zplugin>
ZFlashCli.exe --tty COM6 check
ZFlashCli.exe --tty COM6 install
ZFlashCli.exe --tty COM6 history   # 确认 ACTIVE, revertable=yes

# 随时一键回退原厂
ZFlashCli.exe --tty COM6 revert
ZFlashCli.exe --tty COM6 history   # 确认 state=empty
```

</details>

---

## 测试与验收状态

| 归属插件 | 检查项 | 结果 |
|---|---|---|
| **预拍摄 `V1.1`** | `verify_a2_map.py` + `tests/test_a2_unicorn_b2.py`（27 项 Unicorn 仿真） | **通过 (27/27)** |
| **预拍摄 `V1.1`** | Z50II 真机 C15（`AUTO`/`U2` 1 s）& C30（1 s）`.NEF`、机内放大、ACR 直开、14-bit（15,394 级） | **实机通过** |
| **预拍摄 `V1.2`** | `test_v12_unicorn.py`（`a2_pre_count` C15 3 s / C30 2 s — 离线实验） | **仅离线通过 (32/32)** |
| **电量 `v18` / `v1.1`** | Z50II 真机四模显示 + `V1.1 + v18` 合体刷写（13 单元、`13/13` 回读 `diff = 0`） | **已封版实机通过** |
| **纯洁净室热切 + `v19`** | `src/hotswap/` 编译门禁（`.data/.bss/.got = 0`、`0` relocations）+ 双向回放校验 | **离线通过 (`apply_sim: PASS`)** |
| **`v3.9.2` 拍鸟 AF（`src/af_step1/` + Slot 36/37 + E7AT v5）** | Capstone（`0` FP/SIMD/LLSC/重定位）+ Unicorn（**97/97**）+ `Z50II-QEMU` 冷启/双屏/菜单/单拍/C15 `18` HE NEF | **全部通过 (97/97 + QEMU + 真机实测)** |
| **`v4.1.4` 长焦全能 + 三行 `i` 菜单 + SNOR 持久化** | Unicorn（**11/11**）+ `Z50II-QEMU` 关机冷重启与 LCD/EVF 双屏视觉终审 | **通过 (11/11 + QEMU)** |
| **`v4.3.0` 洁净室全能合集（`Z50II-C103-CleanRoom-v4.3.0.zplugin`）** | 三零审计（`0` 原厂字面量 / `0` 权重 / `0` ELF#2）+ Unicorn（**5/5**）+ WSL `Z50II-QEMU` LiveView / 照片 `i` 菜单 / `R3[0]` / `R3[4]`（`0x7028`）冒烟（`NACK=0`、`UNMODELLED=0`） | **通过 (5/5 + QEMU + 三零合规)** |

详见 [CHANGELOG.md](CHANGELOG.md)（含 Boot Auto-B6、Core 2 Slot 37 `BIRDNP_V2` 分片防卡顿调度 + `150 ms` 冷却/`300 ms` 按键让路、5 处鸟类 AF 钩子 `#4/#5/#7/#8/#16` 与 `Shadow-S1+G` 护栏，以及 `tools/decode_v39_exif_e7at.py`）。

---

<details>
<summary>开发者与离线源码构建（需自备本地 C1.03 固件与工具链）</summary>

如需从源码重新编译洁净室 `.zplugin`，或本地构建包含单点 AF / 动态区域 AF (S/M/L) 与 EXPEED 7 内嵌模型升级的完整组合包（详见 [docs/af-singlepoint-dyn-models.zh-CN.md](docs/af-singlepoint-dyn-models.zh-CN.md)），需具备 Python 3.10+（`unicorn`、`keystone-engine`、`capstone`）、WSL（Ubuntu）`aarch64-linux-gnu-gcc-14` 及本地原厂 `eg2295_0103d0.bi`（已被 `.gitignore` 忽略）：

```sh
# 1. 洁净室基础模块与纯热切包
python tools/verify_a2_map.py --eg /path/to/eg2295_0103d0.bi
python tools/build_a2.py --eg /path/to/eg2295_0103d0.bi --out build/a2
python tools/build_battery_v18.py --eg /path/to/eg2295_0103d0.bi --out build/v18/eg-batt-icon-v18.bi
python tools/build_battery_v19.py --eg /path/to/eg2295_0103d0.bi --out build/v19/eg-batt-icon-v19.bi
python tools/build_combo.py --eg /path/to/eg2295_0103d0.bi --out build/combo
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode batt-hotswap --out build/hotswap_cleanroom_batt
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom-3in1 --out build/hotswap_cleanroom_3in1

# 2. v3.9.2 统一压制脚本（纯洁净室版 / 本机满血自建版）
# 2a. 压制纯洁净室 .zplugin（V1.1 预拍 + v19 电量 + 7 字 PDAF + 5 处鸟类 AF 钩子 + 热切 + E7AT v5 黑匣子）
python tools/build_v39_2.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom --out build/v39_2_cleanroom

# 2b. 本机自建满血版（额外合入用户自备的 YCX81/z8-extended ELF#2 Core 2 Slot 36/37 与可选 ROM 高召回 V2）
python tools/build_v39_2.py --eg /path/to/eg2295_0103d0.bi --mode full --z8-extended /path/to/z8-extended --bird-v2 /path/to/PCNNP744_V2.BIN --out build/v39_2_full

# 2c. v4.1.x 本机自建完整版（基于公开 Release 的 CleanRoom-v4.1.4.zplugin，叠加用户自备上游权重/ELF#2/竞技场，仅供个人自用、切勿二次分发）
#     --z8-arena /path/to/arena_v35.bin：可选，启用单点主体识别 + 动态区域 AF S/M/L（South-Bridge/z8-single-point-subject-detection）
python tools/build_v41_2_full.py \
  --eg /path/to/eg2295_0103d0.bi \
  --cleanroom-zplugin /path/to/Z50II-C103-CleanRoom-v4.1.4-Telephoto-Log-Gyro-iMenu-Persist.zplugin \
  --z8-extended /path/to/z8-extended \
  --e7-models /path/to/expeed7-models \
  --bird-v2 /path/to/PCNNP744_V2.BIN \
  --z8-arena /path/to/arena_v35.bin \
  --out build/v41_4_local_full

# 3. 旧版完整本地构建（v3.2）
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --batt v19 --hotswap --ipu-keys 740,744,754 --bird v4 --out build/v32 --emit-zplugin Z50II-C103-COMBO-v3.2-PreCapV11-BattV19-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754-HotSwap3P-E75.zplugin

# 4. 离线回归校验
python tests/test_a2_unicorn_b2.py
python tests/test_dynappend_unicorn.py
python tests/test_af_combo_verify.py
```

</details>

---

## 免责声明

本项目为非官方独立研究项目，**与尼康公司（Nikon Corporation）及 Adobe Inc. 无任何隶属、授权或背书关系**。"Nikon" 和 "Z50II" 为尼康公司商标，"Adobe Camera Raw" 为 Adobe Inc. 商标，上述商标仅用于说明兼容性。

本仓库及 GitHub Releases **不包含**任何尼康固件、解密或修改后的 `.bi` 镜像、NOR 扇区备份、实拍 `.NEF`/`.DNG` 文件、第三方模型权重 `.BIN`，**亦不包含任何加密密钥、漏洞利用或固件解密工具**。发布的洁净室 `.zplugin` 仅为 SAPLUGIN v6 差分补丁（只含新增/修改字节、目标偏移与 CRC-32/SHA-256 校验值，不含任何未修改的原厂固件副本）。用户需自备相机，并自行确保遵守所在司法辖区的著作权与互操作性相关法律法规。

本软件按**“现状”（AS IS）提供，不附带任何明示或暗示担保**；刷写 NOR 补丁可能导致保修失效，并存在数据丢失、存储卡损坏或机器故障风险，请勿用于无法承担故障风险的设备。

---

## 致谢

本项目得益于尼康开源社区众多研究者与项目维护者的无私分享与工具支持，在此谨致以诚挚感谢：

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** — 提供了无表 5 钩子 A2 预拍摄生命周期架构（`mark` / `keep` / `re-store` / `fill` / `release`）的核心思路。
- **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** — 提供了单点 AF 主体侦测竞技场、双框共存桩及 `06-dynamic-area.md` 动态区域 AF 研究成果。
- **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)（YCX81 & RdWing）** 与 **[YCX81/z8-extended](https://github.com/YCX81/z8-extended)** — 感谢提供重新训练的 EXPEED 7 主体侦测 IPU 权重（`PCNNP744_V5_1/RADAR1/V4/V3/V2.BIN`、`PCNNP740.BIN`、`PCNNP754.BIN`）、Core 2 Slot 36/37 扩展架构（`BIRD_V4L_576_V1` / `BIRDNP_V2`）及评测工具。
- **[aoyukkk/forest-bird-af](https://github.com/aoyukkk/forest-bird-af)** — 衷心感谢开源林鸟与飞板离线评测基准（Benchmark 500 Hard、Benchmark 1500 `v2-HQ` 品牌中立 SAM 2.1 重标与 `hierarchical-af-ap-v1` 三级 AF AP、FlowBIF-v5 Open 40 `STGU-125` 飞板视频赛道），为 Z50II `v4.3.0` SD 鸟类模型的场景化选型提供了客观、可复现的量化依据。
- **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** 与 **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)** — 衷心感谢新模型开发者 **NNIIYYYX** 与 **KFusen** 持续训练与分享新一代 EXPEED 7 鸟类识别预览模型（`PCNNP744_E75_PREVIEW.BIN`）及神经对焦研究成果，让 Z50II 也能通过 SD 卡免重启热切体验前沿识别能力。
- **[Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)** — 提供了尼康 EXPEED 7 拍鸟连拍微脱焦实测与对焦遥测机理分析参考。
- **[BCLWC/Z502-Patch](https://github.com/BCLWC/Z502-Patch)** — 提供了 Z50II 原生双语菜单注入、镜头焦距/距离 HUD、ICM-42605 200 Hz 陀螺仪（Gyroflow `.MOV` / `.gcsv`）、视频码率倍率与 `tkhd` 旋转矩阵等长焦拍摄核心模块参考。
- **[QHXWL/zf-mods](https://github.com/QHXWL/zf-mods)**、**[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** 与 **`QHXWL/zf-battery`** — 提供了 Multi-Log（`N-Log / S-Log3 / Log3G10` + View Assist + 高 ISO 降噪解锁）、Open Gate 底边 16 行描述符修复思路、TicoRAW CBR 长度估算、Adobe Camera Raw `0xC7D5` 兼容字段、`SubIFD` 预览槽结构，以及原生 HUD 电量百分比显示设计参考。
- **[Wayne-u/z52-fxcore](https://github.com/Wayne-u/z52-fxcore)** — 提供了同代 EXPEED 7 SNOR 断电持久化机制、FXCore ABI v3 常驻加载器与热补丁架构、USB/PTP 实时调试工具链及 H.265 3:2 Open Gate 移植参考。
- **[GoldJohnKing/z8-modfusion](https://github.com/GoldJohnKing/z8-modfusion)** — 提供了多模块无冲突整合、模型组合验证与开源许可合规分发实践参考。
- **[WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra)** — 提供了尼康 Z 系列无侵入扩展框架与社区底层研究基础。
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** — 尼康 Z 系列固件研究与补丁工具链基础设施参考。
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)**（`ZFlashCore`）与 **[AnyZcam/zplugin-examples](https://github.com/AnyZcam/zplugin-examples)** — 提供了 SAPLUGIN v6 `.zplugin` 差分包规范、SAPP 服务引导与一键图形化安装/恢复工具。

---

## 许可证

本项目源代码、构建脚本与洁净室补丁包采用 **GNU Affero General Public License v3.0 or later（[AGPL-3.0-or-later](LICENSE)）** 协议，要求保留版权与署名声明、保持同协议开源，并在分发或通过网络服务向用户提供修改版本时公开完整对应源码（Complete Corresponding Source）。

- 外部刷写工具 `ZFlashKit` / `ZFlashCore`（`CC BY-NC-SA 4.0`）仅作为独立外部工具使用，其代码未合入、未静态链接或捆绑于本仓库内。
- 上游致谢、各参考仓库协议边界与固件版权声明见 [NOTICE.md](NOTICE.md)。
