<p align="right"><a href="af-singlepoint-dyn-models.md">English</a> | <b>简体中文</b></p>

# Nikon Z50II C1.03：单点 AF 主体侦测、动态区域 AF (S/M/L) 与 EXPEED 7 对焦模型升级说明

本文档说明移植到 **Nikon Z50II 原厂固件 C1.03**（`eg2295_0103d0.bi`，基址 `0x40160000`）并通过 [`tools/build_af_combo.py`](../tools/build_af_combo.py) 在本地合成的对焦增强补丁技术细节。

> **纯源码合规边界：** 本仓库仅分发原创 `AGPL-3.0-or-later` 源码、兼容性映射与测试，不直接托管上游 `arena_v35.bin` 与神经网络模型权重。本地打包 `.zplugin` 时请自行克隆 `South-Bridge/z8-single-point-subject-detection`（`--z8-arena`）与 `YCX81/expeed7-models`（`--e7-models`）。

---

## 1. 无冲突代码洞穴与 NOR 分区布局

四套核心功能严格隔离在互不重叠的零洞与权重区间内：

| 功能模块 | 洞穴 / 权重区间（`VA`） | 体积 | 合体占用 64 KiB NOR 单元 | 代码来源 |
|---|---|---:|---|---|
| **电量百分比 `v18`** | `0x401A0000..0x401A0E16` | `3,606 B` | 9 单元 | 洁净室原创（`tools/build_battery_v18.py`） |
| **RAW 预拍摄 `V1.1`** | `0x401AC000..0x401AE000` | `1,752 B` | 5 单元 | 洁净室原创（`src/a2/`） |
| **单点 AF 主体侦测** | `0x401E4000..0x401E5DB0` | `7,600 B` | +12 单元（含 16 处钩子） | 重定位自 `South-Bridge/z8-single-point-subject-detection`（`GPL-3.0`） |
| **动态区域 AF (S/M/L)** | `0x401E5DC0..0x401E5E50` | `144 B` | 0 额外单元 | 洁净室原创汇编（`src/af/dynappend.S`）+ `D1..D6` + `S1` 放行 |
| **IPU 模型 (`740/744/754`)** | `0x422200B0..`, `0x423400B0..`, `0x425E00B0..` | 约 `4.05 MB` | +66 单元 | `YCX81/expeed7-models`（`PCNNP740`, `PCNNP744_V4/V3/V2`, `PCNNP754`） |

**5 合 1 (`v4 日常`) 完整包**合计覆盖 `91` 个 64 KiB NOR 扇区（`359` 条 SAPLUGIN v6 记录），支持 `ZFlashCli revert` 一键还原至原厂 `state=empty`。

---

## 2. 单点 AF 主体侦测与双框共存（`S1` + `S2`）

从 **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)**（Z8 C3.11）移植至 Z50II C1.03，映射定义全部保存在 [`config/c103-af-singlepoint-dyn-map.json`](../config/c103-af-singlepoint-dyn-map.json) 中（包含 35 条跨段分支、35 条 64 位地址常量重定位与 16 处原地门控补丁）：

- **经反汇编验证的 Z50II C1.03 结构体偏移修正：**
  - 生产者 `x20` 在 `>= 0x13c` 的偏移比 Z8 统一小 `0x10`（`0x13c→0x12c`、`0x148→0x138`、`0x178→0x168`、`0x1a0→0x190`、`0x1a8→0x198`）；
  - `S1` 入口垫片（`0x40E0074C -> bl 0x401E4000`）：`[x9, #0x9e0]→#0xa58`、`[x9, #0x58]→#0x60`、`sub x9, x21, #0x298→#0x270`；
  - `S2` 双框桩（`0x4038934C -> b 0x401E5D50`）：`R = 0x0A033681BC`、`[x23, #0x48]→#0x4c`、`[x23, #0xa0/#0xa4]→#0xac/#0xb0`。
- **实机效果：** `AF-C` + `单点 AF` + 开启主体侦测时，同时显示原生单点方框与白色主体/眼部侦测框（双框）。

---

## 3. 动态区域 AF (S / M / L) 主体侦测（`dynappend.S`）

原厂 Z50II 将 **动态区域 AF (S / M / L)** 统一归为模式码 `2`（显示处理器 `0x40384388` 内对应 UI state `2 / 3 / 4`）。为了在**保留原生动态框与周围辅助点**的同时弹出主体侦测框：

1. **门控放行 (`D1`–`D6`)：** 放宽 `0x40DB9904`、`0x40DB994C`、`0x40DB9D98` 发布掩码、AF-23 有效类型门控（`0x40EE38EC`: `0x305a → 0x305e`）、请求门控（`0x40E38E6C`: `0x305a → 0x305e`）与标志合并（`0x40EF7D58`: `#2 → #6`），全部纳入 `mode = 2`。
2. **`S1` 生产者入口放行模式 `2`（`0x401E4118..0x401E412C`）：**
   - 原 `arena_v35.bin` 的 `S1` 仅允许 `mode == 1`（单点）或 `mode == 12`（C1），会把 `mode == 2` 直接打回原厂分支；
   - 构建脚本将其改写为 `sub w11, w10, #1; cmp w11, #1; b.ls 0x401e412c; cmp w10, #0xc`，使 **单点 (`1`)、动态区域 S/M/L (`2`)、C1 (`12`)** 三者共同进入移植后的生产者链路。
3. **显示尾钩桩（`src/af/dynappend.S` @ `0x401E5DC0`，挂点 `0x40384490`）：**
   - 当检测数 `R+0x324 == 0`：重放原指令 `ldr w8, [x20, #4]` 后直接跳回 `0x40384494`，100% 透传原厂行为；
   - 当 `R+0x324 > 0`：保存并临时置 `R+0x14 = 5` 后调用原厂列表构造器 `0x403845DC(R, count, 7, out)` 追加 `kind 7` 检测框，恢复 `R+0x14`，写组头 `kind=7` 及子类型 `1/2/3`，跳回 `0x40384594`。
- **Z50II C1.03 实机粒度表现（与 Z8 上游 `v10` 记录完全一致）：**
  - **动态区域 AF (S) / (M)**：原生动态框 + 辅助点 + **眼部识别小框** ✅
  - **动态区域 AF (L)**：原生动态框 + 辅助点 + **头部/身体级大框**（L 档本身 ROI 粒度较粗，不出小眼框，属原厂/上游固有特性）。

---

## 4. 精选 EXPEED 7 IPU 模型升级（`740` / `744` / `754`）

经校验证明 Z50II 原厂 7 个主体模型头部与 `YCX81/expeed7-models/e7_weights/` 完全一致。`v2.0` 发布包仅精选替换最核心的 3 个专用 IPU 模型，**人物 (`700`)、交通工具 (`750`) 与自动模式 NeuPro-S (`QDATA_ANI` / `QDATA_VEH`) 保持 100% 原厂不变**：

- **鸟类 `PCNNP 744`（`0x42340000`，body `1,543,726 B`）：** 预置 **`PCNNP744_V4.BIN`（`v4 日常` 姿态均衡版）**，显著提升正面双眼、缩颈、暗色羽毛识别率，误识别比原厂低 `11.1×`。
  - 如需 **`v3 密林`**（极低树枝误识别，`PCNNP744_V3.BIN`）或 **`v2 天空`**（极高召回，`PCNNP744_V2.BIN`），可在本地克隆 `YCX81/expeed7-models` 后运行 `tools/build_af_combo.py --bird v3` / `--bird v2` 生成对应 `.zplugin`。
- **动物 `PCNNP 740`（`0x42220000`，body `1,165,636 B`）：** 升级为 `PCNNP740.BIN`（标准 `+8.4 pp`，低光 `+15.5 pp`，`<64px` 小目标 `9.2×`）。
- **飞机 `PCNNP 754`（`0x425E0000`，body `1,540,550 B`）：** 升级为 `PCNNP754.BIN`（低光 mAP `+21.8 pp`，驾驶舱 AP `0.513 → 0.649`）。

---

## 5. 机内免重启三档鸟类热切（`v3.2`，`0x401B0000`）

`v3.2` 新增机内免重启热切载荷（`src/hotswap/` + `config/c103-hotswap-hooks.json`，`4,344 B` 纯净 C + AArch64 汇编，驻留 `0x401B0000`；第 3 档缺失 `PCNNP744_V0.BIN` 时自动从 NOR `0x423400B0` 恢复）：

- **SD 卡根目录仅保留 3 个模型文件**（本仓库不分发权重，请从对应上游获取并按 `Z8M1` 格式封装；删除旧 `PCNNP744_V4.BIN` 与 `PCNNP744_V3.BIN`）：
  - `PCNNP744_E75_PREVIEW.BIN`（`E7.5-preview`，`variant 8`，HUD 显示 `E5:5`）— 来源：**[NNIIYYYX/e7.5-preview](https://github.com/NNIIYYYX/e7.5-preview)**（相关神经对焦研究见 **[KFusen/expeed7-NeuralAEAF](https://github.com/KFusen/expeed7-NeuralAEAF)**）
  - `PCNNP744_V2.BIN`（`v2 天空`，`variant 2`，HUD 显示 `V2:2`）— 来源：**[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)**（YCX81 & RdWing）
  - `PCNNP744_V0.BIN`（原厂 C1.03，`variant 0`，HUD 显示 `V0:S`）— 来源：从用户自备的原厂 Z50II C1.03 固件 `eg2295_0103d0.bi`（`PCNNP 744`，`0x423400B0`）中本地提取
- **热切手势（`AE-L/AF-L + ISO`）：** 非半按快门状态下按住 **`AE-L/AF-L + ISO`**，载荷通过 `FILESRV` RPC（`0x402E2C60` / `0x402E2D60` / `0x402E2CC0`）流式校验 `Z8M1` 头与 CRC-32 并直接覆写 DRAM `0x0A0124C0B0`（`0x40D305FC` `dc cvac`），配合无锁提交门（`0x40C90E40`）与异常自动回退 NOR `0x423400B0`。
- **循环顺序与 HUD 提示：** 冷启动默认 `active = 2`，**第一下直接切入 `E7.5-preview`（`E5:5`）**，按 **`E5:5 → V2:2 → V0:S → E5:5`** 循环；松手自动还原为 `v19` 电量 `%` 显示。
