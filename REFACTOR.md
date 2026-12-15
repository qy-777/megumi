# 引擎重构与归档记录

## 文件边界

|位置|职责|
|---|---|
|[core/scenario_spec.py](core/scenario_spec.py)|分组、共享、图边、资源、信号、脉冲与终局协议|
|[core/trajectory_engine.py](core/trajectory_engine.py)|图索引、复合信道、联合发现、观测过滤、编码、预算与重放|
|[solvers/mccfr_trajectory.py](solvers/mccfr_trajectory.py)|全支撑对拍与轨迹求解，保留原编码器导入入口|
|[scenarios/megumi_n8_t8.py](scenarios/megumi_n8_t8.py)|具体角色、行动、图参数、动态结算、效用和健康闸门|
|[experiments/n8_trajectory_env.py](experiments/n8_trajectory_env.py)|原构造函数的兼容入口|
|[实验编排](experiments/templates/standard_pipeline.py)|接收场景和设计，输出六步结果、失败诊断和哈希|
|[边界测试](tests/test_boundaries.py)|扫描核心和求解器导入及应用词汇，逐字节验证历史结果|
|[回归测试](tests/test_pure_engine_equivalence.py)|全支撑、脉冲组与完整 CUDA 锚点|
|[模板测试](tests/test_standard_pipeline.py)|独立的两节点单资源场景，覆盖流程、失败、混杂和统计熔断|

## 存档

原始实验代码和数据保存在提交 [eea9941](https://github.com/qy-777/megumi/tree/eea99410ee0f4eb8381f6a2fe32bcc06b22f5d74)。历史清单中的脚本哈希对应当时工作区的行尾，部分为 CRLF。比对该提交的源码时按对应行尾还原，N=8 总清单的 15 项可全部核对。两套结果分别为 19 和 56 个文件，含原有冒烟数据。[独立 SHA-256 清单](tests/archive_sha256.json) 对应重构前的原始字节。Git 禁用这些数据文件的换行转换。复跑脚本默认输出 reruns，测试用临时目录。

## 数值口径

主种子 20261215，历史锚点按原脚本使用偏移 7。小图 729 条终局路径、91 个信息集、200 轮。CUDA 锚点沿用 10 组矩阵、160 轮、每轮 8192 条训练轨迹、65536 条评估轨迹。档案未保存完整策略张量，仅能核对已存字段。原始轨迹脚本将接收端入边混合，潜在信号可进入终局归因。参考插件保留历史胜率归一化和学习分数规则，不能将其视作论文对所有场景的限制。复核范围是小图、锚点与接线，未重新求解历史全部套件。

## 验证日志

Windows、PyTorch 2.9.1+cu130、RTX 4070 Ti SUPER。执行 `python -m unittest discover -s tests -v`。CPU 模式 21 项通过，CUDA 专用测试跳过。下方为原生 CUDA 模式的一次完整 GPU 复跑。小图策略、效用最大绝对误差均为 0.0。锚点的非显存字段逐项相等。进程显存使用求解器 14 GiB 上限单独检查。一次独立 CUDA 复跑在第 89 轮即时遗憾上发生浮点末位差异，严格测试当次失败，归档未改。跨运行不能据此保证逐位一致。

```text
test_http (test_api.ApiTests.test_http) ... ok
test_round_trip (test_api.ApiTests.test_round_trip) ... ok
test_validation (test_api.ApiTests.test_validation) ... ok
test_archives (test_boundaries.Boundaries.test_archives) ... ok
test_no_application_imports (test_boundaries.Boundaries.test_no_application_imports) ... ok
test_asymmetric_hidden_action_game (test_engine.ExactTests.test_asymmetric_hidden_action_game) ... ok
test_best_response_against_pure_strategy_enumeration (test_engine.ExactTests.test_best_response_against_pure_strategy_enumeration) ... ok
test_design (test_engine.ExactTests.test_design) ... ok
test_fidelity (test_engine.ExactTests.test_fidelity) ... ok
test_full_observation_law (test_engine.ExactTests.test_full_observation_law) ... ok
test_layer_permutation_with_noncommuting_kernels (test_engine.ExactTests.test_layer_permutation_with_noncommuting_kernels) ... ok
test_masks_and_exact_value (test_engine.ExactTests.test_masks_and_exact_value) ... ok
test_repeated_decisions_and_projection (test_engine.ExactTests.test_repeated_decisions_and_projection) ... ok
test_common_draw_and_distinct_input_rows (test_engine.PairChannelTests.test_common_draw_and_distinct_input_rows) ... ok
test_exact_marginals_and_joint_distribution (test_engine.PairChannelTests.test_exact_marginals_and_joint_distribution) ... ok
test_invalid_transition_laws (test_engine.PairChannelTests.test_invalid_transition_laws) ... ok
test_same_receiver_different_senders_and_history (test_engine.PairChannelTests.test_same_receiver_different_senders_and_history) ... ok
[Step 2] N=8 锚点 MCCFR 均衡 + 非退化闸门
  anchor PASS {'u_win': 0.3327, 'u_distract': 0.2582, 'u_stab': 0.7481, 'u_res': 0.2575, 'lock_rate': 0.7248, 'disabled_mask': 0.6404} health PASS NRdrop 0.9871 MCSE 0.000674
GPU allocated peak 535682048 bytes, archived 537489408
  [wiring] 14/14 因子接线生效
test_cuda_anchor (test_pure_engine_equivalence.Equivalence.test_cuda_anchor) ... ok
test_full_support (test_pure_engine_equivalence.Equivalence.test_full_support) ... ok
test_spec (test_pure_engine_equivalence.Equivalence.test_spec) ... ok
test_guards (test_standard_pipeline.PipelineTests.test_guards) ... ok
test_six_stages (test_standard_pipeline.PipelineTests.test_six_stages) ... ok

----------------------------------------------------------------------
Ran 22 tests in 158.740s

OK

```

## 确定性复核

最终 CUDA 回归在锚点内打开 PyTorch 确定性算法并在退出时恢复原设置。启动进程时可设置 CUBLAS_WORKSPACE_CONFIG 为 `:4096:8`。在上述设备上独立复跑 160 轮，逐个比较 160 项追踪记录的每个字段，最大绝对误差为 0.0，全部其他非显存字段也严格相等，14/14 接线检查通过。该模式的独立复核峰值 560258048 字节，档案为 537489408 字节。显存分配随算法与进程变化，故不声称 JSON 字节一致。

GitHub 的 CPU 工作流不执行 CUDA 专项。论文打包始终执行，仅当仓库已启用 GitHub Pages 才部署。
