# sagit-auto-brightness — 小米 6 自动亮度平滑修复

针对 **LineageOS 22（Android 15）小米 6（sagit / MSM8998）** 的自动亮度优化。
修复"生硬跳变"和"低亮度闪烁"两个问题，通过 Runtime Resource Overlay（RRO）替换厂商亮度曲线与响应时序。

**无需修改系统分区，可一键卸载恢复。**

---

## 问题

小米 6 的原厂自动亮度有两个可感知的缺陷：

### 1. 曲线有断崖

原厂 lux → 背光曲线（背光 0–255）：

```
lux   :  1   2   3   4   5   6   8  13  17  21  26  30  34  140  310  400  500  600 1000 1200 1500 3000 3500 4000
背光  :  2   2   2   3   3   5   5  12  12  20  20  39  39   43   43   55   55   63   63   84   93  105  200  240  255
         └──重复值──┘   └重复┘  └重复┘      └重复┘      └──── 12 个 lux 分级挤在 2/255 ────┘   └─ 84→200 断层 ─┘
```

- 低亮度段大量相邻 lux 对应同一个背光值，然后突然翻倍
- 1000 lux 处从 84 直接跳到 200（不到 4 倍光强，背光涨 2.4 倍）

### 2. 低亮度落在 PWM 频闪区

Mi 6 采用 PWM 调光。原厂曲线最低档背光为 `2/255 ≈ 0.8%`，
在暗环境下系统会压到 `screen_brightness=1` → 背光 `16/4095 ≈ 0.4%`，
占空比过低导致肉眼可见闪烁。

### 3. 用户亮度调整系数被拉到极值

`screen_auto_brightness_adj = -1.0`（最暗）会让系统在曲线极限位置反复计算，
产生大范围跳变（实测背光在 256 ↔ 1413 之间摆动）。

---

## 方案

### 新曲线

```
lux   :  2   3   5   7  10  14  19  26  35  47  63  84 112 150 200 265 350 470 630 850 1150 1600 2200 3000
背光  : 20  22  24  27  30  34  38  43  48  54  61  69  78  88  99 112 126 141 158 176  195  214  232  245  255
        └7.8%┘                                                                                        └100%┘
```

- **24 个 lux 分级**，覆盖 2–3000 lux
- **25 个背光档位**，7.8% 起，每档约 +10%，单调递增
- 最低档 7.8% 高于 PWM 可见频闪阈值，暗环境不再闪

### 响应时序（你要求的策略）

| 参数 | 原厂 | 修改后 | 作用 |
|---|---|---|---|
| `config_autoBrightnessAmbientLightHorizon` | 16000 | **16000** | 16 秒窗口滤波 —— **变化幅度小就不触发调节** |
| `config_autoBrightnessBrighteningLightDebounce` | 2000 | **4000** | 变亮前等待 4 秒确认 |
| `config_autoBrightnessDarkeningLightDebounce` | 6000 | **4000** | 变暗前等待 4 秒确认 |

对应 AOSP `AutomaticBrightnessController` 的三重机制：

1. **长窗口滤波**（16 s）—— 短时扰动被平均掉，等效"死区"
2. **滞回阈值**（hysteresis）—— 变化超过百分比阈值才计入
3. **防抖延迟**（4 s）—— 阈值持续满足才真正执行

---

## 安装

### 前置条件

- 小米 6，LineageOS 22（其他基于 sagit vendor 的 ROM 可能同样适用）
- **Magisk**（利用 OverlayFS 替换 `/product/overlay` 下的文件，不动系统分区）
- 已解锁 Bootloader

### 步骤

1. 下载 `prebuilt/sagit-brightness-rro.apk`

2. 推送并放入 Magisk 模块：

```bash
adb push sagit-brightness-rro.apk /data/local/tmp/
adb shell "su -c '
  mkdir -p /data/adb/modules/smoothbright/system/product/overlay
  cp /data/local/tmp/sagit-brightness-rro.apk \
     /data/adb/modules/smoothbright/system/product/overlay/framework-res__lineage_sagit__auto_generated_rro_product.apk
  chmod 644 /data/adb/modules/smoothbright/system/product/overlay/*.apk
'"
```

3. 写入模块信息：

```bash
adb shell "su -c 'cat > /data/adb/modules/smoothbright/module.prop << EOF
id=smoothbright
name=Auto Brightness Smooth
version=v1
versionCode=1
author=Mi6OS
description=Smoother auto-brightness curve with a raised low-end floor.
EOF'"
```

4. 修正亮度调整系数并重启：

```bash
adb shell "su -c 'settings put system screen_auto_brightness_adj 0.0'"
adb reboot
```

5. 确认生效：

```bash
adb shell "su -c 'dumpsys display | grep -oE \"mBrightnessLevelsMap= \\{[^}]*\\}\"'"
```

输出第一段应为 `0.074803144` 而非原来的 `0.003937008`。

---

## 卸载

```bash
adb shell "su -c 'rm -rf /data/adb/modules/smoothbright'"
adb reboot
```

原厂 overlay 备份在 `originals/`，可用同样方式推回去。

---

## 从源码重新构建

### 依赖

- [apktool](https://github.com/iBotPeaches/Apktool) 2.11+
- Android SDK build-tools（aapt2 / zipalign / apksigner）
- JDK 8+

### 流程

```bash
# 1. 反编译原厂 overlay
apktool d -f -s -o source/overlay originals/framework-res__lineage_sagit__auto_generated_rro_vendor.apk

# 2. 修改资源（三个脚本分别处理不同部分）
python3 tools/fix_brightness_curve.py   source/overlay/res/values/arrays.xml    # 重排 lux/背光曲线
python3 tools/raise_brightness_floor.py source/overlay/res/values/arrays.xml    # 抬高最低背光
python3 tools/tune_debounce.py          source/overlay/res/values/integers.xml  # 调整响应时序

# 3. 重编译
apktool b source/overlay -o build/unsigned.apk

# 4. 对齐 + 签名
zipalign -f -p 4 build/unsigned.apk build/aligned.apk
apksigner sign --ks prebuilt/overlay.keystore \
  --ks-pass pass:mi6os123 --key-pass pass:mi6os123 \
  --ks-key-alias overlay \
  --out build/signed.apk build/aligned.apk
```

签名密钥在 `prebuilt/overlay.keystore`，口令 `mi6os123`。
**这是自签名密钥，仅用于让系统接受 overlay，与系统平台签名无关。**

---

## 调参指南

### 觉得还不够平滑

增大 `config_autoBrightnessAmbientLightHorizon`（例如 16000 → 24000）
或增大 debounce（4000 → 6000）。

### 觉得响应太慢

减小 horizon 或 debounce。注意：debounce 低于 1000 会开始出现跳变感。

### 低亮度仍然闪烁

继续抬高 `config_autoBrightnessLcdBacklightValues` 的第一个值（20 → 28 或更高）。
代价是暗环境下屏幕会偏亮。

### 整体偏暗或偏亮

调 `screen_auto_brightness_adj`，范围 -1.0（最暗）到 1.0（最亮），0.0 为中性：

```bash
adb shell "su -c 'settings put system screen_auto_brightness_adj 0.2'"
```

---

## 参考

- [AOSP `AutomaticBrightnessController`](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/display/AutomaticBrightnessController.java) —— 长/短窗口滤波与 debounce 逻辑
- [AOSP `config.xml` 亮度配置](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/res/res/values/config.xml)
- [爱范儿：手机的自动亮度为什么不好做？](https://www.ifanr.com/1324322) —— 各厂商方案对比（4096 级调光、双光感、AI 学习）

---

## 适用范围

**仅针对小米 6（sagit）在 LineageOS 22 上的 vendor overlay。**
其他机型/ROM 的曲线参数不同，需从各自的 `framework-res__<device>__auto_generated_rro_vendor.apk` 提取后重新调整。

---

## 许可

脚本与文档：MIT。
亮度参数基于 LineageOS 的 sagit 设备配置，遵循其原有许可。
