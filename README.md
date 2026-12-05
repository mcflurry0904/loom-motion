# loom-motion

**Loom / Weaver** 项目的核心运动控制与拟人化 G-code 生成引擎。

本仓库负责将上层视觉/决策层（Weaver）输出的抽象交互意图（点击、滑动、长按），通过 **坐标映射 → 拟人化运动学 → 安全护栏校验 → G-code 编译** 四级流水线，转换为可供 GRBL 固件直接执行的标准 G-code 指令流，并内置无硬件 2D 轨迹仿真器。

## 核心特性

- **纯数学零重依赖标定**：基于纯 NumPy 单应性矩阵（Homography），将任意倾斜摆放的手机屏幕像素 `(u, v)` 映射到龙门架全局物理坐标 `(X, Y mm)`。
- **抗风控拟人化运动学**：
  - 点击：截断二维高斯随机落点偏移 + 随机按压停留时长（Dwell Time）。
  - 滑动：三阶贝塞尔弧线轨迹 + 余弦 S 型加减速速度整形（非匀速、非直线）。
- **硬性物理安全护栏**：XY 软限位拦截、跨手机移动 Z 轴强制抬起互锁、电磁铁单次最大通电防烧保护。
- **软硬解耦双模执行**：同一套核心流水线无缝切换 `MockSerialTransport`（无硬件 2D 仿真）与 `GrblSerialTransport`（真实 USB 串口）。

## 快速开始（无硬件仿真模式）

```bash
# 1. 创建虚拟环境并安装开发依赖
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 2. 运行全套自动化测试
pytest -v --cov=loom_motion

# 3. 生成拟人化点击与滑动演示轨迹并输出 2D 可视化图片
loom-motion simulate \
  --machine config/machine.yaml \
  --phones config/phones.yaml \
  --output artifacts/demo_trajectory.png
```

## 目录说明

- `config/`：硬件行程、手机矩阵标定与拟人化参数配置。
- `docs/`：架构、详细设计、部署手册、测试验收标准与开发计划。
- `CODEX_PROMPT.md`：直接交给 CodeX / CodingAgent 开工的提示词。
- `src/loom_motion/`：核心源码包。
- `tests/`：单元、统计、安全红线与端到端测试。
