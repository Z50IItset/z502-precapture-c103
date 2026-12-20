<p align="right"><a href="README.md">English</a> | <b>简体中文</b></p>

# z502-precapture-c103 — Nikon Z50II C15/C30 14-bit RAW 预拍摄、电量百分比 (`v19`)、单点/动态 AF 与机内鸟类模型热切 (`v3.2`)

适用于 **Nikon Z50II 原厂固件 C1.03**（`eg2295_0103d0.bi`）的持久化 NOR 固件补丁（`.zplugin`，SAPLUGIN v6，通过 `ZFlashKit` / SAPP 一键刷入与恢复）与洁净室源码构建套件。

- **GitHub Releases 洁净室预编译包：**
  - **最新独立电量百分比插件（`v19`）：** 将 `0%` 截止电压抬升至 `6500 mV`、强化连拍/录像抗跌压与平滑回弹，可直接在 [GitHub Releases](../../releases) 下载（`0` 字节原厂固件与第三方权重，`AGPL-3.0-or-later` 纯源码可复现）。
  - **封版 `v1.1` 发布包（[`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)）：** **预拍摄 `V1.1` + 电量 `v18`** 零冲突合体包及各自独立包。
- **纯源码 6 合 1 AF + 机内免重启热切构建器（`v3.2`，`tools/build_af_combo.py` + `src/af/` + `src/hotswap/`）：** 在 `V1.1` + **`电量 v19`** 基础上叠加 **单点 AF 主体侦测**、**动态区域 AF (S/M/L) 主体侦测**、**EXPEED 7 IPU 模型（鸟类 `744 V4`、动物 `740`、飞机 `754`）** 与 **机内免重启三档鸟类热切（`E5:5 → V2:2 → V0:S → E5:5`）**，由用户本地结合自备原厂固件与上游开源仓库合成个人 `.zplugin`，并**自行将新模型部署到 SD 卡根目录** *（本仓库与 Releases 均不托管任何原厂固件、第三方二进制或神经网络权重，见 [NOTICE.md](NOTICE.md)）*。

| 模式 / 功能 | Z50II 原厂固件 (C1.03) | `v1.1` / `v19` *(预编译 Release)* · `v3.2` *(本地构建 + 自部署模型)* |
|---|---|---|
| **C15 / C30**（高速画面捕捉+） | 15 / 30 fps，**仅支持 JPEG**（预拍设置 `d3` `0.3 / 0.5 / 1.0 s`） | **15 / 30 fps 原生 `.NEF`（14-bit TicoRAW HE）**，含完整预览槽（`subIFD0`/`subIFD2`），支持预拍（实测 `AUTO` / `U2` 1 s、C30 1 s），**Adobe Camera Raw 原生直开** |
| **电量百分比** *(尝鲜 / 实验参考)* | 仅 5 格电池图标 | 拍照 LCD/EVF 与录像 LCD/EVF 原电池位替换为**基于电压推算的平滑 `XX%`**（`0..100%`；`v1.1` 含 `v18`，**`v19` 抗跌压独立包可从 Release 获取**并已集成至 `v3.2`） |
| **单点 AF 主体侦测** | 不支持主体侦测 | **单点 AF 主体侦测 + 双框共存** *(经 `tools/build_af_combo.py` 本地构建)* |
| **动态区域 AF (S / M / L)** | 不支持主体侦测 | **动态区域 AF (S / M / L) 主体侦测**且保留原生动态框与辅助点（`S`/`M` 锁眼部小框，`L` 显示头/身大框） *(经 `tools/build_af_combo.py` 本地构建)* |
| **EXPEED 7 对焦模型与热切** | 原厂 C1.03 权重 | 升级 **鸟类（`744 V4`）、动物（`740`）、飞机（`754`）** IPU 模型 + **按住 `AE-L/AF-L + ISO` 免重启热切 `E5:5 → V2:2 → V0:S → E5:5`** *(本地构建，SD 卡模型由用户自行部署)* |

> [!WARNING]
> `.zplugin` 会修改非易失性 SPI NOR 闪存（`64 KiB` 扇区）并以 EL1 最高权限运行。
> 在已有插件 ACTIVE 时叠包刷入、操作失误或固件不匹配都可能导致相机死机或无法开机。
> **严禁叠包：刷入任何新包前必须先 `revert` 回 `state=empty` 原厂态。** 使用风险由用户自行承担，详见[免责声明](#免责声明)与 [NOTICE.md](NOTICE.md)。

---

## `v3.2` 与 `电量 v19` 更新内容

- **电量百分比 HUD 升级至 `v19`（`tools/build_battery_v19.py`）：**
  - 将 `0%` 截止电压抬升至 `6500 mV`（11 点 LUT：`[6500, 6860, 7080, 7170, 7250, 7330, 7420, 7550, 7720, 7910, 8150]` mV），更贴合 EN-EL25a 实拍报警阈值。
  - 优化连拍/录像抗跌压滤波（慢速 EMA `asr #8` + 16 帧降格滞回），并在负载回稳（`filt_pct - disp_pct >= 3`）时支持每 20 帧 `+1%` 平滑回弹。
  - **独立 `v19` 电量显示插件可直接在 GitHub Releases 下载**（100% 洁净室 `AGPL-3.0-or-later` 源码构建，`0` 字节原厂固件与第三方权重，亦可通过 `tools/build_battery_v19.py` 本地复现）。
- **新增机内免重启三档鸟类热切（`v3.2`，`src/hotswap/` + `config/c103-hotswap-hooks.json`，`0x401B0000`，`3,968 B`）：**
  - 非半按快门时按住 **`AE-L/AF-L + ISO`** 即可按 **`E5:5 → V2:2 → V0:S → E5:5`** 免重启循环热切鸟类识别模型（冷启动第一下直接进入 `E7.5-preview`），松手自动还原为 `v19` 电量 `%` 显示。
  - **新模型需由用户自行获取并部署到 SD 卡根目录：** 为严守 `AGPL-3.0-or-later` 与版权边界，本仓库及 GitHub Releases **不分发**任何模型权重 `.BIN`。使用热切功能前，请自行从上游获取并在 SD 卡根目录仅保留以下 3 个文件（删除旧 `PCNNP744_V4.BIN` / `PCNNP744_V3.BIN`）：
    - `PCNNP744_E75_PREVIEW.BIN`（`E7.5-preview`，HUD 显示 `E5:5`）
    - `PCNNP744_V2.BIN`（`v2 天空` 高召回，HUD 显示 `V2:2`）
    - `PCNNP744_V0.BIN`（原厂 C1.03 基准，HUD 显示 `V0:S`）

---

## 实机已验证 vs 纯源码构建边界

- **封版实机验证 `v1.1` 发布包（`releases/v1.1-combo-c15c30-battv18-20261215/`）与 GitHub Releases 洁净室独立包：**
  - **预拍摄 `V1.1`**、**电量百分比 `v18` / `v19` *(尝鲜参考)*** 与 **`V1.1 + v18` 合体包**（`v1.1` 为 13 单元、632 records、0 字节未修改原厂固件、`13/13` 回读 `diff = 0`；独立 `v19` 电量插件同样为纯洁净室差分包，可随 Release 发布）。
- **纯源码 6 合 1 AF 与 `v3.2` 热切构建器（`tools/build_af_combo.py`、`src/af/`、`src/hotswap/`、`tools/build_battery_v19.py`）：**
  - 在 `V1.1 + v18/v19` 基础上合入 **单点 AF 主体侦测**（`0x401E4000`）、**动态区域 AF (S/M/L)**（`0x401E5DC0`，原创 `src/af/dynappend.S` + `D1..D6` + `S1` mode-2 放行）、**EXPEED 7 专用模型（鸟类 `744 V4` / 动物 `740` / 飞机 `754`）** 与 **`v3.2` 机内免重启三档鸟类热切（`0x401B0000`，`3,968 B`）**。
  - `v2.0`（91 单元 5 合 1）已真机实测通过。**`v3.2`**（`4,228,191 B`、`363` records、`94` NOR 单元、`SHA-256: 57a91496...`、`apply_sim: PASS`）已完成离线逐字节复现与校验，待进一步真机实拍反馈；因包含外部 `arena_v35.bin` 与模型权重，**不作为预编译 Release 分发**，请按下方步骤在本地自行构建，并自行部署 SD 卡根目录热切模型。详见 [docs/af-singlepoint-dyn-models.zh-CN.md](docs/af-singlepoint-dyn-models.zh-CN.md)。
- **离线实验扩展（当前 `src/a2/` 中的 `V1.2`）：**
  - 当前 `src/a2/` 还包含 `a2_pre_count` 扩展（`V1.2`，将 `d3` 的 `Max` 档改为 C15 `3 s` 45 帧 / C30 `2 s` 60 帧 + 菜单文本替换）。`V1.2` 仅在离线 Unicorn 仿真通过 `32/32` 用例，**尚未真机实测**，也**不包含在 `V1.1 + v18` 封版发布包内**。

---

## 功能详情

### 1. C15 / C30 14-bit TicoRAW 预拍摄（`V1.1`，细节见 [docs/a2-precapture.zh-CN.md](docs/a2-precapture.zh-CN.md)）

**无表 5 钩子 A2 架构**直接复用 Z50II C1.03 原厂 HSFC 编码池（`Pool 0x3E`，`0x41019104`）与原厂 DCF/NEF 写卡器：

- **15 fps（`C15`）与 30 fps（`C30`）原生 `.NEF` 输出：** 严格门控 `HSFC_MODE`（`0x0a03ce7a48 == 6` 为 C15，`== 3` 为 C30），其余模式全量原样透传。
- **零私有 RAM 分配 / 零手动加锁：** `1,752 B` freestanding AArch64 载荷（零 `.data` / `.bss` / `.got`，`-ffixed-x18`）驻留在零洞 `0x401ac000`。
- **完整预览槽与 Adobe Camera Raw 原生直开：**
  - 填入 `S+0x100`/`S+0x120`/`S+0x140` 预览描述符（`type == 1`），写出完整 `subIFD0` 与 `subIFD2` 预览图，解决机内无法放大。
  - 在 `fill` 中设置 `M+0x2a4 = 2` 与 `M+0x278 = 0x0e8815d000080010`，让原厂 `0x406ef9d0`/`0x406ef82c` 自动写出带合法 CRC-16 的 `0xC7D5 tag 0x000d / 0x000b`，使 **Adobe Camera Raw 直接打开 `.NEF`**。
- **实测 14-bit 有效位深：** `DSC_9179.NEF` 转 DNG 实测原始像素覆盖 `868..16383`（黑电平 `1008`，白电平 `15892`），含 **15,394 个连续灰度级**。

#### 已知限制与使用提示（`V1.1`）

- **RAW 格式固定为 HE（3.0 bpp）：** CBR 字节数 `((30 * w * h) / 80) & ~511`（`5600×3728` SubIFD1 码流约 `7,828,480 B`）。`subIFD3` 保持 `0×0`，不影响回放放大与 ACR。
- **C30 容量余量提示：** 按默认池 `0x3b5c000` ÷ 单帧上限 `0x782400` 理论约 `7.9` 帧，但实机在 C30 `1 s` 预拍设置下已验证正常拍摄；更大预拍时长需谨慎验证。
- **`U1 / U2 / U3` 模式注意：** 在自定义模式使用 C15/C30 预拍前，请确认菜单内 **预拍摄释放** 已开启（如 `1 s`）。

### 2. 四模原电池位平滑电量百分比（`v18`，细节见 [docs/battery-pct-hud.zh-CN.md](docs/battery-pct-hud.zh-CN.md)）— *尝试参考为主*

- **原位替换 view `0x15..0x18` 的 `item[2]`：** 改型 `0x1f4a` / `0x1f4d` / `0x1f56` 为文本控件并绑定至空闲槽 `0xC0`，同时在 `0xA02834440 → 0xA02834444` 修复 EVF 挂载，实现拍照/录像双模 LCD+EVF 正常显示且不遮挡 `[ 8.8k ]` 与 `[43m41s]`。
- **精准度局限说明（为什么以尝试为主）：** 逆向确认原厂 `BatteryCheckService` 通过 `F3EC` 读取电池端电压而非硬件库仑计百分比。受负载瞬间压降（`I × R_int`）、环境温度、电池寿命以及 `EN-EL25`/`EN-EL25a`/副厂电芯放电平台差异影响，加之高电段（`> 7360 mV`）存在外推区间，读数仅适合作为**定性/尝鲜参考**；**若只想要稳定的预拍摄功能，可直接选用独立预拍包 `V1.1`**。若你有负载压降补偿、全段标定曲线或 SubCPU 电池遥测线索，欢迎贡献改进（见 [docs/battery-pct-hud.zh-CN.md](docs/battery-pct-hud.zh-CN.md#准确度局限与改进方向欢迎贡献)）。

---

## 仓库目录与要求

- **机身与固件：** Nikon Z50II 原厂 **C1.03**（`eg2295_0103d0.bi`，SHA-256 `824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8`）。
- **安装工具：** **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)**（Windows 11 / macOS 12+ 桌面图形化工具，亦可在 [anyz.cam](https://anyz.cam) 下载）与一张 SD 存储卡，即可直接通过 USB 一键安装或卸载 `.zplugin` 插件。（高级用户也可使用 `ZFlashCore` 提供的 `ZFlashCli` 命令行。）
- **离线重编译（可选）：** Python 3.10+（`unicorn` + `keystone-engine`）、WSL（Ubuntu）`aarch64-linux-gnu-gcc-14` 及本地自备 `eg2295_0103d0.bi`。

---

## 安装与一键恢复原厂

预编译纯洁净室 `.zplugin` 包位于 [`releases/v1.1-combo-c15c30-battv18-20261215/`](releases/v1.1-combo-c15c30-battv18-20261215/RELEASE-README.md)：

- **主力合体包（`V1.1 + v18`）：** `Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin`（`23,566 B`，13 单元）
- **独立预拍包（仅 `V1.1`，保留原厂电池图标）：** `standalone/Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30.zplugin`（`6,444 B`，5 单元）
- **独立电量包（仅 `v18` 尝鲜）：** `standalone/Z50II-C103-Battery-Icon-Pct-AllProfiles-v18.zplugin`（`17,378 B`，9 单元）
- **完整 AF 升级（单点 + 动态区域 AF S/M/L + 升级模型 + `V1.1` + `v18`）：** 请按下方构建命令在本地通过 `tools/build_af_combo.py` 一键合成（详见 [docs/af-singlepoint-dyn-models.zh-CN.md](docs/af-singlepoint-dyn-models.zh-CN.md)）。

### 方式一：使用 ZFlashKit 图形界面直接安装（推荐）

可直接使用 **[AnyZcam/ZFlashKit](https://github.com/AnyZcam/ZFlashKit)** 完成全程安装与卸载：

1. **准备存储卡：** 将相机 SD 卡插入电脑，按 ZFlashKit 提示自动写入引导文件（无需手工配置）。
2. **进入服务模式：** 将 SD 卡插回相机，关机状态下按住界面提示的组合键（Z50II 为 **Picture Control + AE-L/AF-L + 快门全按 ~2 秒**）开机。
3. **一键安装插件：** 用 USB 线连接相机，在 ZFlashKit 中选择对应的 `.zplugin` 文件（若机身已有旧插件处于激活态，先点击移除恢复原厂再装新包），点击 **Install** 即可完成刷入。
4. 断电重启相机后，即可测试 C15/C30 RAW 预拍与电量显示。
5. **一键恢复原厂：** 随时按同样方法进入模式连接 ZFlashKit，点击移除/恢复即可退回原厂 C1.03。

### 方式二：高级 / 命令行模式（`ZFlashCli`）

<details>
<summary>展开手动 <code>ZFlashCli.exe</code> 命令行操作</summary>

1. 放入带 `SAPPLED.BIN` 的 SD 卡，按组合键进 SAPP 后连接 USB 做写前门禁检查：

```powershell
ZFlashCli.exe --tty COM6 hello
ZFlashCli.exe --tty COM6 history   # 必须确认 state=empty 后再继续
ZFlashCli.exe --tty COM6 nor-id    # 应为 JEDEC c8:68:1b
ZFlashCli.exe --tty COM6 nor-stat  # 应为 geometry=00010000 (64 KiB), poisoned=0
```

2. 刷入 / 一键回退：

```powershell
# 安装合体包
ZFlashCli.exe --tty COM6 upload  Z50II-C103-A2-PreCapture-ENABLE1-RAWONLY-V11-C15C30-BATT-V18.zplugin
ZFlashCli.exe --tty COM6 check
ZFlashCli.exe --tty COM6 install
ZFlashCli.exe --tty COM6 history   # 确认 ACTIVE, units=13, revertable=yes

# 随时一键回退原厂
ZFlashCli.exe --tty COM6 revert
ZFlashCli.exe --tty COM6 history   # 确认 state=empty
```

</details>

---

## 离线校验、源码构建与测试

构建各个 `.zplugin` 所需的全部原创源码与打包脚本均已包含在仓库内（`src/a2/`、`tools/build_a2.py`、`tools/build_battery_v18.py`、`tools/build_combo.py`）。需在本地自备原厂 `eg2295_0103d0.bi`（已被 `.gitignore` 忽略）：

```sh
# 1. 校验 5 职责 12 钩子地址与守卫指令
python tools/verify_a2_map.py --eg /path/to/eg2295_0103d0.bi

# 2. 通过 WSL aarch64-linux-gnu-gcc-14 构建独立 A2 载荷（enable0 + V1.1）
python tools/build_a2.py --eg /path/to/eg2295_0103d0.bi --out build/a2

# 3. 复现构建实验性电量百分比 v18 与 V1.1 + v18 合体镜像（输出 SHA-256 逐字节一致）
python tools/build_battery_v18.py --eg /path/to/eg2295_0103d0.bi --out build/v18/eg-batt-icon-v18.bi
python tools/build_combo.py --eg /path/to/eg2295_0103d0.bi --out build/combo

# 4. 运行 27 项 A2 Unicorn 离线全链仿真测试
python tests/test_a2_unicorn_b2.py

# 5. 本地构建与校验 v2.0 / v3.2 对焦增强合体包（需本地克隆对应上游仓库）
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --out build/af_code --emit-zplugin Z50II-C103-COMBO-PreCapV11-BattV18-SinglePointAF-DynAF.zplugin
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --ipu-keys 740,744,754 --bird v4 --out build/af_v4 --emit-zplugin Z50II-C103-COMBO-PreCapV11-BattV18-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754.zplugin
python tools/build_af_combo.py --eg /path/to/eg2295_0103d0.bi --z8-arena /path/to/arena_v35.bin --e7-models /path/to/expeed7-models --batt v19 --hotswap --ipu-keys 740,744,754 --bird v4 --out build/v32 --emit-zplugin Z50II-C103-COMBO-v3.2-PreCapV11-BattV19-SinglePointAF-DynAF-Bird744V4-Animal740-Airplane754-HotSwap3P-E75.zplugin
python tests/test_dynappend_unicorn.py
python tests/test_af_combo_verify.py
```

---

## 测试与验收状态

| 检查项 | 结果 |
|---|---|
| `verify_a2_map.py`（C1.03 固件 SHA-256、7 处 `mark`、2 处 `fill`、`keep`/`re_store`/`release` 守卫、4 项反例、NOR 映射） | **通过** |
| `tests/test_a2_unicorn_b2.py`（27 项 Unicorn AArch64 仿真：全透传、非 HSFC 透传、C15/C30 全链、真实 `x30` 返回流、`0xC7D5`、预览槽、防重入释放） | **通过 (27/27)** |
| `test_v12_unicorn.py`（32 项 Unicorn 仿真：覆盖离线 `V1.2` `a2_pre_count` 与菜单替换 — **仅离线仿真**） | **离线通过 (32/32)** |
| Z50II C1.03 真机 — **C15（`AUTO` / `U2`，1 s 预拍）**：`.NEF` 输出、机内回放放大、**ACR 原生直开**、**14-bit 连续色阶**（15,394 级） | **实机通过** |
| Z50II C1.03 真机 — **C30（`30 fps`，1 s 预拍）**（`V1.1`） | **实机通过** |
| Z50II C1.03 真机 — **电量百分比 `v18`**：拍照 LCD/EVF、录像 LCD/EVF 显示正常 *(基于电压估算，精度有限)* | **显示通过** |
| **合体包 `V1.1 + v18` `.zplugin`** 刷写（13 单元、632 records、3,086 B）→ `13/13` 回读 `diff = 0` & `HISTORY ACTIVE, revertable=yes` | **已封版验证** |
| `tests/test_dynappend_unicorn.py`（动态区域 AF 显示尾钩 Unicorn 仿真：S/M/L 追加、0 检出透传、边界分支） | **通过 (3/3 组)** |
| `tests/test_af_combo_verify.py`（本地从纯源码构建并双向回放校验 `v2.0` 纯代码版、`Bird V4` 与 `v3.2` `Batt v19 + HotSwap3P-E75` `.zplugin`） | **通过** |
| Z50II C1.03 `v3.2`（`4,228,191 B`、`94` 单元、`SHA-256: 57a91496...`、`3,968 B` 热切载荷、`Batt v19`）— `apply_sim` 与纯源码逐字节复现 | **通过 (`apply_sim: PASS`)** |
| Z50II C1.03 真机 — **本地构建 `v2.0` 5 合 1（`Bird V4`，91 单元）**：单点 AF 双框（`AF-C`）、动态区域 `S/M` 眼部框 + `L` 头/身大框（保留辅助点）、鸟类 `744 V4`/动物 `740`/飞机 `754`、预拍 `V1.1`、电量 `v18` | **实机通过** |

**尚未真机实测：** `V1.2` 扩展预拍时长（`a2_pre_count` 实现的 C15 `3 s` / C30 `2 s`）。

---

## 免责声明

本项目为非官方独立研究项目，**与尼康公司（Nikon Corporation）及 Adobe Inc. 无任何隶属、授权或背书关系**。"Nikon" 和 "Z50II" 为尼康公司商标，"Adobe Camera Raw" 为 Adobe Inc. 商标，上述商标仅用于说明兼容性。

本仓库**不包含**任何尼康固件、解密或修改后的 `.bi` 镜像、NOR 扇区备份、实拍 `.NEF`/`.DNG` 文件，**亦不包含任何加密密钥、漏洞利用或固件解密工具**。发布的 `.zplugin` 仅为 SAPLUGIN v6 差分补丁（只含新增/修改字节、目标偏移与 CRC-32/SHA-256 校验值，不含任何未修改的原厂固件副本）。用户需自备相机与合法持有的原厂固件，并自行确保遵守所在司法辖区的著作权与互操作性相关法律法规。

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

本项目源代码、构建脚本与补丁包采用 **GNU Affero General Public License v3.0 or later（[AGPL-3.0-or-later](LICENSE)）** 协议，要求保留版权与署名声明、保持同协议开源，并在分发或通过网络服务向用户提供修改版本时公开完整对应源码（Complete Corresponding Source）。

- 外部刷写工具 `ZFlashKit` / `ZFlashCore`（`CC BY-NC-SA 4.0`）仅作为独立外部工具使用，其代码未合入、未静态链接或捆绑于本仓库内。
- 上游致谢、各参考仓库协议边界与固件版权声明见 [NOTICE.md](NOTICE.md)。
