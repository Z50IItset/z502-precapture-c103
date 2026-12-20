<p align="right"><a href="README.md">English</a> | <b>简体中文</b></p>

# z502-precapture-c103 — Nikon Z50II (C1.03) 开源固件增强插件套件

适用于 **Nikon Z50II 原厂固件 C1.03**（`eg2295_0103d0.bi`）的持久化 NOR 固件补丁（`.zplugin`，SAPLUGIN v6，通过 **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** / SAPP 一键刷入与恢复原厂）与纯源码构建工具链。

本仓库包含 **4 个互不冲突的功能插件**（均严格隔离在不同 NOR 零洞，可按需单装或合体构建）：

| 插件 | 模块版本 | 获取方式 | 实机状态 | 一句话说明 |
|---|---|---|---|---|
| **1. C15 / C30 14-bit RAW 预拍摄** | **`V1.1`** *(实验 `V1.2`)* | **直接下载预编译包**（`releases/`，无需 `.bi`） | **实机通过** | C15/C30 输出原生 14-bit `.NEF` + ACR 直开 |
| **2. 四模电量百分比 HUD** | **`v19`** *(旧版 `v18`)* | **直接下载预编译包**（`v19` 在 [Releases](../../releases)，无需 `.bi`） | `v18` 显示通过 / `v19` 待更多实拍反馈 | 拍照/录像 LCD+EVF 原电池位显示 `XX%`，`v19` 抗跌压 |
| **3. 单点 + 动态 AF & EXPEED 7 模型** | 集成于 **`v2.0`** | **本地源码构建**（需自备 `.bi`） | **实机通过** | 单点双框 + 动态 S/M/L 主体侦测 + 升级 `744 V4 / 740 / 754` |
| **4. 机内免重启三档鸟类热切** | 纯洁净室包 / **`v3.2`** | **纯洁净室热切包在 [Releases](../../releases)**（无需 `.bi`）或本地构建 `v3.2` + **SD 卡自部署模型** | `apply_sim: PASS`（待实拍反馈） | 按住 `AE-L/AF-L + ISO` 免重启切换 `E5:5 → V2:2 → V0:S` |

> [!NOTE]
> **没有原厂 `eg2295_0103d0.bi` 能用哪些插件？**
> 只要相机本身已升级到官方 **C1.03**，电脑端**完全不需要** `eg2295_0103d0.bi` 即可直接下载刷入所有纯洁净室 `.zplugin`：**插件 1（`V1.1` 预拍）**、**插件 2（`v19`/`v18` 电量 HUD）** 以及 **插件 4 的纯洁净室热切包**（`BattV19 + 热切` 或 `V1.1 预拍 + BattV19 + 热切` 3 合 1；热切用的 `.BIN` 模型仍需自行放进 SD 卡根目录）。仅 **插件 3（单点/动态 AF + 内嵌升级模型）** 与 **完整 `v2.0`/`v3.2` 本地重编译**需要自备 `eg2295_0103d0.bi`。
>
> **版本编号速览（模块版本 vs 合体包版本）：**
> - **单模块版本**：预拍摄为 `V1.1`（离线实验 `V1.2`）；电量 HUD 为 `v18` → **`v19`**；纯洁净室热切包由 `tools/build_hotswap_cleanroom.py` 生成。
> - **合体包版本**：**`v1.1`**（预拍 `V1.1` + 电量 `v18`，已封版预编译）→ **`v2.0`**（5 合 1：叠加单点/动态 AF + IPU 模型，本地构建）→ **`v3.2`**（6 合 1：电量升 `v19` + 叠加三档鸟类热切，本地构建）。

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
  - **`v19`（推荐，最新优化版）：** 独立洁净室 `.zplugin` 可直接在 **[GitHub Releases](../../releases)** 下载（`0` 字节原厂固件与第三方权重，源码见 `tools/build_battery_v19.py`），亦已集成进 `v3.2` 合体构建器。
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

### 插件 3：单点 AF + 动态区域 AF (S/M/L) + EXPEED 7 模型升级（`v2.0` 本地构建）

- **状态与获取：** **`v2.0` 5 合 1（91 NOR 单元）已真机实测通过**。因依赖外部上游二进制与权重，为严守 `AGPL-3.0-or-later` 与版权边界，**不提供预编译包**，请通过 `tools/build_af_combo.py` 在本地构建。
- **核心能力：**
  - **单点 AF 主体侦测 + 双框共存（`0x401E4000`）：** 重定位移植自 **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)**（`arena_v35.bin`），`AF-C + 单点 AF` 下同时显示原生单点框与主体/眼部白框。
  - **动态区域 AF (S/M/L) 主体侦测（`0x401E5DC0`）：** 洁净室原创汇编 `src/af/dynappend.S` + `D1..D6` + `S1` mode-2 放行；实机保留原生动态框与周围辅助点，**`S`/`M` 锁眼部小框，`L` 显示头/身大框**。
  - **EXPEED 7 IPU 模型升级：** 权重来自 **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)**（YCX81 & RdWing），精选替换 **鸟类 `PCNNP744_V4`**（姿态均衡，误报较原厂降 `11.1×`，可选 `V3`/`V2`）、**动物 `PCNNP740`**、**飞机 `PCNNP754`**；人物（`700`）、车辆（`750`）与自动模式 NeuPro-S 保持 100% 原厂不变。
- **技术文档：** [docs/af-singlepoint-dyn-models.zh-CN.md](docs/af-singlepoint-dyn-models.zh-CN.md)

---

### 插件 4：机内免重启三档鸟类热切（纯洁净室热切包 / `v3.2` 6 合 1）

- **两种获取方式：**
  - **方式 A — 纯洁净室热切包（推荐给无 `.bi` 用户，[GitHub Releases](../../releases) 直接下载）：** 由 `tools/build_hotswap_cleanroom.py` 生成，**不含 `arena_v35.bin` 与任何内嵌模型权重**（`0` 字节未修改原厂固件）。因热切 HUD 在空闲时尾跳至 `0x401A0000` 电量模块，提供两个组合：`Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-E75.zplugin`（`V1.1` 预拍 + `v19` 电量 + 热切引擎，3 合 1）与 `Z50II-C103-CleanRoom-BattV19-HotSwap3P-E75.zplugin`（仅 `v19` 电量 + 热切引擎）。
  - **方式 B — `v3.2` 6 合 1 完整版（本地构建）：** 在 `v2.0`（单点/动态 AF + 内嵌升级模型）基础上升级 `v19` 电量并叠加 `src/hotswap/` 载荷（`0x401B0000`，`3,968 B`），已通过 **`apply_sim: PASS`** 与源码逐字节复现验证（`4,228,191 B`、`363` records、`94` 单元、`SHA-256: 57a91496...`），需通过 `tools/build_af_combo.py --batt v19 --hotswap` 本地构建。
- **热切操作与 HUD 反馈：**
  - 非半按快门时按住 **`AE-L/AF-L + ISO`**，载荷通过 `FILESRV` RPC 流式校验 `Z8M1` 头与 CRC-32 并直接覆写 DRAM `0x0A0124C0B0`（带无锁提交门与异常自动回退 NOR 机制）。
  - 冷启动第一下直接切入 `E7.5-preview`，按 **`E5:5 → V2:2 → V0:S → E5:5`** 免重启循环，松手自动还原为 `v19` 电量 `%` 显示。
- **SD 卡新模型自行部署与权重来源（必填）：**
  - 本仓库及 Releases **不分发**任何 `.BIN` 模型权重。请从下方对应上游仓库自行获取模型（并按 `Z8M1` 格式封装），在 **SD 卡根目录仅保留以下 3 个文件**（删除旧 `PCNNP744_V4.BIN` / `PCNNP744_V3.BIN`）：
    - `PCNNP744_E75_PREVIEW.BIN` — `E7.5-preview`（HUD 显示 `E5:5`），来源：**[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)**（相关神经对焦研究见 **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**）
    - `PCNNP744_V2.BIN` — `v2 天空` 高召回（HUD 显示 `V2:2`），来源：**[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)**（YCX81 & RdWing）
    - `PCNNP744_V0.BIN` — 原厂 C1.03 基准（HUD 显示 `V0:S`），来源：从用户自备的原厂 Z50II C1.03 固件 `eg2295_0103d0.bi`（`PCNNP 744`，`0x423400B0`）中本地提取（无 `.bi` 时可只放前两个模型，断电重启即可恢复 NOR 内原厂鸟类模型）
- **技术文档：** [docs/af-singlepoint-dyn-models.zh-CN.md](docs/af-singlepoint-dyn-models.zh-CN.md#5-机内免重启三档鸟类热切v320x401b0000)

---

## 环境要求与安装 / 一键恢复原厂

### 准备条件
- **相机与固件：** Nikon Z50II 原厂 **C1.03**（若仅刷预编译纯洁净室 `.zplugin`，**电脑端无需自备 `eg2295_0103d0.bi`**；仅本地构建时需要 SHA-256 为 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8` 的原厂 `.bi`）。
- **刷机工具：** **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)**（Windows 11 / macOS 12+ 桌面工具，[anyz.cam](https://anyz.cam)）+ 一张 SD 存储卡（高级用户亦可用 `ZFlashCli`）。
- **本地重编译（仅自行构建 `v2.0` / `v3.2` 或重编洁净室包时需要）：** Python 3.10+（`unicorn`、`keystone-engine`、`capstone`）、WSL（Ubuntu）`aarch64-linux-gnu-gcc-14` 及本地自备原厂 `eg2295_0103d0.bi`。

### 可直接下载的预编译纯洁净室 `.zplugin` 包（无需 `eg2295_0103d0.bi`）
以下包均含 **`0` 字节未修改原厂固件**、**`0` 字节 `arena_v35.bin`** 与 **`0` 字节第三方权重**，可直接下载刷入：
- **洁净室 3 合 1（`V1.1` 预拍 + `v19` 电量 + 纯热切引擎，推荐）：** `Z50II-C103-CleanRoom-PreCapV11-BattV19-HotSwap3P-E75.zplugin`（前往 **[GitHub Releases](../../releases)** 下载；热切模型需自行放 SD 卡）
- **洁净室最小热切包（`v19` 电量 + 纯热切引擎）：** `Z50II-C103-CleanRoom-BattV19-HotSwap3P-E75.zplugin`（前往 **[GitHub Releases](../../releases)** 下载；热切模型需自行放 SD 卡）
- **独立电量包 `v19`（最新抗跌压版）：** `Z50II-C103-Battery-Icon-Pct-AllProfiles-v19.zplugin`（前往 **[GitHub Releases](../../releases)** 下载，9 单元）
- **封版 `v1.1` 合体包（`V1.1` 预拍 + `v18` 电量）：** [`releases/v1.1-combo-c15c30-battv18-20261215/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)（`23,566 B`，13 单元）
- **封版独立预拍包（仅 `V1.1`，保留原厂电池图标）：** `releases/v1.1-combo-c15c30-battv18-20261215/standalone/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30.zplugin`（`6,444 B`，5 单元）
- **封版独立电量包（旧版 `v18`）：** `releases/v1.1-combo-c15c30-battv18-20261215/standalone/Z50II-C103-Battery-Icon-Pct-AllProfiles-v18.zplugin`（`17,378 B`，9 单元）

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

## 离线源码构建与回归测试

需在本地自备原厂 `eg2295_0103d0.bi`（已被 `.gitignore` 忽略）：

```sh
# 1. 洁净室基础模块与纯热切包（0 原厂字节、0 arena_v35.bin、0 内嵌权重）
python tools/verify_a2_map.py --eg /path/to/eg2295_0103d0.bi
python tools/build_a2.py --eg /path/to/eg2295_0103d0.bi --out build/a2
python tools/build_battery_v18.py --eg /path/to/eg2295_0103d0.bi --out build/v18/eg-batt-icon-v18.bi
python tools/build_battery_v19.py --eg /path/to/eg2295_0103d0.bi --out build/v19/eg-batt-icon-v19.bi
python tools/build_combo.py --eg /path/to/eg2295_0103d0.bi --out build/combo
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode batt-hotswap --out build/hotswap_cleanroom_batt
python tools/build_hotswap_cleanroom.py --eg /path/to/eg2295_0103d0.bi --mode cleanroom-3in1 --out build/hotswap_cleanroom_3in1

# 2. v2.0 5 合 1（需本地克隆 South-Bridge/z8-single-point-subject-detection 与 YCX81/expeed7-models）
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --ipu-keys 740,744,754 --bird v4 --out build/af_v4 --emit-zplugin Z50II-C103-COMBO-PreCapV11-BattV18-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754.zplugin

# 3. v3.2 6 合 1（Batt v19 + 三档鸟类热切 E5:5/V2:2/V0:S + 单点/动态 AF + 模型升级）
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --batt v19 --hotswap --ipu-keys 740,744,754 --bird v4 --out build/v32 --emit-zplugin Z50II-C103-COMBO-v3.2-PreCapV11-BattV19-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754-HotSwap3P-E75.zplugin

# 4. 离线回归校验（每次修改代码后必跑）
python tests/test_a2_unicorn_b2.py
python tests/test_dynappend_unicorn.py
python tests/test_af_combo_verify.py
```

---

## 测试与验收状态

| 归属插件 / 套件 | 检查项 | 结果 |
|---|---|---|
| **预拍摄 `V1.1`** | `verify_a2_map.py` + `tests/test_a2_unicorn_b2.py`（27 项 Unicorn 仿真） | **通过 (27/27)** |
| **预拍摄 `V1.1`** | Z50II 真机 C15（`AUTO`/`U2` 1 s）& C30（1 s）`.NEF`、机内放大、ACR 直开、14-bit（15,394 级） | **实机通过** |
| **预拍摄 `V1.2`** | `test_v12_unicorn.py`（`a2_pre_count` C15 3 s / C30 2 s — 离线实验） | **仅离线通过 (32/32)** |
| **电量 `v18` / `v1.1`** | Z50II 真机四模显示 + `V1.1 + v18` 合体刷写（13 单元、`13/13` 回读 `diff = 0`） | **已封版实机通过** |
| **AF & 模型 (`v2.0`)** | `tests/test_dynappend_unicorn.py`（3/3 组）+ Z50II 真机 5 合 1（91 单元：单点双框、动态 S/M/L、`744 V4`/`740`/`754`） | **实机通过** |
| **热切 + `v19` (`v3.2`)** | `tests/test_af_combo_verify.py` + `apply_sim` & 纯源码逐字节复现（`4,228,191 B`、94 单元、`SHA-256: 57a91496...`） | **离线通过 (`apply_sim: PASS`)** |

---

## 免责声明

本项目为非官方独立研究项目，**与尼康公司（Nikon Corporation）及 Adobe Inc. 无任何隶属、授权或背书关系**。"Nikon" 和 "Z50II" 为尼康公司商标，"Adobe Camera Raw" 为 Adobe Inc. 商标，上述商标仅用于说明兼容性。

本仓库及 GitHub Releases **不包含**任何尼康固件、解密或修改后的 `.bi` 镜像、NOR 扇区备份、实拍 `.NEF`/`.DNG` 文件、第三方模型权重 `.BIN`，**亦不包含任何加密密钥、漏洞利用或固件解密工具**。发布的洁净室 `.zplugin` 仅为 SAPLUGIN v6 差分补丁（只含新增/修改字节、目标偏移与 CRC-32/SHA-256 校验值，不含任何未修改的原厂固件副本）。用户需自备相机与合法持有的原厂固件，并自行确保遵守所在司法辖区的著作权与互操作性相关法律法规。

本软件按**“现状”（AS IS）提供，不附带任何明示或暗示担保**；刷写 NOR 补丁可能导致保修失效，并存在数据丢失、存储卡损坏或机器故障风险，请勿用于无法承担故障风险的设备。

---

## 致谢

本项目得益于尼康开源社区众多研究者与项目维护者的无私分享与工具支持，在此谨致以诚挚感谢：

- **[RdWing/z63patch](https://github.com/RdWing/z63patch)** — 提供了无表 5 钩子 A2 预拍摄生命周期架构（`mark` / `keep` / `re-store` / `fill` / `release`）的核心思路。
- **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)** — 提供了单点 AF 主体侦测竞技场、双框共存桩及 `06-dynamic-area.md` 动态区域 AF 研究成果（已重定位并适配至 Z50II C1.03）。
- **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)（YCX81 & RdWing）** — 感谢提供重新训练的 EXPEED 7 主体侦测 IPU 权重（`PCNNP744_V4/V3/V2.BIN`、`PCNNP740.BIN`、`PCNNP754.BIN`）与评测基准方法。
- **[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)** 与 **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)** — 衷心感谢新模型开发者 **NNIIYYYX** 与 **KFusen** 持续训练与分享新一代 EXPEED 7 鸟类识别预览模型（`PCNNP744_E75_PREVIEW.BIN`）及神经对焦研究成果，让 Z50II 也能通过 SD 卡免重启热切体验前沿识别能力。
- **[Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization](https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization)** — 提供了尼康 EXPEED 7 拍鸟连拍微脱焦实测与对焦遥测机理分析参考。
- **[QHXWL/zf-burst-precapture](https://github.com/QHXWL/zf-burst-precapture)** 与 **`QHXWL/zf-battery`** — 分别提供了 TicoRAW CBR 长度估算、Adobe Camera Raw `0xC7D5` 兼容字段、`SubIFD` 预览槽结构，以及原生 HUD 电量百分比显示与多输出布局设计的宝贵参考。
- **[GoldJohnKing/z8-modfusion](https://github.com/GoldJohnKing/z8-modfusion)** — 提供了多模块无冲突整合、模型组合验证与开源许可合规分发实践参考。
- **[WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra)** — 提供了尼康 Z 系列无侵入扩展框架与社区底层研究基础。
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)** — 尼康 Z 系列固件研究与补丁工具链基础设施参考。
- **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)**（`ZFlashCore`）与 **[AnyZcam/zplugin-examples](https://github.com/AnyZcam/zplugin-examples)** — 提供了 SAPLUGIN v6 `.zplugin` 差分包规范、SAPP 服务引导与一键图形化安装/恢复工具。

---

## 许可证

本项目源代码、构建脚本与洁净室补丁包采用 **GNU Affero General Public License v3.0 or later（[AGPL-3.0-or-later](LICENSE)）** 协议，要求保留版权与署名声明、保持同协议开源，并在分发或通过网络服务向用户提供修改版本时公开完整对应源码（Complete Corresponding Source）。

- 外部刷写工具 `ZFlashKit` / `ZFlashCore`（`CC BY-NC-SA 4.0`）仅作为独立外部工具使用，其代码未合入、未静态链接或捆绑于本仓库内。
- 上游致谢、各参考仓库协议边界与固件版权声明见 [NOTICE.md](NOTICE.md)。
