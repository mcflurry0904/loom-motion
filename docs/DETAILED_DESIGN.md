# 详细设计说明书 (DETAILED_DESIGN)

## 1. 核心数据契约 (`models.py`)

跨层数据用 Pydantic v2 `BaseModel` 定义，并启用严格类型校验：

### 1.1 上游意图 (`ActionIntent`)
- `TapIntent`:
  - `phone_id: str`
  - `pixel_xy: tuple[float, float]`（目标中心像素）
  - `bbox_px: tuple[float, float, float, float] | None`（可选 `(u_min, v_min, u_max, v_max)`，限制随机落点不超出点击区域）
  - `dwell_ms: float | None`（未指定时随机采样）
- `SwipeIntent`:
  - `phone_id: str`
  - `start_px: tuple[float, float]`
  - `end_px: tuple[float, float]`
  - `duration_ms: float | None`（期望的滑动总时长，如 250~600ms）
- `MoveIntent`:
  - `target_mm: tuple[float, float]`（用于回零、避让摄像头等不接触屏幕的移动）

### 1.2 中间表示 (`MotionSegment` & `MotionPlan`)
- `MotionSegment`:
  - `kind: Literal["rapid", "linear", "z_down", "z_up", "dwell"]`
  - `target_xy_mm: tuple[float, float] | None`
  - `feedrate_mm_min: float | None`
  - `duration_ms: float`（预估或精确耗时，用于统计电磁铁通电时间）
  - `phone_id: str | None`（用于检查 Z 轴下压时是否越出当前手机）
- `MotionPlan`:
  - `segments: list[MotionSegment]`
  - `estimated_total_ms: float`

### 1.3 编译产物 (`GCodeProgram`)
- `lines: list[str]`（ASCII 指令行，不含空行和尾随空白）
- `source_plan: MotionPlan`

---

## 2. 模块一：坐标映射层 (`calibration.py`)

### 算法：4 点直接线性变换（DLT）求单应性矩阵 H
给定 4 组 `(u_i, v_i) <-> (X_i, Y_i)` 对应点，建立 `8 x 8` 方程组 `A h = b`，用 `np.linalg.solve` 求出 `3 x 3` 矩阵 `H`，其中 `h_33 = 1`：
- 4 个标定点共线或条件数过大（`cond > 1e8`）时，抛出 `CalibrationError`，不继续使用该标定。
- `is_inside_phone_safe_zone(phone_id, x_mm, y_mm)` 用 `H^-1` 把物理点换回像素坐标，再检查 `[0, W] x [0, H]` 范围和 `safe_margin_mm`。

---

## 3. 模块二：拟人化运动学引擎 (`kinematics.py`)

### 3.1 点击（Tap）拟人化
1. **落点偏移**：从二维高斯分布采样（默认 sigma = 1.2 mm），只接受最大半径内的点。若提供 `bbox_px`，则反算像素坐标并检查边界，确保落点 100% 留在按钮内；原始目标在安全区内时，还会避开屏幕边缘安全禁区。
2. **停留时长**：从正态分布采样（默认均值 85ms，标准差 20ms），结果限制在 `[45ms, 150ms]`。
3. **动作序列**：`rapid(移至落点, Z抬起)` -> `z_down` -> `dwell(停留)` -> `z_up`。

### 3.2 滑动（Swipe）拟人化
1. **起终点微扰**：起点和终点各加一次高斯偏移（默认 sigma = 1.0 mm）。若原始点在安全区内，偏移点和后续离散点都须留在安全区，否则重新采样。
2. **三阶贝塞尔弧线**：
   - 计算起终点向量 `d = P3 - P0`、长度 `L = ||d||` 和单位法向量 `n`。
   - 控制点 `P1, P2` 沿 `d` 方向分别取 `t1 in [0.25, 0.4]`、`t2 in [0.6, 0.75]`，沿 `n` 偏移 `+- kappa * L`。`kappa ~ N(0.06, 0.03)`，截断至 `[-0.15, 0.15]`；当前实现将同一次采样的偏移量用于两个控制点。
3. **非匀速离散化与速度整形**：
   - 采样点数 `N = clip(floor(L / 1.5), 12, 40)`。
   - 速度按 `v(t) = v_min + (v_peak - v_min) * sin(pi * t)^0.8` 变化。根据目标时长 `duration_ms` 求 `v_peak`，并限制在 `[swipe_min, swipe_max]`；默认时长若无法满足速度上限，则延长到可执行的时长。
4. **动作序列**：`rapid(至起点)` -> `z_down` -> `dwell(起步微停 15~35ms)` -> `N 段 linear(各带独立 F 进给率)` -> `dwell(收尾微停 10~25ms)` -> `z_up`。

---

## 4. 模块三：安全护栏 (`safety.py`)

`SafetyGuard.validate(plan, current_state)` 依次检查以下四项。任一项失败就抛出说明原因的 `SafetyViolationError`：

1. **XY 软限位校验**：所有含 `target_xy_mm` 的段必须满足 `x_min <= x <= x_max` 且 `y_min <= y <= y_max`。
2. **Z 轴状态机与跨机互锁**：
   - 记录 `z_is_down: bool`。
   - `z_is_down == True` 时遇到 `rapid` 段就拦截，防止触控头拖着空移。
   - `z_is_down == True` 时执行 `linear`，起点和终点必须属于同一 `phone_id`，且都在该手机安全区内。
   - 计划结束时要求 `z_is_down == False`，即最后已抬笔。
3. **电磁铁热保护（防烧线圈）**：
   - 累计 `z_down` 到 `z_up` 之间的 `duration_ms`；线性移动还按距离和进给率计算最短耗时，取较大值。单次连续吸合时间 `> max_continuous_on_ms`（如 1500ms）时拦截。
   - 两次动作之间，从 `z_up` 到下一次 `z_down` 的间隔须满足 `min_cooldown_ms`；分次执行时按实际经过时间补足冷却。
4. **速度限幅校验**：所有 `feedrate_mm_min` 必须在配置允许范围内。

---

## 5. 模块四：G-code 编译器 (`compiler.py`)

- 开头声明单位与坐标模式：`G21`（毫米）、`G90`（绝对坐标）。
- 指令映射：
  - `rapid` -> `G0 X{x:.3f} Y{y:.3f}`
  - `linear` -> `G1 X{x:.3f} Y{y:.3f} F{f:.1f}`
  - `z_down` -> `{down_command}` + `G4 P{engage_delay_sec:.3f}`
  - `z_up` -> `{up_command}` + `G4 P{release_delay_sec:.3f}`
  - `dwell` -> `G4 P{duration_sec:.3f}`（GRBL 默认 `G4 P` 单位为秒）
- 坐标保留 3 位小数。

---

## 6. 模块五：双模传输层 (`transport/`) 与 2D 仿真器 (`simulator/`)

### 6.1 统一接口 (`Transport` Protocol)
```python
class Transport(Protocol):
    def connect(self) -> None: ...
    def disconnect(self) -> None: ...
    def send_line(self, line: str) -> str: ...
    def execute_program(self, program: GCodeProgram) -> ExecutionReport: ...
    def emergency_stop(self) -> None: ...
```

### 6.2 `GrblSerialTransport`（真机串口）
- 使用 Simple Send-Response 协议：逐行发送 `line + "\n"`，读到 `ok` 才发送下一行。收到 `error:N`、`ALARM:N` 或超时后，调用 `emergency_stop()`，按 `!`、`\x18`、`up_command` 顺序发送并抛出 `GrblExecutionError`；电磁铁模式的 `up_command` 默认为 `M5`。连接时等待 GRBL 启动并清空欢迎信息，等待时长由 `startup_delay_sec` 配置。
- `execute_program` 末尾发送 `G4 P0`，等待 GRBL 执行完规划队列中的动作。

### 6.3 `MockSerialTransport` + `2D Visualizer`
- 记录收到的 G-code 和 `MotionPlan` 中的轨迹段；段类型记录 Z 轴下压与抬起动作。
- `visualizer.py` 用 Matplotlib 绘制工作区边界、手机框、空移虚线、按速度着色的滑动曲线和点击落点。
