# 详细设计说明书 (DETAILED_DESIGN)

## 1. 核心数据契约 (`models.py`)

所有跨层数据使用 Pydantic v2 `BaseModel` 定义，开启严格类型校验：

### 1.1 上游意图 (`ActionIntent`)
- `TapIntent`:
  - `phone_id: str`
  - `pixel_xy: tuple[float, float]`（目标中心像素）
  - `bbox_px: tuple[float, float, float, float] | None`（可选 `(u_min, v_min, u_max, v_max)`，用于限制随机偏移不点偏）
  - `dwell_ms: float | None`（不传则由运动学引擎随机采样）
- `SwipeIntent`:
  - `phone_id: str`
  - `start_px: tuple[float, float]`
  - `end_px: tuple[float, float]`
  - `duration_ms: float | None`（期望滑动总时长，如 250~600ms）
- `MoveIntent`:
  - `target_mm: tuple[float, float]`（用于回零、避让摄像头等纯空移）

### 1.2 中间表示 (`MotionSegment` & `MotionPlan`)
- `MotionSegment`:
  - `kind: Literal["rapid", "linear", "z_down", "z_up", "dwell"]`
  - `target_xy_mm: tuple[float, float] | None`
  - `feedrate_mm_min: float | None`
  - `duration_ms: float`（预估或精确耗时，供电磁铁防烧统计使用）
  - `phone_id: str | None`（用于校验 Z 轴下压时是否越出当前手机边界）
- `MotionPlan`:
  - `segments: list[MotionSegment]`
  - `estimated_total_ms: float`

### 1.3 编译产物 (`GCodeProgram`)
- `lines: list[str]`（纯 ASCII 指令行，不含空行与尾随空白）
- `source_plan: MotionPlan`

---

## 2. 模块一：坐标映射层 (`calibration.py`)

### 算法：4 点直接线性变换（DLT）求单应性矩阵 H
给定 4 组对应点 `(u_i, v_i) <-> (X_i, Y_i)`，构建 `8 x 8` 线性方程组 `A h = b` 并使用 `np.linalg.solve` 求解 `3 x 3` 矩阵 `H`（令 `h_33 = 1`）：
- 若 4 个标定点共线或矩阵条件数过大（`cond > 1e8`），加载阶段立即抛出 `CalibrationError`。
- 提供 `is_inside_phone_safe_zone(phone_id, x_mm, y_mm)`：通过将物理点逆变换 `H^-1` 回像素坐标，校验其是否在 `[0, W] x [0, H]` 且满足 `safe_margin_mm`。

---

## 3. 模块二：拟人化运动学引擎 (`kinematics.py`)

### 3.1 点击（Tap）拟人化
1. **落点偏移**：采样二维高斯分布（默认 sigma = 1.2 mm），截断在最大半径（若提供 `bbox_px`，则映射到物理尺寸并确保 100% 落在按钮内部）。
2. **停留时长**：采样截断正态分布（默认均值 85ms，标准差 20ms，区间 `[45ms, 150ms]`）。
3. **动作序列**：`rapid(移至落点, Z抬起)` -> `z_down` -> `dwell(停留)` -> `z_up`。

### 3.2 滑动（Swipe）拟人化
1. **起终点微扰**：对起终点各施加小幅高斯偏移（默认 sigma = 1.0 mm）。
2. **三阶贝塞尔弧线**：
   - 计算起终点向量 `d = P3 - P0`，长度 `L = ||d||`，单位法向量 `n`。
   - 生成两个控制点 `P1, P2`：沿 `d` 方向分别取 `t1 in [0.25, 0.4]`、`t2 in [0.6, 0.75]`，沿法向 `n` 偏移 `+- kappa * L`（弯曲系数 `kappa ~ N(0.06, 0.03)`，截断至 `[-0.15, 0.15]`）。
3. **非匀速离散化与速度整形**：
   - 采样点数 `N = clip(floor(L / 1.5), 12, 40)`。
   - 使用余弦缓动速度剖面：`v(t) = v_min + (v_peak - v_min) * sin(pi * t)^0.8`，根据总目标时长 `duration_ms` 反推 `v_peak`，并限制在 `[swipe_min, swipe_max]`。
4. **动作序列**：`rapid(至起点)` -> `z_down` -> `dwell(起步微停 15~35ms)` -> `N 段 linear(各带独立 F 进给率)` -> `dwell(收尾微停 10~25ms)` -> `z_up`。

---

## 4. 模块三：安全护栏 (`safety.py`)

`SafetyGuard.validate(plan, current_state)` 按顺序执行四道硬性拦截，任一失败立即抛出带详细原因的 `SafetyViolationError`：

1. **XY 软限位校验**：所有含 `target_xy_mm` 的段必须满足 `x_min <= x <= x_max` 且 `y_min <= y <= y_max`。
2. **Z 轴状态机与跨机互锁**：
   - 追踪虚拟状态 `z_is_down: bool`。
   - 遇到 `rapid` 段时，若 `z_is_down == True`，直接拦截（禁止拖笔空移）。
   - 遇到 `linear` 段且 `z_is_down == True` 时，起点与终点必须属于同一 `phone_id` 且位于该手机安全区内，严禁压着触控头跨手机边界。
   - 计划结束时必须保证 `z_is_down == False`（最后必须抬笔）。
3. **电磁铁热保护（防烧线圈）**：
   - 累计从 `z_down` 到 `z_up` 之间所有段的 `duration_ms`。若单次连续吸合时间 `> max_continuous_on_ms`（如 1500ms），直接拦截。
   - 校验两次 `z_up` 与下一次 `z_down` 的间隔是否满足 `min_cooldown_ms`。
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
- 数值格式化：坐标保留 3 位小数。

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
- 采用 Simple Send-Response 协议：逐行发送 `line + "\n"`，阻塞读取响应直到收到 `ok`；若收到 `error:N` 或 `ALARM:N` 或超时，立即触发 `emergency_stop()`（发送 `!`、等待、发送 `M5`、发送 `\x18`）并抛出 `GrblExecutionError`。
- 在 `execute_program` 末尾发送 `G4 P0` 强制清空 GRBL 运动规划队列。

### 6.3 `MockSerialTransport` + `2D Visualizer`
- 记录所有接收到的 G-code、模拟状态机坐标轨迹与 Z 轴按下状态。
- `visualizer.py` 使用 Matplotlib 绘制工作区边界、手机框、空移虚线、按速度着色的滑动曲线及点击落点散点。
