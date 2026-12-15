# 新场景实验与审稿自检指南

先冻结比较对象、策略族、主指标、最小有意义效应、预算与独立评估种子。将参考场景的常数当作实验约定。理论依据见[论文第 1–3 章](paper/main_zh.tex)，接口见[引擎规范](ENGINE.md)。

## 接入与运行

在 scenarios 下实现 [ScenarioSpec](core/scenario_spec.py)。按边序提供三层矩阵，按组提供成本，按有向对提供输出。声明 sharing、外生脉冲的开关、待遇相同的组、可观测事件、过滤窗口及健康区间。约定零号动作总可回退。终局学习分数和结果向量分别返回。接入科层组织时先定义层级间的有向报告边与审批成本。危机公关可区分有策略的参与者和无收益驱动的外生信息源。组间权重和信息可用性需要独立论证。

[通用编排器](experiments/templates/standard_pipeline.py) 的 run(spec, plan, output, device) 接受场景和预注册实验设计。精确微型图、因子水平、保真度函数与偏差假设不能仅由主体数量推断。完整 CPU 示例见 [BinaryGraph 测试](tests/test_standard_pipeline.py)，运行 `python -m unittest tests.test_standard_pipeline -v`。该测试缩小样本并放宽训练闸门，仅测试流程。下例用参考插件构造新的研究设计，计算量较大，未用来生成历史档案。

```python
from experiments.templates.standard_pipeline import Factor, Plan, run
from experiments.n8_crosscheck import exact_fixture
from experiments.run_megumi_n8_t8 import CALIBRATED, base_matrices
from scenarios.megumi_n8_t8 import SCENARIO, fidelity

base = base_matrices({})
plan = Plan(
    exact=exact_fixture, matrices=base, fidelity=fidelity, params=CALIBRATED,
    factors={
        "contact": Factor("p1", .30, .80),
        "metadata": Factor("content_vis", .45, .85),
        "load": Factor("premium", 0., .4, context={"a4_on": 1.}),
    },
    reductions={"recent": {"phi_a": 0., "phi_m": 0.}},
    biases={"missed_denominator": (base, {"p1": .7425}),
            "wrong_layer": (base_matrices({"X6": (1., 0., 0.)}), {})},
)
run(SCENARIO, plan, "reruns/new-study-001", device="cuda")
```

每次使用新目录。历史 results 树不可作为输出。原批处理命令的默认输出已移至 reruns。历史锚点同时使用十组随机矩阵，通用模板示例只使用一组基准矩阵。重现历史锚点用 `python -m unittest tests.test_pure_engine_equivalence -v`，需 CUDA。

## 六步闸门

1. **全支撑精确对拍**。exact() 返回编译树、打包配置和显式偏好。两条路径使用同一合法集、完整历史键、迭代数和平均权重。逐元素检查策略、各维期望效用的最大绝对误差，小于 0.001 才继续。历史专用回归要求两项均为 0.0。确认终局支撑和完美回忆。全支撑一致只校验精确实现，不能证明采样估计无偏。
2. **因子接线**。verify_wiring 在相同随机数下只改一个参数。用 attribute 声明实际张量名，例如预算对应 b0。核对张量变化及动作、信息键、分数、效用或诊断至少一项变化。条件开关须在可触发背景验证，并报告 context。固定策略探针可能漏检只影响学习的变量，失败后先检查激活路径。不能把更换参数名算成新机制。
3. **非退化和训练**。审查策略支持、各维分布、资源绑定与锁死比例。对可疑行动逐一比较合法历史下的偏离收益，任何情形都更差的行动需回查成本、机会和激励。固定偏好后再校准。记录初末正遗憾之和除以累计访问数及每轮轨迹，默认锚点 160 轮、训练 8192、评估 65536、折扣 0.90、降幅至少 85%、最大 MC 标准误小于 0.002。折扣与分母增长也能使比率下降，应再查即时遗憾、策略变化及独立复跑。
4. **正交分析**。design 的列序与 factors 插入顺序相同，取 ±1。缺省运行全因子，超过十列须提供设计。IV 检查至三列乘积和为零，主效应与两因子交互分离，但两因子交互之间仍可混杂。V 另查四列。对预注册交互查列积、做折叠或补 2×2。每维按高低均值差报告，贡献率为正交投影平方和除以总平方和。总平方和低于 1e−6 标 DEGENERATE，绝对差低于 1e−4 标 NEGLIGIBLE。无残差自由度或近零残差标 NO_RESIDUAL。上述均不生成 F 或 p。其他 F 和 p 使用主效应模型残差，仅作探索，交互与复用随机数会破坏独立误差假设。正式推断应采用独立种子区组和多重比较校正。
5. **约简与偏差**。Suite E 固定同一策略表和随机数，只换过滤参数，比较访问键数和各维绝对误差。逐坐标最小化，剔除被支配点。换编码空间时应先验证策略投影。声称保分布还须检查命题 1 三条件及终局分布差异。Suite F 每个偏差在估计模型内重新训练，再用同一真实环境评价，报告真模型策略减偏差策略的逐维差值。建议分别扰动未发现分母、层级标签、扰动相关和有限样本精度。
6. **样本外与审计**。固定策略，沿行和约束内的保真度梯度叠加 Dirichlet 扰动。fidelity 返回正确率和次级统计量。局部档要求每个样本 |ΔQ| 在 [0.005,0.02] 且次级偏差不超过 0.02，压力档为 [0.03,0.08]。默认每档 50 组，浓度 45 和 12。逐个样本与相同种子下的原矩阵配对，保存矩阵和分量差。均衡重训与固定策略泛化分开解释。

## 审计文件

inputs.json 固化水平和矩阵，exact、wiring、anchor、rows、anova、reduction、bias、local、stress 分别记录阶段结果。行动探针种子偏移 555，拟合偏移 7，约简及真环境评估偏移 90001，样本外两档偏移 700001、800001 再加样本序号。audit_manifest.json 记录环境、种子、代码与已写产物的 SHA-256。失败时记录阶段和错误并抛出异常。manifest.sha256 单独签记清单自身，避免循环哈希。对外发布应随附运行命令、硬件、提交号、未通过条件和原始数据。跨平台比较使用原始字节，注意行尾转换。

## 投稿前熔断自检

- [ ] 设计矩阵是否真满秩，目标交互是否与主列或其他目标交互同列？
- [ ] 是否把预算桶近似当成严格可行，把压缩键当成完美回忆？
- [ ] 是否有严格劣策略、天花板、地板、全零处理组或受开关屏蔽的参数？
- [ ] 是否把除零、数值噪声或饱和模型生成的伪 p 值当成因果证据？
- [ ] 是否只沿等保真水平集移动却宣称做了分布偏移？逐样本重新测量 ΔQ。
- [ ] 是否用测试集调参，或把样本内最优策略和样本外固定策略混为一谈？
- [ ] 是否同时保留向量、种子、校准轨迹、失败状态、源代码和全部结果哈希？
