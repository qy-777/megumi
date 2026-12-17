# MEGUMI 无头运行时

从仓库根目录运行。SDK 和命令行共用 Studio 的编译器、座位、会话与物理内核。无需启动桌面端、HTTP 服务或浏览器。SQLite 只用于批量任务的独立检查点。

## 外部策略

```python
from studio.benchmark import make
env = make("saekano_shuraba", role="tomoya")
obs, info = env.reset(seed=20261215)
while env.legal_actions():
    obs, reward, done, truncated, info = env.step(env.legal_actions()[0])
bundle = env.replay()
env.close()
```

角色名取自世界文件。支持模板名、本地目录、YAML 与纯数据 ZIP 或 .megumi 路径。相对路径以启动目录为准。每次 step 推进到该角色下次决策或终局。action_mask() 只说明单个动作能否出现，组合须选自 legal_actions()。默认中间奖励为零向量，终局返回原始 objective 向量。私有收益另存于终局 info。默认其他角色走剧本规则，可用 seats 参数按角色名换成其他座位。

### 仅运行物理过程

使用 `env = make(world_id, role=role, evaluate=False)` 时，SDK 不读取多维终局评价或标量偏好，每步返回空奖励向量 `()`，终局不附加 `private_payoff`。已授权的私人信息和策略决策规则保持不变。相同种子、初始条件和动作应得到相同物理指纹。若需分析已完成的轨迹，可另行指定评价函数。

常规 Studio 评测沿用产品适配器的计数和信号评分口径。研究报告中的 `preference` 是选定的评价值。只有明确规定以它为优化目标的实验才能据此讨论最优回应。

## 资源与阶段

以下片段展示命名资源。保留原剧本的 rounds、edges、noise 和 controls。未声明的资源分量按零处理，名称对齐后再逐项结算。

```yaml
actors:
  speaker:
    budget: {cash: 0, slot: 2}
    scoring_role: environment
    actions: [speak]
  listener:
    budget: {cash: 0, slot: 0}
actions:
  - {id: speak, signal: 1, cost: {slot: 1}}
runtime:
  memory_window: 1
  phases:
    - {id: announce, active: [speaker]}
    - {id: respond, active: [listener]}
```

同一动作可重复提交，所有分量的总成本都须在剩余预算内。示例允许发声两次。预算随物理步结转，按轮恢复资源需要世界显式提供增益。免费静默由编译器自动补齐，也可显式声明 `{id: idle, signal: null, cost: {slot: 0}}`。静默单独使用，其他可组合动作至少消耗一个正分量。旧模板的匿名二元成本和免费静默别名仍可读取。清单声明 max_bundle 会被拒绝。互斥关系来自剧本。合法菜单按动作声明顺序枚举多重集，预估存储超过 32 MiB 时整次拒绝并报告错误。若需大规模组合，请打开 `runtime.compact_plans: true`。调用 `env.next_actions(picks)` 查询可追加的单项，提交前按声明顺序排列，用 `tuple(picks) in env.legal_actions()` 校验整份计划。切勿把紧凑菜单转成列表。

每个 phase 对应一个物理步。memory_window 以逻辑轮为单位，保留之前 K 轮及本轮已完成阶段，默认全量。summary 可选 counts，只计更早的私有符号。稳定身份默认取角色键，重命名时应保留 stable_actor_id。环境和观察座位照常参与决策，player_mean 只含 player。

hidden_objectives 从角色自己的列表按独立坐标抽取。prompt 只送至该角色，payoff_state 可指向数值状态键。模型输入隔离不对掌握种子和世界文件的研究者提供保密。execution_noise 按概率改选其他合法组合，决策记录保留意图和实际动作。belief_probe 的 state 指定结算前真值字段，metric 支持 brier、log_loss、mae。通过 step 的 beliefs 字典按探针名提交，缺失值不计入分母。log_loss 接收长度为 classes 的概率向量，对数下限为 1e-15。

战报用于复现物理历史。Timeline.fork 重算分叉，Session.resume(bundle, at_step, seats) 更换后续座位，at_step 为从零计的物理步。自定义世界须另传原 bindings、ops 与 config_hash。战报不携带原始台词、调用凭据或外部模型内部状态。接管恢复历史观测符号，不还原未保存的文字。

## 检查点与统计

```powershell
python -m studio.benchmark validate studio/benchmark/smoke.yaml
python -m studio.benchmark run studio/benchmark/smoke.yaml --output local_smoke
python -m studio.benchmark resume studio/benchmark/smoke.yaml --output local_smoke
python -m studio.benchmark report studio/benchmark/smoke.yaml --output local_smoke
python -m studio.benchmark verify studio/benchmark/smoke.yaml --output local_smoke
```

smoke.yaml 是 16 个本地微型用例，迭代数仅用于检查接口。计划为 worlds × seeds × noise × sweep × models × roles 笛卡尔积。role 指定实验席，其他席按规则决策，省略时所有席采用当前模型。noise 可覆盖 noise_out、noise_base、noise_in 三层保真率或 visibility 等控制量，角色与边的显式矩阵仍优先。

## 控制条件与权限

- 用 `roles: [a, b]` 依次替换指定席位，保持其他席位的脚本不变。角色名必须在相应世界存在且有活动阶段。`role` 和 `roles` 互斥。均分只汇总 player，逐席位仍报告 environment 与 observer。
- 行设计 `noise: [{}, {noise_base: 0.8}]` 可换成全交叉 `sweep: {noise_base: [0.7, 0.9], visibility: [0.4, 1]}`。也可指定模板声明的 `tuning.<控件 ID>`。重复有效条件、未接线全局噪声、冲突覆盖和未知字段会阻止运行。清单记录编译后的算子摘要。`ACTIVE` 仅代表结构上有消费者，实际样本可能没有触发该路径。
- 所有席位使用同一私有投影和可行动作菜单。模型接收自身资源、已授权记录及可选私人目标。局部求解器还使用公开信道定律，不能访问真实冲击和其他席位的决策。自定义信息过滤器不能进入这条科研路径。注意本地 Python 是受信任扩展，仍需独立检查自定义函数是否合规。
- `local_best_response` 最大化单步期望座位分。`local_cfr_plus` 在同一收益行上做正遗憾匹配和线性加权平均。两者均无后续价值或全局均衡证书。自定义收益、私有目标等超出该口径的组合拒绝运行。`validated_cfr_plus` 仍须独立验证，当前禁用。

模型条目可写成 `{kind: llm, provider: ollama, model: "qwen2.5:7b"}`。远程提供方读取 OPENAI_API_KEY、DEEPSEEK_API_KEY 或 OPENROUTER_API_KEY。密钥不得写入计划。calls 和 tokens 为每局共享上限，与世界上限取较小值。tokens 用输入字节数加回复预留作保守预算，实耗取提供方记录，未知保留为空。requests_per_second 对本进程各并发用例统一限速，包含重试和文本解析。

每个已完成 case 在 checkpoint.sqlite 中独立提交，保存指标、物理战报与散列。resume 校验计划、运行时代码与世界指纹，跳过已提交的记录。中断时尚未提交的外部调用可能再次计费。每个输出目录同时只运行一个写入进程。summary.json 按维度报告有效种子数、均值、样本方差与下尾 10% 分数质量积分。基线差仅在双方种子齐全时提供。配对标准误按种子内差值的样本标准差除以种子数的平方根计算。仅有一对时标准误为空。按资源轴分别输出支出与余额，避免把时间和资金相加。另列动作意图次数、实际次数、执行走样率、误读与信念损失、推理成本及降级率。无综合排名。

## 接力和回接

下段为计划的可选字段。需要父世界存在同名链接、目标 ID 与子世界文件名一致，并声明可读和可写字段。

```yaml
chain:
  - {link: talk, world: ./child.yaml, at_step: 2}
```

- `at_step` 指已结算的物理步数。回接链接须按步数严格递增，且在父局结束之前。单向终局接力省略此字段且必须排在最后。没有 `chain` 时每个用例完全独立。
- 子局默认全部走脚本。在子段声明 `role` 可将同一实验策略带入指定席位。子局从父局剩余调用预算扣款，共享请求限速。指标保留 `segment.1.` 等命名空间。一次提交覆盖整个用例，中断时从未完成的用例起点重算。
- `episodes.jsonl` 存放每个用例的动作战报和子局记录。保管为研究资料，包含全知信息，不能作模型输入。`verify` 检查 `sha256.json`、计划、覆盖率、动作重放指纹与回接引用。它不读取桌面存档，不重调模型。核验需要保留相同的源码、Python 和 NumPy 版本以及世界文件。哈希清单不提供发布者身份认证。
- `report` 从 SQLite 派生报表，允许查看未完成的实验。`verify` 只接受完整归档。任何源码或计划变动均应使用新的输出目录。

## 固定对手与同种子条件对照

先保存[验真示例](../../docs/SIMULATION_LAB.md)中的 `probe.yaml`。在仓库根目录把下列计划另存为 `plan.yaml`，与 probe.yaml 放在一起。这是两种策略、两档触达率和两个种子的八个微型用例，适合检验接线。

```yaml
worlds: [probe.yaml]
role: a
opponents: {b: random_legal}
seeds: [42, 43]
models: [scripted, random_legal]
reference: scripted
noise: [{reach: 1}, {reach: 0.5}]
control_condition: {reach: 1}
workers: 2
```

```powershell
python -m studio.benchmark validate plan.yaml
python -m studio.benchmark run plan.yaml --output trial
python -m studio.benchmark verify plan.yaml --output trial
```

- `opponents` 固定主局的非实验席，必须显式指定不重叠的 `role` 或 `roles`。未指定的对手走剧本规则。子局沿用上节的独立配置。
- `reference` 必须在本次待测策略中。每个指标的 `delta_reference` 为同一席位、条件和种子下相对基线的差，`paired_n` 是实际配对数。LLM 标识为 `llm:提供方:模型名`，省略模型名用 `default`。若要与本地 CFR+ 对照，须实际纳入相应组。
- `control_condition` 必须是含所有扫描维度的一整格。`condition_contrasts` 按同一世界、席位、策略和种子对齐，给出实验格减对照格的均值差和配对标准误。`tail_difference` 是两组各自下尾均值相减。两组的低分样本可能来自不同种子。
- 计划级 `temperature`、`max_tokens`、`timeout_s` 对所有模型席一致。运行清单 v4 记录预算口径。同一段的模型席均分可用请求数和令牌预算，余数不分配。某席重试不能挤占另一席的份额。关注逐席 `reliability` 与 `cost`，缺测用空值。调用外部模型时还需记录实际服务版本，换版本后只靠种子无法还原推理。
- 观察局导出的计划以初始条件为起点。请用原世界文件替换本地 Mod 的路径，并在运行前用 `validate` 核对实际配置。干预后的观察局战报不进入评测样本。
