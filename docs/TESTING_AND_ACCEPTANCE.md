# 自动化测试策略与验收标准 (TESTING_AND_ACCEPTANCE)

## 1. 自动化测试分层

| 测试层 | 文件 | 验证目标 |
| :--- | :--- | :--- |
| **坐标标定单测** | `tests/test_calibration.py` | 4 角点精确还原（误差 < 1e-6 mm）、倾斜/旋转手机透视变换精度、共线奇异点报错拦截、手机边界内外判断 |
| **运动学统计测试** | `tests/test_kinematics.py` | 固定 seed 可复现性；蒙特卡洛 1000 次采样验证点击落点 100% 落在 bbox 内且方差符合配置；滑动轨迹点不共线（最大法向偏差 > 0.5mm）；速度剖面呈“两头慢、中间快” |
| **安全护栏红线测试** | `tests/test_safety.py` | XY 越界必拦截；Z 轴按下状态下执行 `rapid` 必拦截；跨手机边界拖动必拦截；连续吸合超 `max_continuous_on_ms` 必拦截；结束未抬笔必拦截 |
| **编译器单测** | `tests/test_compiler.py` | 合法 G-code 格式校验（正则匹配）、`G4 P` 单位换算（毫秒转秒）、三种 Z 轴模式输出正确 |
| **串口协议测试** | `tests/test_transport.py` | 使用伪造串口流验证 `ok` 正常流控、`error:9` / `ALARM:1` / 超时触发 `emergency_stop()` 并发送 `M5` |
| **端到端仿真测试** | `tests/test_e2e_pipeline.py` | 从加载 YAML → 生成多机混合动作 → 过安全护栏 → Mock 执行 → 导出 2D PNG 图且文件非空 |

## 2. 最终验收标准（Definition of Done）

CodeX 完成开发后，必须同时满足以下全部条件才算验收通过：

1. **静态与类型门禁 0 报错**：
   - `ruff check src tests` 退出码为 `0`。
   - `mypy src` 退出码为 `0`（strict 模式）。
2. **测试覆盖率达标**：
   - `pytest -v --cov=loom_motion --cov-report=term-missing` 全部通过。
   - 核心模块（`calibration.py`、`kinematics.py`、`safety.py`、`compiler.py`）行覆盖率 **>= 90%**。
3. **安全护栏 100% 兜底**：
   - 即使故意传入恶意越界坐标、超长按压（5000ms）、跨手机滑动意图，`MotionController` 必须全部抛出 `SafetyViolationError`，且底层 `Transport` 收到的指令行数为 `0`。
4. **肉眼可验证的仿真产物**：
   - 运行 `loom-motion simulate` 能在 3 秒内生成清晰的 2D 轨迹图，图上可清晰区分手机框、空移虚线、带弧度与速度色彩渐变的滑动曲线，以及聚集在按钮中心附近的随机点击散点。
5. **代码可维护性**：
   - 无任何硬编码路径或全局随机状态；所有关键阈值均从 YAML 配置读取。
