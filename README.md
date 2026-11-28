# sagit-auto-brightness

小米 6（sagit / MSM8998）在 LineageOS 22（Android 15）上自动亮度优化的**探索记录**。

> **结论先行：通过修改系统资源来调整自动亮度的方案在这台设备上不可行。**
> 原因与验证过程记录如下，供后来者参考，避免重复踩坑。

---

## 原始问题

小米 6 的原厂自动亮度有三个可感知的缺陷。

### 1. 曲线有断崖

原厂 lux → 背光曲线（背光值 0–255）：

```
lux       :  1   2   3   4   5   6   8  13  17  21  26  30  34 140 310 400 500 600 1000 1200 1500 3000 3500 4000
backlight :  2   2   2   3   3   5   5  12  12  20  20  39  39  43  43  55  55  63   63   84   93  105  200  240  255
```

- 低亮度段有大量相邻 lux 对应同一个背光值，随后突然翻倍
- 1000 lux 处从 84 直接跳到 200

### 2. 低亮度落入 PWM 频闪区

Mi 6 使用 PWM 调光。原厂曲线最低档为 `2/255 ≈ 0.8%`，
暗环境下系统会压到 `screen_brightness=1` → 背光 `16/4095 ≈ 0.4%`，
占空比过低，肉眼可见闪烁。

### 3. 用户亮度调整系数可能被拉到极值

`screen_auto_brightness_adj = -1.0` 时，系统会在曲线极限位置反复计算，
实测背光在 256 ↔ 1413 之间摆动。

---

## 调研：各厂商怎么做

参考 [AOSP `AutomaticBrightnessController`](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/display/AutomaticBrightnessController.java)
与 [爱范儿的行业分析](https://www.ifanr.com/1324322)。

### AOSP 原生机制（三层）

| 机制 | 参数 | 默认值 |
|---|---|---|
| 长窗口滤波 | `config_autoBrightnessAmbientLightHorizon` | 16000 ms |
| 变亮防抖 | `config_autoBrightnessBrighteningLightDebounce` | 2000 ms |
| 变暗防抖 | `config_autoBrightnessDarkeningLightDebounce` | 6000 ms |
| 光感采样率 | `config_autoBrightnessLightSensorRate` | 250 ms |

长窗口负责"小变化不触发"，防抖负责"变化持续足够久才执行"。

### 各厂商的额外手段

| 厂商 | 做法 |
|---|---|
| Apple | 非线性曲线：低亮度段平缓，高亮度段陡峭 |
| Google | 机器学习学习用户偏好（Adaptive Brightness） |
| 小米（10 系列起） | 4096 级调光、前后双光感、AI 学习、低亮度曲线单独优化、全量程 DC 调光 |
| 一加（8 Pro） | 4096 级调光、前后双光感 |
| OPPO | 六通道颜色传感器（光强 + 色温） |
| 华为 | 色温传感器辅助，响应快但稳定性一般 |

**Mi 6 的硬件限制**：单前置光感、1024 级调光、无 AI 学习。

---

## 提供的方案（代码保留，但在这台设备上不可用）

仓库包含三组用于调整曲线的脚本，以及一个可用的完整实验流程：

| 文件 | 作用 |
|---|---|
| `tools/fix_brightness_curve.py` | 重排 lux 分级与背光档位，消除断崖 |
| `tools/raise_brightness_floor.py` | 抬高最低背光，避开 PWM 频闪区 |
| `tools/tune_debounce.py` | 调整防抖延迟与环境光窗口 |

设计的新曲线：

```
lux       :  2   3   5   7  10  14  19  26  35  47  63  84 112 150 200 265 350 470 630 850 1150 1600 2200 3000
backlight : 20  22  24  27  30  34  38  43  48  54  61  69  78  88  99 112 126 141 158 176  195  214  232  245  255
            └7.8%┘                                                                                            └100%┘
```

- 最低档 7.8%，高于 PWM 可见频闪阈值
- 25 档单调递增，每档约 +10%

目标响应策略：16 s 窗口滤波 + 4 s 防抖，即
**环境变化幅度小则不调节，幅度大且持续 4 秒才执行**。

---

## 为什么这条路走不通

### 尝试一：替换原厂 vendor overlay（修改曲线 + 时序）

**做法**：反编译 `/vendor/overlay/framework-res__lineage_sagit__auto_generated_rro_vendor.apk`，
修改亮度数组与 debounce 值，重新编译签名，通过 Magisk 模块覆盖到原路径。

**结果**：

- ✅ **曲线成功生效**（`dumpsys display` 确认新值）
- ✅ 自动亮度明显平滑
- ❌ **电源键无法唤醒屏幕**

**症状**：
- 真实按键无反应，背光保持 0
- `dumpsys power` 显示 `mWakefulness=Dozing`
- 但 `qpnp_pon` 的 `POWER DOWN/UP` 事件确实被记录
- `input keyevent KEYCODE_POWER` 可以正常唤醒（框架层正常）
- 双击唤醒相机可用（屏幕与触摸正常）

**排查结果**：

| 检查项 | 结论 |
|---|---|
| `power_profile.xml` 结构 | 329 行，与原厂一致 |
| 资源 ID 列表 | 51 个，与原厂完全一致 |
| `isStatic` / 包名 | 与原厂一致 |
| 电源相关资源值（`config_powerDecoupleInteractiveModeFromDisplay` 等） | 全部相同 |

资源与值层面找不到任何差异，但电源管理确实被破坏。

### 尝试二：替换原厂 overlay，仅修改亮度数组

排除 debounce 干扰，只保留曲线改动。

**结果**：曲线生效，电源键仍然失效。**说明与 debounce 无关，是替换静态 overlay 本身的问题。**

### 尝试三：新增独立的动态 overlay

**做法**：不动原厂 overlay，新增一个 `isStatic="false"` 的 RRO，
通过 `cmd overlay enable` 动态启用。

**结果**：

- ✅ **电源键正常**（证明方案安全）
- ❌ **曲线完全不生效**（`dumpsys display` 仍是原厂值）

即使重启后 overlay 保持启用状态，曲线依然不生效。

---

## 根本原因

**亮度配置必须在 `system_server` 启动最早期就已就位。**

`DisplayManager` 在初始化时读取并缓存 `config_autoBrightnessLcdBacklightValues` 等资源，
之后不再重新读取。这正是 AOSP 把这些配置放在 **静态 overlay（`isStatic="true"`）**
里的原因：静态 overlay 在开机最早阶段加载。

由此产生一个无解的矛盾：

| 方案 | 电源 | 曲线 |
|---|---|---|
| 替换静态 overlay | ❌ 损坏 | ✅ 生效 |
| 新增动态 overlay | ✅ 正常 | ❌ 不生效 |

**替换静态 overlay 会破坏其完整性验证，导致相关配置（含电源管理）加载失败；
而动态 overlay 又赶不上配置读取的时机。**

---

## 实际可用的方案

**使用第三方自己接管光传感器的应用。**

这类应用不依赖系统亮度曲线，而是自己读取光感、按自己的算法计算后
直接写入背光值，因此不受上述时序问题影响。

| 应用 | 特点 |
|---|---|
| Velis Auto Brightness | 曲线可自由绘制，支持滞后/平滑/延迟调节 |
| Lux Auto Brightness | 老牌，曲线调节细致 |

**建议配置**（对应本文的目标策略）：

| 参数 | 建议 |
|---|---|
| 响应延迟 | 2–4 秒 |
| 死区 / 滞后 | 10–15% |
| 曲线类型 | 对数型 |
| 最低亮度 | 不低于 8% |

---

## 仓库内容

```
tools/
  fix_brightness_curve.py    重排曲线（消除断崖）
  raise_brightness_floor.py  抬高最低背光（避开 PWM）
  tune_debounce.py           调整响应时序
originals/
  framework-res__lineage_sagit__auto_generated_rro_vendor.apk   原厂 overlay 备份
prebuilt/                    实验产物（curve.keystore 口令 mi6os123）
```

脚本本身是可用的工具，可以用于**其他机型**或**其他 ROM** 上做同类实验。
在那些设备上，如果它们的亮度配置不是放在静态 overlay 里，方案可能直接成立。

---

## 如果要在这台设备上重试

值得先验证的实验：

1. **检查 logcat 中静态 overlay 的加载错误**
   ```bash
   adb logcat | grep -iE 'overlay|idmap'
   ```
   如果发现验证失败的日志，就能确认"完整性校验"这一推测。

2. **使用平台签名密钥重签**
   如果能取得 LineageOS 的 sagit 平台签名（`platform.x509.pem` / `platform.pk8`），
   用同样的密钥签名后在理论上不会破坏验证。这是唯一可能走通的路径。

3. **修改 `/vendor` 分区镜像本身**
   不走 overlay，直接重新打包 `vendor.img` 并刷入。
   风险更高（可能无法开机），但绕过了 overlay 验证。

---

## 参考

- [AOSP `AutomaticBrightnessController`](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/display/AutomaticBrightnessController.java)
- [AOSP RRO 排障文档](https://source.android.google.cn/docs/core/runtime/rro-troubleshoot)
- [爱范儿：手机的自动亮度为什么不好做？](https://www.ifanr.com/1324322)

## 许可

脚本与文档：MIT。
