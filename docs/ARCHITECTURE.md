# 系统架构设计 (ARCHITECTURE)

## 1. 系统定位与职责边界

`loom-motion` 位于 **Weaver（上层视觉与决策大脑）** 与 **GRBL 固件（底层 C++ 硬实时步进脉冲发生器）** 之间：

- **上游输入（Weaver → loom-motion）**：仅传递业务级 `ActionIntent`（目标 `phone_id`、动作类型 `tap`/`swipe`/`move`、屏幕像素坐标与可选可点击区域 `bbox`、拟人化配置名）。上游完全不感知毫米坐标、龙门行程或 G-code 语法。
- **下游输出（loom-motion → GRBL / Simulator）**：输出经过安全校验的标准 G-code 文本行流，并负责串口流控、状态回报解析与急停中断。
- **明确不做的事**：本模块不包含 OpenCV 图像识别、OCR、LLM 决策或业务养号排班。

## 2. 核心数据流与反馈闭环

```text
[Weaver 上层意图: ActionIntent]
        │
        ▼
┌──────────────────────────────────────────────────────────┐
│                  MotionController (Python)               │
│                                                          │
│  [1. CoordinateMapper]   (u, v) + phone_id ─► (X, Y mm)  │
│            │                                             │
│            ▼                                             │
│  [2. KinematicsEngine]   高斯偏移 / 贝塞尔弧线 / 速度整形  │
│            │                                             │
│            ▼                                             │
│  [3. SafetyGuard]        XY软限位 / Z轴互锁 / 电磁铁超时   │
│            │ (拦截则抛出 SafetyViolationError，绝不下发)   │
│            ▼                                             │
│  [4. GCodeCompiler]      MotionPlan ─► G-code 文本流      │
└───────────────────────────┬──────────────────────────────┘
                            │
                            ▼
            ┌───────────────────────────────┐
            │   Transport Protocol (接口)    │
            │  send_line / stream / estop   │
            └───────┬───────────────┬───────┘
                    │               │
          (无硬件验证模式)     (真机运行模式)
                    ▼               ▼
       [MockSerialTransport] [GrblSerialTransport]
                    │               │ (ok / error / ALARM 反馈闭环)
                    ▼               ▼
       [2D Trajectory Plot]  [GRBL MCU → CoreXY + 电磁铁]
```

## 3. 关键架构决策

1. **为什么把 `SafetyGuard` 放在 `KinematicsEngine` 之后、`GCodeCompiler` 之前？**
   拟人化算法会注入随机偏移和贝塞尔控制点弯曲，可能导致原本合法的屏幕点在随机化后漂移出安全边界。放在运动学之后校验，可以 100% 兜底算法产生的越界轨迹。
2. **为什么引入显式的 `MotionPlan` 中间表示（IR）？**
   将“几何与时间语义（点序列、速度、Z 轴状态、停留时长）”和“特定固件语法（GRBL G-code）”分离。安全护栏和 2D 仿真器直接消费 `MotionPlan`，无需反向解析 G-code 字符串；未来若更换 Marlin 或 Klipper 固件，只需替换 `compiler.py`。
3. **可复现的随机性（Deterministic Seed）**
   所有拟人化随机采样必须通过显式传入的 `numpy.random.Generator`（支持指定 `seed`）完成，禁止调用全局 `random` 或 `np.random` 状态，确保自动化测试 100% 可复现、问题轨迹可重放。
4. **故障安全原则（Fail-Closed）**
   任何配置缺失、标定矩阵奇异、坐标越界、串口超时或 GRBL 报错，必须立即中断当前指令流并尝试发送 `M5`（强制断电抬起电磁铁），防止线圈烧毁或拖划屏幕。
