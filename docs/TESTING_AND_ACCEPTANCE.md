# 自动化测试策略与验收标准 (TESTING_AND_ACCEPTANCE)

## 1. 自动化测试分层

| 测试层 | 文件 | 验证目标 |
| :--- | :--- | :--- |
| **坐标标定单测** | `tests/test_calibration.py` | 4 个角点的还原误差 < 1e-6 mm；检查倾斜/旋转与透视变换、共线点报错、手机安全区边界 |
| **运动学统计测试** | `tests/test_kinematics.py` | 固定 seed 可复现；蒙特卡洛 1000 次采样检查点击落点 100% 留在 bbox 内且方差符合配置；滑动轨迹最大法向偏差 > 0.5mm，速度两端慢、中间快 |
| **安全边界测试** | `tests/test_safety.py` | 拦截 XY 越界、Z 轴下压时的 `rapid`、跨手机拖动、连续吸合超过 `max_continuous_on_ms`、结束时未抬笔 |
| **编译器单测** | `tests/test_compiler.py` | 检查 G-code 指令格式与顺序、`G4 P` 从毫秒换算到秒、三种 Z 轴模式的输出 |
| **串口协议测试** | `tests/test_transport.py` | 用伪串口验证 `ok` 流控；`error:9`、`ALARM:1` 和超时触发 `emergency_stop()`；检查 `M5` 及其他配置的抬笔指令 |
| **端到端仿真测试** | `tests/test_e2e_pipeline.py` | 加载 YAML、生成多机动作、检查安全边界、Mock 执行、导出非空的 2D PNG 图 |

## 2. 最终验收标准（Definition of Done）

验收时检查以下项目：

1. **静态检查与类型检查通过**：
   - `ruff check src tests` 退出码为 `0`。
   - `mypy src` 退出码为 `0`（strict 模式）。
2. **测试与覆盖率达标**：
   - `pytest -v --cov=loom_motion --cov-report=term-missing` 全部通过。
   - 核心模块（`calibration.py`、`kinematics.py`、`safety.py`、`compiler.py`）行覆盖率 **>= 90%**。
3. **不安全的动作不下发**：
   - 输入恶意越界坐标、超长按压（5000ms）或跨手机滑动意图时，`MotionController` 均须抛出 `SafetyViolationError`，底层 `Transport` 收到的指令行数须为 `0`，拦截率为 100%。
4. **仿真图可检查**：
   - `loom-motion simulate` 须在 3 秒内生成 2D 轨迹图；图中能区分手机框、空移虚线、按速度渐变着色的弯曲滑动轨迹，以及聚集在按钮中心附近的随机点击落点。
5. **配置与随机性**：
   - 不使用全局随机状态；关键阈值从 YAML 配置读取，配置路径可通过 CLI 参数覆盖默认值，不在运动控制逻辑中硬编码路径。
