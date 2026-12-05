# 运行方式与部署手册 (RUN_AND_DEPLOY)

## 1. 本地无硬件开发与仿真运行

以下命令在仓库根目录执行。

```bash
# 安装依赖
pip install -e ".[dev]"

# 运行静态检查与类型检查
ruff check src tests
mypy src

# 运行单次点击/滑动并输出 G-code 文本到终端
loom-motion dry-run --action tap --phone phone_01 --u 540 --v 1200

# 生成 50 次拟人点击 + 10 次拟人滑动的 2D 仿真图
loom-motion simulate \
  --machine config/machine.yaml \
  --phones config/phones.yaml \
  --seed 42 \
  --output artifacts/sim_report.png
```

代码块中“50 次拟人点击 + 10 次拟人滑动”是旧注释。当前演示由 `phones.yaml` 决定手机列表，`_demo_intents()` 对每台手机生成 12 次点击和 1 次滑动。

## 2. 真机联调前置检查（首次接通雕刻机机架必做）

1. **空载无手机测试**：首次通电时不要摆放手机。先在底盘铺白纸，把导电硅胶头换成普通软笔芯，或让触控头保持悬空。
2. **验证 GRBL 基础参数**：连接串口后发送 `$$`，核对 `$20=1`（固件软限位）、`$22=1`（回零）、`$130=400`、`$131=400`，并确认行程与 `config/machine.yaml` 一致。
3. **验证电磁铁极性**：单独发送 `M3 S1000` 检查下压，立即发送 `M5` 检查弹起。连续通电不要超过 1 秒，同时检查是否明显发热。
4. **四点手眼标定**：手动移动龙门架，依次触碰每台手机槽位的四个角点，把机械坐标写入 `config/phones.yaml`。

## 3. 工控机 / Linux（Ubuntu / Debian / 树莓派）生产部署

### 3.1 固定 USB 串口设备名（防重启后 `/dev/ttyUSB0` 漂移）
先查主控板（常见 CH340 / CP2102）的 `idVendor`、`idProduct` 和 `serial`：
```bash
udevadm info -a -n /dev/ttyUSB0 | grep -E "idVendor|idProduct|serial"
```
创建 `/etc/udev/rules.d/99-loom-grbl.rules`：
```udev
SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", SYMLINK+="ttyLoomGRBL", MODE="0666"
```
重载规则，再将运行用户加入 `dialout` 组：
```bash
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG dialout $USER
```

### 3.2 服务化部署（与 Weaver 集成）
Weaver 主进程可以直接 `import` Python 包 `loom_motion`；多机柜部署时，也可以用 Systemd 托管 `loom-motion`：
- 使用固定虚拟环境 `/opt/loom/.venv/bin/python`。
- 配置文件外置在 `/etc/loom/`，与代码目录解耦。
- 日志采用结构化 JSON 输出至 `journald`。
