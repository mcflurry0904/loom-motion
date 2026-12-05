# 系统架构设计 (ARCHITECTURE)

## 1. 系统定位与职责边界

`loom-motion` 接收 Weaver 的动作意图，生成发给 GRBL 固件的指令。GRBL 的 C++ 代码负责实时产生步进脉冲。

- **上游输入（Weaver → loom-motion）**：`ActionIntent` 包含目标 `phone_id`、动作类型 `tap`/`swipe`/`move`、屏幕像素坐标，以及可选的点击区域 `bbox`（代码字段为 `bbox_px`）。拟人化配置名在创建 `MotionController` 时确定。Weaver 不需要处理毫米坐标、龙门行程或 G-code 语法。
- **下游输出（loom-motion → GRBL / Simulator）**：先检查轨迹安全性，再输出 G-code 文本行；串口传输负责逐行等待响应、识别报错和急停。
- **职责范围**：不包含 OpenCV 图像识别、OCR、LLM 决策或业务养号排班。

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
   随机偏移和贝塞尔弯曲可能让原本合法的屏幕点越界。因此先生成轨迹，再由 `SafetyGuard` 检查所有落点和移动段；越界轨迹不会进入编译阶段。即使运动学层重采样，安全检查仍负责 100% 拦截越界结果。
2. **为什么引入显式的 `MotionPlan` 中间表示（IR）？**
   `MotionPlan` 保存点序列、速度、Z 轴状态和停留时长；`compiler.py` 再将其转成 GRBL G-code。安全检查和 2D 仿真器直接读取 `MotionPlan`，不用解析 G-code。改用 Marlin 或 Klipper 时，主要需要替换 `compiler.py`。
3. **可复现的随机性（Deterministic Seed）**
   所有随机采样都使用显式传入的 `numpy.random.Generator`，可指定 `seed`。代码不使用全局 `random` 或 `np.random` 状态，因此测试可以 100% 复现采样结果，也能重放出问题的轨迹。
4. **故障安全原则（Fail-Closed）**
   配置缺失、标定矩阵奇异或坐标越界会阻止指令下发。串口超时或 GRBL 报错会中断发送，并按 `!`、`\x18`、配置的 `up_command` 顺序尝试急停；电磁铁模式默认使用 `M5` 断电抬笔，避免线圈持续通电或触控头拖划屏幕。
