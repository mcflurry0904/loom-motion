# loom-motion

`loom-motion` 为 Loom / Weaver 生成运动轨迹和 G-code。

Weaver 传入点击、滑动、长按等交互意图。本项目依次完成 **坐标映射 → 拟人化运动学 → 安全护栏校验 → G-code 编译** 四步，输出 GRBL 可执行的 G-code。没有硬件时，可用 2D 仿真器查看轨迹。

## 核心特性

- **坐标标定**：用纯 NumPy 求单应性矩阵（Homography），把倾斜摆放的手机屏幕像素 `(u, v)` 映射到龙门架物理坐标 `(X, Y mm)`。
- **点击与滑动轨迹**：
  - 点击：截断二维高斯随机落点偏移 + 随机按压停留时长（Dwell Time）。
  - 滑动：三阶贝塞尔弧线轨迹 + 余弦 S 型加减速速度整形（非匀速、非直线）。
- **安全检查**：拦截超出 XY 行程的轨迹；Z 轴下压时禁止跨手机空移；限制电磁铁单次通电时间，防止线圈过热。
- **两种传输方式**：无硬件仿真使用 `MockSerialTransport`；连接 GRBL 主控板的 USB 串口使用 `GrblSerialTransport`。

## GitHub CI（无硬件仿真模式）

GitHub Actions 的 [CI 工作流](.github/workflows/ci.yml) 在 push、Pull Request 或手动触发时运行。它使用 Python 3.11 和 pip 缓存，执行 `ruff`、`mypy`、带覆盖率的 `pytest` 和 CLI 冒烟测试；四个核心模块的覆盖率都须达到 90%。工作流还会生成仿真图，并上传为 `demo-trajectory` 产物。

推送代码或提交 PR 后，可在 GitHub 查看结果。手动运行入口是 **Actions → CI → Run workflow**；仿真图在该次运行的 **Artifacts** 中下载。

## 目录说明

- `config/`：硬件行程、手机标定和轨迹参数。
- `docs/`：架构、详细设计、部署、测试验收和开发计划。
- `CODEX_PROMPT.md`：供 CodeX / CodingAgent 使用的开发提示词。
- `src/loom_motion/`：核心源码包。
- `tests/`：单元、统计、安全边界和端到端测试。
