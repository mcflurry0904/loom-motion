# 分阶段开发计划 (DEV_PLAN)

严格按照以下 6 个里程碑顺序开发，**每完成一个里程碑必须立刻运行对应的 `pytest` 与 `mypy` 检查，通过后再进入下一步**：

- **Milestone 0：工程脚手架与数据契约**
  - 完善 `src/loom_motion/models.py`、`config.py`。
  - 自检：配置加载单元测试通过，`mypy src` 通过。
- **Milestone 1：坐标映射层 (`calibration.py`)**
  - 实现纯 NumPy 单应性矩阵求解、正逆映射与安全区校验。
  - 自检：`tests/test_calibration.py` 全绿（含旋转/透视畸变用例）。
- **Milestone 2：拟人化运动学引擎 (`kinematics.py`)**
  - 实现截断高斯 Tap、三阶贝塞尔 + 余弦速度整形 Swipe、支持注入 `np.random.Generator`。
  - 自检：`tests/test_kinematics.py` 蒙特卡洛统计断言全绿。
- **Milestone 3：安全护栏 (`safety.py`) 与 G-code 编译器 (`compiler.py`)**
  - 先写死四道安全红线校验，再实现多模式 Z 轴 G-code 编译。
  - 自检：`tests/test_safety.py` 与 `tests/test_compiler.py` 全绿。
- **Milestone 4：双模传输层 (`transport/`) 与流水线编排 (`pipeline.py`)**
  - 实现 `Transport` 协议、`MockSerialTransport`、`GrblSerialTransport`（含急停）及 `MotionController`。
  - 自检：`tests/test_transport.py`（模拟 GRBL 异常与超时）全绿。
- **Milestone 5：2D 仿真器 (`simulator/visualizer.py`) 与 CLI (`cli.py`)**
  - 实现 Matplotlib 轨迹渲染与 `dry-run` / `simulate` 子命令。
  - 自检：跑通 `tests/test_e2e_pipeline.py`、全量 `ruff` + `mypy` + `pytest --cov`，生成示例仿真图并复核所有验收标准。
