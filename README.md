# Meizu MX2 官方固件 Windows x86 模拟器适配

将魅族 **MX2**（`M040`，Android `4.1.1` / `SDK 16` / `JRO03H`，`Flyme OS 2.5.2 (A12328)`）官方系统迁移至 4 核 x86 硬件虚拟化，运行在 Windows Android Emulator（`v30.2.2`，`build_id 6885378`，QEMU2 `ranchu` + GVM/AEHD + `angle_indirect`）上的适配源码、构建脚本、配置与启动器。

> **版权说明**：本仓库不包含魅族官方 ROM、Google 模拟器二进制程序、内核或系统镜像，仅提供开源原生 x86 替换源码、补丁脚本、配置模板与文档。
>
> **Flyme 3 适配**：参见 [docs/FLYME3.md](docs/FLYME3.md) 与 [启动魅族MX2_Flyme3.bat](启动魅族MX2_Flyme3.bat)。

## 效果截图

| Flyme 桌面 | 系统设置 | 关于手机 |
| :---: | :---: | :---: |
| ![Flyme 桌面](docs/screenshots/home.png) | ![系统设置](docs/screenshots/settings.png) | ![关于手机](docs/screenshots/about.png) |

| 原版开机动画 | 锁屏与唤醒 | 闹钟中文铃声 |
| :---: | :---: | :---: |
| ![原版开机动画](docs/screenshots/bootanim.png) | ![锁屏唤醒](docs/screenshots/lockscreen.png) | ![闹钟中文铃声](docs/screenshots/alarm_picker.png) |

| 存储容量 | 虚拟 WLAN（`AndroidWifi`） |
| :---: | :---: |
| ![存储容量](docs/screenshots/storage.png) | ![虚拟 WLAN](docs/screenshots/wlan.png) |

## 仓库结构

```text
.
├── 启动魅族MX2.bat                # 便携启动脚本（基于 %~dp0 自动写入路径）
├── src/
│   ├── statFileInfo.c             # FileManager 原生 x86 JNI 替换（libstatFileInfo.so）
│   ├── getSubFileList_22.c        # FileManager 原生 x86 JNI 替换（libgetSubFileList_22.so）
│   └── utf8_length_fixed.c        # RFC-3629 UTF-8 校验补丁（替换 libutils.so 缺陷 utf8_length）
├── scripts/
│   └── build_mx2_x86.py           # Flyme 2.5.2 x86 全量构建、Smali/二进制补丁与镜像打包脚本
├── configs/
│   ├── advancedFeatures.ini       # x86 sysdir 特性配置
│   ├── build.prop.diff            # build.prop 修改差异
│   ├── config.ini.template        # 便携 AVD config.ini 模板
│   ├── egl.cfg                    # 0 0 emulation
│   ├── init.rc.diff               # ramdisk init.rc 差异
│   ├── init.goldfish.sh.diff      # init.goldfish.sh 差异
│   ├── ranchu_proc_version        # /proc/version 绑定文件
│   └── source.properties          # sysdir 元数据
└── docs/screenshots/              # 验证截图
```

## 关键适配与根因修复

1. **4 核 x86 架构迁移**：保留 `android-16` `x86`（`r07`）原生内核与 x86 底层库，将 Deodex 后的完整 Flyme 2.5.2 框架、72 个系统应用、字体、主题与音频移植至 x86，启用 `-cores 4` GVM/AEHD 硬件加速与 `angle_indirect` GPU 渲染。
2. **Framework JNI 兼容与启动环境**：自动 stub 136 个 Flyme 独占硬件 `native` 方法并包装 6 个签名变更 JNI；绕过 `Context.smali` 的 `checkDeviceLegality` 校验；补齐 `x86-16_r07` `libwebcore.so` 所需的 `@JavascriptInterface`、`WebViewCore` 4.1.2 回调桥接与 `mContentRect`；在 `init.rc` 的 `BOOTCLASSPATH` 中补入 `framework2.jar` 与 `/data/mtheme`、Samba 目录；移除无效蓝牙特性并绑定 `/proc/version` 修复关于手机页崩溃。
3. **系统应用去 ARM 化**：用纯 C 重写 `FileManager` 的 [statFileInfo.c](src/statFileInfo.c) 与 [getSubFileList_22.c](src/getSubFileList_22.c)；对 `Mms`、`SoundRecorder`、`Gallery2`、`Music`、`Video` 去除 ARM 专属 `.so` 依赖与空指针崩溃；内置 x86 版 `LatinIME` 键盘。
4. **原版开机动画还原**：提取 `framework-res.apk` 内 `bootanim_*.png`，按原版 `800×1280 @ 30fps`、`part0`（37 帧）+ `part1`（120 帧循环）无压缩打包为 `/system/media/bootanimation.zip`。
5. **闹钟音频中文标题乱码修复**：`libmedia.so+0x74390`（`MediaScannerClient::setLocale`）改为 `retl` 保持 UTF-8 不走 GBK 转换；用 [utf8_length_fixed.c](src/utf8_length_fixed.c) 编译的 199 字节机器码替换 `libutils.so+0x1c7d0` 修复 3/4 字节 UTF-8 误判为 `?` 的缺陷。
6. **锁屏假死与重启修复**：`libsuspend.so+0x0a80`（`autosuspend_enable`）改为返回 `0` 禁用内核 S3 挂起；在 `KeyguardViewMediator` 中补入 `NotificationStarting` 懒加载与空保护；将依赖 ARM 私有 `Bitmap.createShareBitmap` 的 `ScreenshotHelper` 四个方法置空，消除锁屏触发 `system_server` 崩溃重启。
7. **存储容量负数修复**：将 `MmcStatFs.native_read_mmc_size()` 改为用 `StatFs` 动态汇总 `/system`、`/cache`、`/data`、`/mnt/sdcard` 实际容量并换算为 512 字节扇区。
8. **虚拟 WLAN（`AndroidWifi`）**：在 `WifiStateMachine` 中实现由模拟器 `eth0`（`10.0.2.15/24`）承载的虚拟 `AndroidWifi` 接入点，解决无无线驱动导致的“正在打开WLAN..”卡死与系统离线问题，断开时清空 `LinkProperties` 接口名保留 `eth0` 地址以支持反复开关重连。

## 编译原生 x86 模块

使用 Android NDK（`ndk/28.2.13676358`）的 `i686-linux-android21-clang` 编译：

```powershell
$ndkBin = "$env:LOCALAPPDATA\Android\Sdk\ndk\28.2.13676358\toolchains\llvm\prebuilt\windows-x86_64\bin"
$clang  = "$ndkBin\i686-linux-android21-clang.cmd"
$objcpy = "$ndkBin\llvm-objcopy.exe"

& $clang -shared -fPIC -O2 -fno-stack-protector "-Wl,--hash-style=sysv" -o libstatFileInfo.so src/statFileInfo.c
& $clang -shared -fPIC -O2 -fno-stack-protector "-Wl,--hash-style=sysv" -o libgetSubFileList_22.so src/getSubFileList_22.c
& $clang -c -Oz -fno-pic -fno-stack-protector -ffreestanding -o utf8_length_fixed.o src/utf8_length_fixed.c
& $objcpy -O binary -j .text utf8_length_fixed.o utf8_length_fixed.bin
```

## 本地目录与启动

仓库根目录放置以下 `.gitignore` 已排除的本地组件后，直接双击 [启动魅族MX2.bat](启动魅族MX2.bat)：

- `emulator_v30/emulator/`：Android Emulator `v30.2.2`（`build_id 6885378`）
- `sdk_mini/system-images/android-16/default/x86/`：`kernel-ranchu`、`ramdisk.img`、`system.img`、`build.prop`、`advancedFeatures.ini`、`source.properties`
- `avd_home/Meizu_MX2_Flyme2_x86.avd/`：基于 [configs/config.ini.template](configs/config.ini.template) 的 `config.ini` 与运行时磁盘镜像

启动脚本会自动生成 `avd_home/Meizu_MX2_Flyme2_x86.ini` 并使用以下参数启动：

```text
emulator.exe -avd Meizu_MX2_Flyme2_x86 -cores 4 -memory 1536 -gpu angle_indirect -no-snapshot -scale 0.65 -port 5556
```
