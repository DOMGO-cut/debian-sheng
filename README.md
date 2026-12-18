# debian-sheng

> **项目状态**  
> 本项目仍处于**早期开发阶段**，部分功能可能尚不完善，构建结果也可能存在未知问题。  
> 如遇到问题，欢迎提交 [Issue](https://github.com/ianchb/debian-sheng/issues)。

---

## 概述

本项目使用 **GitHub Actions** 为小米平板 6S Pro（`sheng`）自动构建 Debian 根文件系统，生成可直接刷入的 `rootfs.img` 与 `boot.img`。  
只需在你的仓库中触发一次工作流，即可获得开箱即用的 Debian 环境。

---

## 快速开始

### 1. Fork 并启用 Actions

点击右上角的 **Fork** 按钮，将本仓库复制到你的 GitHub 账号下。

> <img width="718" height="139" alt="image" src="https://github.com/user-attachments/assets/a4504501-fc6d-4dac-9306-0d80df909a2c" />

进入你 Fork 后仓库的 **Actions** 标签页。  
如果 Actions 处于禁用状态，请点击 `I understand my workflows, go ahead and enable them`。

> <img width="853" height="94" alt="image" src="https://github.com/user-attachments/assets/2c478313-194c-4505-9d78-593e642e6f51" />

### 2. 运行构建工作流

在 **Actions** 页面左侧边栏选择 **"Build RootFS"**，然后点击右侧的 **Run workflow** 下拉菜单。

你会看到一系列可配置选项（详见 [高级配置](#高级配置)）。  
如果保持默认不做修改，将按**默认配置**直接构建。

> <img width="546" height="256" alt="image" src="https://github.com/user-attachments/assets/b109244d-ed3c-4f83-b6d0-5434fae64e68" />

点击绿色的 **Run workflow** 按钮开始构建。

> <img width="588" height="1058" alt="image" src="https://github.com/user-attachments/assets/33515229-3f18-431d-8966-04f3d42c9ea7" />

### 3. 下载构建产物

工作流运行完成后，打开该次运行的摘要页面。  
在页面底部的 **Artifacts** 区域下载 `rootfs.img` 和 `boot.img`。

> <img width="1454" height="1141" alt="image" src="https://github.com/user-attachments/assets/5f750de4-f124-4f13-bfa4-9432125f3906" />

---

## 高级配置

通过 `workflow_dispatch` 手动触发 **Build RootFS** 工作流时，支持以下输入参数：

| 参数 | 说明 | 可选项 | 默认值 |
|------|------|--------|--------|
| **Debian Version** | 要安装的 Debian 版本（Trixie = Debian 13，Forky = Debian 14） | `trixie` / `forky` | `trixie` |
| **Desktop Environment** | 预装桌面环境。选择 `server` 则构建无图形界面的纯命令行系统。 | `GNOME` / `KDE Plasma` / `server` | `KDE Plasma` |
| **Plasma Mobile** | 当桌面环境为 `KDE Plasma` 时，改用 `plasma-mobile` 替代 `plasma-desktop`。 | `true` / `false` | `false` |
| **Autologin** | 是否为创建的用户启用自动登录。 | `true` / `false` | `true` |
| **Username** | 普通非 root 用户的用户名。 | 字符串 | `username` |
| **Hostname** | 系统主机名。 | 字符串 | `xiaomi-sheng` |
| **System language** | 生成根文件系统的系统语言环境。选择 `None (C.UTF-8)` 将保持默认环境；选择其他语言时会同时生成对应语言和 `en_US.UTF-8`，并设为系统默认语言。 | `None (C.UTF-8)` / `en_US.UTF-8` / `zh_CN.UTF-8` / `zh_TW.UTF-8` / `ja_JP.UTF-8` / `ko_KR.UTF-8` / `de_DE.UTF-8` / `fr_FR.UTF-8` / `es_ES.UTF-8` / `ru_RU.UTF-8` | `None (C.UTF-8)` |
| **Boot mode** | 决定 Debian 从哪个分区启动，详见 [刷入设备](#刷入设备) 章节。 | `single (userdata)` – 使用整个 `userdata` 分区；<br> `dual (linux)` – 使用独立的 `linux` 分区（双系统）；<br> `custom` – 使用自定义分区名（需在下方填写） | `dual (linux)` |
| **Quiet boot** | 启用带 Plymouth 开机动画的静默启动。使用预编译内核时会选择 `_plymouth.img` 启动镜像；自定义编译内核时会在启动参数追加 `quiet splash plymouth.ignore-serial-consoles fbcon=map:1`。当桌面环境为 `server` 时此项无效。 | `true` / `false` | `true` |
| **Custom partition** | 要刷入 rootfs 的自定义分区名。**仅当 Boot mode 为 `custom` 时必填。** | 任意分区名（例如 `debian`） | *（空）* |
| **Kernel source** | 内核镜像的获取方式。**当 Boot mode 为 `custom` 时不可使用 `prebuilt`。** | `prebuilt` – 使用来自 [ianchb/sm8550-mainline](https://github.com/ianchb/sm8550-mainline) 的预编译内核；<br> `custom_build` – 从下方指定的仓库拉取源码并编译内核 | `prebuilt` |
| **Kernel Repo URL** | 自定义内核的 Git 仓库地址。**当 Kernel source 为 `custom_build` 时必填。** | 合法的 Git URL | `https://github.com/ianchb/sm8550-mainline` |
| **Kernel Branch** | 从内核仓库检出的分支名。**当 Kernel source 为 `custom_build` 时必填。** | 分支名 | `sheng-7.3.4` |
| **Kernel Config** | 内核仓库中的配置文件名。**当 Kernel source 为 `custom_build` 时必填。** | 文件名（例如 `sm8550.config`） | `sm8550.config` |
| **Firmware Repo URL** | 设备固件文件所在的 Git 仓库地址。 | 合法的 Git URL | `https://github.com/ianchb/sheng-firmware` |
| **Firmware Branch** | 从固件仓库检出的分支名。 | 分支名 | `master` |

> **注意事项**  
> - 如需设置自定义密码，**必须**在运行工作流前创建一个名为 `ROOTFS_PASSWORD` 的仓库 Secret。工作流会将其映射为环境变量，并同时作为新建用户与 `root` 的密码。  
> - 如果未设置 `ROOTFS_PASSWORD`，镜像仍可正常构建，但密码会回退为不安全的默认值：`password`。  
> - 如果选择了 **Boot mode = `custom`**，则**必须**填写 **Custom partition** 字段。  
> - 如果选择了 **Kernel source = `custom_build`**，则**必须**填写 **Kernel Repo URL**、**Kernel Branch** 和 **Kernel Config** 字段。

---

## 关于部分专用软件包

| 软件包 | 说明 |
|--------|------|
| [xiaomi-mipps-auth](https://github.com/ianchb/xiaomi-mipps-auth) | 插入充电器时自动进行 MIPPS 快充协议认证，支持最高 120W 快充并提供充电通知。 |
| [xiaomi-charger-mode](https://github.com/ianchb/xiaomi-charger-mode) | 关机状态下插电时显示简洁充电界面，避免直接拉起完整系统启动。 |
| [xiaomi-sheng-thp](https://github.com/ianchb/xiaomi-sheng-thp) | 处理屏幕触控数据，支持手指触控与手写笔输入。 |
| [xiaomi-pen-status](https://github.com/ianchb/xiaomi-pen-status) | 显示手写笔连接状态与电量，并自动尝试初始化蓝牙配对连接。 |
| [xiaomi-sheng-fingerprint](https://github.com/ianchb/xiaomi-sheng-fingerprint) | 提供基于 TEE 的指纹识别支持，包含对 `libfprint` 和 `fprintd` 的适配补丁。 |
| [xiaomi-sheng-keyboard-helper](https://github.com/ianchb/xiaomi-sheng-keyboard-helper) | 支持官方键盘上的麦克风指示灯，并根据键盘开合角度自动禁用键盘输入。 |

---

## 刷入设备

### 前置条件

- 设备已**解锁 Bootloader**。
- 已刷入 **TWRP** Recovery。
- 电脑端已正确配置 `fastboot` 工具。

> **警告**  
> 以下操作会修改设备分区，存在变砖或数据丢失风险。请务必提前备份重要数据，并确认你理解每一条命令的作用。

### 分区设置（两种模式）

1. **双系统（保留原系统）**  
   在 TWRP 中使用 `parted` 缩小 `userdata` 分区，并在末尾新建一个分区（例如命名为 `linux`）。  
   *具体的 parted 命令取决于你的设备存储容量与分区布局，此处仅提供思路。可参考 [alghiffaryfa19/Linux-xiaomi-sheng](https://github.com/alghiffaryfa19/Linux-xiaomi-sheng) 获取更多信息。*

2. **单系统（完全替换原系统）**  
   直接使用 `userdata` 分区作为 Debian 系统分区（会清空原有所有数据）。

### 刷入镜像

以下命令假设：
- 使用 **B 槽（slot B）** 启动 Debian
- Debian 根分区名称为 **linux**

```bash
# 1. 清空 dtbo_b
fastboot erase dtbo_b

# 2. 刷入内核启动镜像
fastboot flash boot_b boot.img

# 3. 将根文件系统刷入 linux 分区
fastboot flash linux rootfs.img

# 4. 重启设备
fastboot reboot
```

重启后，设备将从 B 槽启动并进入 Debian 系统。

---

## 致谢

本项目得益于以下社区开发者与项目的卓越工作和支持：

- **map220v** – 提供了 TWRP、主线内核移植以及大量使 Linux 能在小米平板 6S Pro（`sheng`）上运行的设备专属适配。
- **alghiffaryfa19** – 提供了原始构建脚本，本项目在其基础上衍生并进行了定制改进。
