你是一名资深工业控制与 Python 架构师。请严格阅读当前仓库中的以下文档作为唯一规范，从零实现 `loom-motion` 项目：
- `README.md`
- `pyproject.toml`
- `config/machine.yaml`、`config/phones.yaml`、`config/profiles/human_default.yaml`
- `docs/ARCHITECTURE.md`
- `docs/DETAILED_DESIGN.md`
- `docs/TESTING_AND_ACCEPTANCE.md`
- `docs/DEV_PLAN.md`

### 执行规则
1. **严格按 `docs/DEV_PLAN.md` 的 Milestone 0 → Milestone 5 顺序逐步推进**，不要跳过步骤，也不要一次性盲写完再统一调试。
2. **每完成一个 Milestone**，必须立即编写对应的单元测试，并在终端执行 `pytest`、`ruff check src tests` 和 `mypy src`，确保全部通过后再进入下一个 Milestone。
3. **工程约束**：
   - 坐标映射必须使用纯 NumPy 实现 4 点单应性矩阵，不要引入 OpenCV 依赖。
   - 所有随机性必须通过显式传入的 `numpy.random.Generator` 实现，严禁使用全局随机状态。
   - `SafetyGuard` 必须做到 Fail-Closed：任何越界、Z 轴互锁违规或电磁铁超时必须在编译与发送前拦截。
   - `GrblSerialTransport` 必须通过依赖注入支持传入伪造串口对象，以便无硬件完成异常/超时/急停的自动化测试。
4. **验收自检**：在所有代码完成后，运行：
   - `ruff check src tests`
   - `mypy src`
   - `pytest -v --cov=loom_motion --cov-report=term-missing`
   - `loom-motion simulate --machine config/machine.yaml --phones config/phones.yaml --seed 42 --output artifacts/demo_trajectory.png`
5. 最终向我汇报：每个 Milestone 的完成情况、测试覆盖率结果、生成的仿真图路径，以及你在实现过程中发现的任何设计边界问题。现在开始执行 Milestone 0。
