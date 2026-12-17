# M2 无头运行时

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

角色名取自世界文件。传入本地目录时使用绝对路径。每次 step 推进到该角色下次决策或终局。action_mask() 只说明单个动作能否出现，组合须选自 legal_actions()。默认中间奖励为零向量，终局返回原始 objective 向量。私有收益另存于终局 info。默认其他角色走剧本规则，可用 seats 参数按角色名换成其他座位。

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

同一动作可重复提交，所有分量的总成本都须在剩余预算内。示例允许发声两次。预算随物理步结转，按轮恢复资源需要世界显式提供增益。免费静默由编译器自动补齐，也可显式声明 `{id: idle, signal: null, cost: {slot: 0}}`。静默单独使用，其他可组合动作至少消耗一个正分量。旧模板的匿名二元成本和免费静默别名仍可读取。旧 max_bundle 字段只作文件兼容。互斥关系来自剧本。合法菜单按动作声明顺序枚举多重集，预估存储超过 32 MiB 时整次拒绝并报告错误。建议按最小可用单位离散化资源。

每个 phase 对应一个物理步。memory_window 以逻辑轮为单位，保留之前 K 轮及本轮已完成阶段，默认全量。summary 可选 counts，只计更早的私有符号。稳定身份默认取角色键，重命名时应保留 stable_actor_id。环境和观察座位照常参与决策，player_mean 只含 player。

hidden_objectives 从角色自己的列表按独立坐标抽取。prompt 只送至该角色，payoff_state 可指向数值状态键。模型输入隔离不对掌握种子和世界文件的研究者提供保密。execution_noise 按概率改选其他合法组合，决策记录保留意图和实际动作。belief_probe 的 state 指定结算前真值字段，metric 支持 brier、log_loss、mae。通过 step 的 beliefs 字典按探针名提交，缺失值不计入分母。log_loss 接收长度为 classes 的概率向量，对数下限为 1e-15。

战报用于复现物理历史。Timeline.fork 重算分叉，Session.resume(bundle, at_step, seats) 更换后续座位，at_step 为从零计的物理步。自定义世界须另传原 bindings、ops 与 config_hash。战报不携带原始台词、调用凭据或外部模型内部状态。接管恢复历史观测符号，不还原未保存的文字。

## 检查点与统计

```powershell
python -m studio.benchmark validate studio/benchmark/smoke.yaml
python -m studio.benchmark run studio/benchmark/smoke.yaml --output local_smoke
python -m studio.benchmark resume studio/benchmark/smoke.yaml --output local_smoke
python -m studio.benchmark report studio/benchmark/smoke.yaml --output local_smoke
```

smoke.yaml 是 16 个本地微型用例，迭代数仅用于检查接口。计划为 worlds × seeds × noise × models 笛卡尔积。role 指定实验席，其他席按规则决策，省略时所有席采用当前模型。noise 可覆盖 noise_out、noise_base、noise_in 三层保真率或 visibility 等控制量，角色与边的显式矩阵仍优先。local_cfr_plus 和 local_best_response 在当前信息集用采样后续估计行动价值，validated_cfr_plus 需要独立验证证据，当前拒绝运行该标签。

模型条目可写成 `{kind: llm, provider: ollama, model: "qwen2.5:7b"}`。远程提供方读取 OPENAI_API_KEY、DEEPSEEK_API_KEY 或 OPENROUTER_API_KEY。密钥不得写入计划。calls 和 tokens 为每局共享上限，与世界上限取较小值。tokens 用输入字节数加回复预留作保守预算，实耗取提供方记录，未知保留为空。requests_per_second 对本进程各并发用例统一限速，包含重试和文本解析。

每个已完成 case 在 checkpoint.sqlite 中独立提交，保存指标、物理战报与散列。resume 校验计划、运行时代码与世界指纹，跳过已提交的记录。中断时尚未提交的外部调用可能再次计费。每个输出目录同时只运行一个写入进程。summary.json 按维度报告有效种子数、均值、样本方差与下尾 10% 分数质量积分。基线差仅在双方种子齐全时提供。未完整标注动作语义时内耗占比为空。audit_pack.md 给出导出文件哈希。
