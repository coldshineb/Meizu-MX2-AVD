# Meizu MX2 Flyme OS 3.8.5A Windows x86 模拟器适配

将魅族 **MX2**（`M040`，Android `4.4.4` / `SDK 19` / `KTU84P`，`Flyme OS 3.8.5A (体验版)`）移植至 4 核 x86 硬件虚拟化，运行在 Windows Android Emulator（`v30.2.2`，`build_id 6885378`，QEMU2 `ranchu` + GVM/AEHD + `angle_indirect`）上的适配源码、构建脚本、配置与启动器。

> **版权说明**：本仓库不包含魅族官方 ROM、Google 模拟器二进制程序、Intel Houdini 二进制文件、内核或系统镜像，仅提供适配源码、补丁脚本、配置模板与文档。

## 效果截图

| Flyme 3 桌面 | 锁屏 | 系统设置 | 关于手机 |
| :---: | :---: | :---: | :---: |
| ![Flyme 3 桌面](screenshots/flyme3/home.png) | ![锁屏](screenshots/flyme3/lockscreen.png) | ![系统设置](screenshots/flyme3/settings.png) | ![关于手机](screenshots/flyme3/about.png) |

| 存储容量 | 虚拟 WLAN（`AndroidWifi`） | 魅族浏览器 | Minecraft PE 0.14.3（ARMv7） |
| :---: | :---: | :---: | :---: |
| ![存储容量](screenshots/flyme3/storage.png) | ![虚拟 WLAN](screenshots/flyme3/wlan.png) | ![魅族浏览器](screenshots/flyme3/browser.png) | ![Minecraft PE 0.14.3](screenshots/flyme3/mcpe.png) |

## 新增文件结构

```text
├── 启动魅族MX2_Flyme3.bat                    # 便携启动脚本（基于 %~dp0，端口 5558）
├── scripts/
│   └── build_mx2_flyme3_x86.py              # Flyme 3.8.5A x86 构建、补丁与镜像打包脚本
├── src/flyme3/
│   ├── libdvm_houdini.cpp                   # Intel Houdini 4.1.1b 桥接库与 NativeActivity hook 源码
│   └── webview_bridge/                      # 魅族浏览器 Chromium 桥接源码与补丁脚本
├── configs/flyme3/
│   ├── config.ini.template                  # Flyme 3 AVD config.ini 模板
│   └── source.properties                    # android-19 x86 sysdir 元数据
└── docs/screenshots/flyme3/                 # 验证截图
```

## 关键适配与修复

1. **4 核 x86 架构与框架适配**：基于 `android-19` `x86`（`r06`）内核与底层库移植 Flyme 3.8.5A，自动 stub 私有硬件 JNI，对齐 `Bitmap$Config` 枚举与 `ActionbarAnimator` 动画空指针，修复 `LocalSocketImpl.close_native` 与 `Vpn.jniProtect` 签名兼容。
2. **魅族原版浏览器桥接**：保留 Flyme 3 `priv-app/Browser.apk`，通过 [ChromiumBridge.java](../src/flyme3/webview_bridge/src/android/webview/ChromiumBridge.java) 桥接至 x86 `webviewchromium`，修复错误页资源 ID（`loaderror`/`nodomain`）。
3. **系统应用与首次启动修复**：屏蔽 `MzCloudService` 无效架构提示弹窗；修复设置中蓝牙页面空指针崩溃、`ContactsProvider` 首次启动 `mkdirs()` 竞态导致的 `android.process.acore` 崩溃，以及缺失 `KeypressInvalid.ogg` 导致的 `SoundPool` 报错。
4. **存储与虚拟 WLAN**：使用 `StatFs` 动态计算 `MmcStatFs` 分区容量（`0.98 GB`）；在 `WifiStateMachine` 中提供由 `eth0`（`10.0.2.15/24`）承载的虚拟 `AndroidWifi`。
5. **Intel Houdini 4.1.1b ARM 转译**：集成 `libhoudini.so`（`4.1.1b_x.45721`）与 Android-x86 4.4-r5 `libdvm.so`，通过 [libdvm_houdini.cpp](../src/flyme3/libdvm_houdini.cpp) 运行时 hook `libandroid_runtime.so` 的 `loadNativeCode_native` 支持 `NativeActivity` ARMv7 应用，并在 `NativeLibraryHelper` 中补充 `armeabi` 回退。
6. **GLESv2 文本渲染修复**：NOP 掉 `libGLESv2_enc.so+0x26cb6` 的过期 VBO 越界跳过判断，修复 `Minecraft PE Alpha v0.14.3` 主界面文字显示为纯色方块的问题。

## 本地目录与启动

仓库根目录放置 `.gitignore` 已排除的本地组件后，直接双击 [启动魅族MX2_Flyme3.bat](../启动魅族MX2_Flyme3.bat)：

- `emulator_v30/emulator/`：Android Emulator `v30.2.2`（`build_id 6885378`）
- `sdk_mini/system-images/android-19/default/x86/`：`kernel-ranchu`、`ramdisk.img`、`system.img`、`userdata.img`、`build.prop`、`advancedFeatures.ini`、`source.properties`
- `avd_home/Meizu_MX2_Flyme3_x86.avd/`：基于 [config.ini.template](../configs/flyme3/config.ini.template) 的 `config.ini` 与运行时磁盘镜像

```text
emulator.exe -avd Meizu_MX2_Flyme3_x86 -cores 4 -memory 1536 -gpu angle_indirect -no-snapshot -scale 0.65 -port 5558
```
