# Installed offline research API

Starting with 2.0.0rc24.dev6 the engine wheel includes the five offline modules.
Install the wheel into a clean environment. The research extra installs NetworkX
for megumi_graph. Do not overlay the older standalone distributions with the
same module names. The browser overlay continues to ship the physical SDK only.

* megumi_dynamic.Job(name, yaml_text, seed, policies, private) describes one path.
  Pass a list to megumi_dynamic.run. See [dynamic](dynamic/README.md) and
  [a complete declaration](dynamic/trial.py). The host collects all active seats
  before settlement. Give a policy only its own view. The full output is private.
* For a single deviation select a reachable view, then replace the affected
  policy with a function that returns a different member of view["actions"]
  only for that view["info"]. Keep the seed and world fixed and rerun the whole
  job. Evaluate this same rule across all paths with that information set.
  See test_single_information_set_deviation_replays_the_suffix in
  [the installed API tests](dynamic/test_dynamic_batch.py). For a structural
  intervention change the declaration, retain stable actor IDs and re-evaluate
  legal actions at every step.
* megumi_batch.sample handles [static schedules](batch/README.md) only. It
  uses the host to bind schedules and cannot independently certify settlement.
  The [tests](batch/test_batch.py) compare discovery and all three channel
  stages with authorized audits, including shared expression and repeated plans.
* megumi_methods and megumi_budget provide bounded finite game evaluation.
  megumi_graph covers [additive one-shot games](graph/README.md).
  Solver-specific packages remain separate.
## Build adapters

Run these commands from the repository root with build and setuptools>=77 installed.
Use the existing dev6 engine wheel in dist. Archived metadata under archive/
is for historical comparison only. Never install it over the engine.

~~~sh
python -m build --wheel --no-isolation --outdir adapters methods/solver
python -m build --wheel --no-isolation --outdir adapters methods/pure
python -m pip install "./dist/megumi_engine-2.0.0rc24.dev6-py3-none-any.whl[research,test]" "./adapters/megumi_solve-0.5.2-py3-none-any.whl[plans,sequence,dynamic]" ./adapters/megumi_pure-0.5.2-py3-none-any.whl psutil
python -m pip check
python -I -m pytest -q --import-mode=importlib methods
~~~

# 从一个问题开始

多人动态按需搜索见 [frontier](solver/FRONTIER.md)。

什么时候值得花资源发送消息？发信人知道项目质量，投资人只看得见送达的消息。两人的收益各自计算。这里给出一组可替换的行为，留给你判断它们是否合理。

从仓库根目录构建后，将引擎和扩展轮子放在 methods 目录，在该目录执行以下示例。建议用 Python 3.12 的独立虚拟环境运行，核心包支持 Python 3.11+。下列命令假设已激活该环境。首次安装需要能取得 NumPy、Pydantic、PyYAML 等依赖。

```sh
python -m pip install "./megumi_engine-2.0.0rc24.dev6-py3-none-any.whl[research]"
python -I core/example.py
```

输出含两种情形的 JSON 数组。每项的 payoffs 按 sender、receiver 排列，分别为 ["0","0"] 和 ["1","3"]。replay 供研究者复核，含种子和全部选择。请只运行你信任的 Python 文件。

1. **设计自己的问题**。把 [example.py](core/example.py) 和 [example.yaml](core/example.yaml) 复制到一个空目录。先尝试将 detection 从 1 改成 0，重新运行副本。第二种情形下发送仍花费资源，投资人不会再收到信号，收益应变成 ["-1","0"]。按 [建模指南](core/README.md) 换掉参与者、先验和收益。
2. **求解发信题**。按 [solver](solver/README.md) 安装求解后端，再运行 `python -I solver/compare.py core/example.py`，比较示例行为与均衡。
3. **枚举同时行动的纯策略均衡**。若两人各自只决策一次且互相看不到对方的选择，按 [pure](pure/README.md) 安装并运行 `python -I -m pytest -q pure/tests`。发信题的接收人可看到信号，请用 solver。
4. **让同事复核**。按建模指南保留 audit.json、树、输入、回放与回调。公开前检查隐藏数据和授权范围。

核心包可单独使用。复验原始模板请运行以下命令，改编版应另写符合自身假设的断言。

```sh
python -m pip install pytest
python -I -m pytest -q core
```

此预览面向本地、小规模、有限情形的研究。对一组种子穷举行动只能回答这组种子定义的问题。引擎轮子已包含建模、预算、图、批采样和动态模拟模块。求解扩展使用 megumi-solve 和 megumi-pure 0.5.2。

## R1b 计量与复算

在装好引擎 wheel 的环境，继续执行

```sh
python -m pip install psutil "./megumi_solve-0.5.2-py3-none-any.whl[plans,sequence,test]" ./megumi_pure-0.5.2-py3-none-any.whl
python -I -m pytest -q --import-mode=importlib core solver/tests pure/tests
python -I review.py > results.jsonl
python -I runner_trial.py > runner.jsonl
```

`from megumi_budget import measure` 后使用 `measure(sequence, game, general_sum=True, limits=dict(steps=4096, nodes=1024, cells=200000, bits=4096, seconds=30, rss_bytes=2**30))`。也可换用 tree、evaluate_paths、solve、audit_behavior 或 pure。仅同步串行、一次一个请求，禁止嵌套测量。只统计所执行路径上的计数器。返回 status、limits、stats、timings、elapsed。成功有 result，超出支持的预算则为 budget 并有 reason，数据错误或后端异常向外抛出。pure 内层结果仍须单查 complete 和 status。未指定的预算只受各路径原有上限约束。未调用 measure 时预算异常兼容 ValueError。

* steps 累计尝试推进的物理步数。nodes、depth、infosets 为单树保留或遍历的最大规模，根深度为零。paths 为完成路径数。plans 为建计划矩阵前检查的每席最大计划数，序列法只统计理论数。cells 在分配前检查最大单张表的位置数，计划表按双收益格，Gambit 按 n(n+1) 标量位置，n 为双方含空序列的序列数与信息集数之和再加二，HiGHS 按各席流等式系数矩阵。该限制不覆盖后端工作区或 CP-SAT 内部表。
* bits 检查传入求解树的有理概率和收益、计划表及混合复核求和、行为复核分数和部分 CP-SAT 系数的分子与分母位长。检查发生于 Python 得到数值后，不限制后端内部算术或任意回调。
* seconds 和 rss_bytes 是协作检查点，覆盖阶段边界、物理步及计划矩阵各行。RSS 需 monitor，按整个本进程采点。临时峰值可能漏记，阻塞的外部调用或回调可能超时后才返回。严格隔离需进程外看护。计时以秒为单位，tree 包含各物理阶段，plan_search 包含 plan_check。首次依赖导入可能落在阶段外，合计看 elapsed。review.py 只在 Windows 另录累计进程工作集峰值。监测开销包含在内。

## 多人策略搜索和途中改策

本地安装 solver 的 dynamic 可选依赖，或沿用上述完整环境。从解压目录运行 `python -I solver/dynamic_trial.py evidence`。示例使用三席两轮，首拍竞争，次拍按收到的私人消息预测。读 [多人求解说明](solver/DYNAMIC.md)，确认题目允许的推荐、行动、观察和改策时点。无装置时用 independent 检验已给出的独立策略。

## 静态信道批采样与动态求解

[批采样](batch/README.md) 对固定合法计划表和明确坐标返回信道事件。策略依观察变化时请用 [动态搜索](solver/FRONTIER.md)，沿真实历史执行。二者可以在同一环境安装，动态搜索没有调用批量采样近似偏离收益。

从已安装上述完整依赖的 methods 目录，运行以下命令。第一条校验 24 席纯策略作为单点推荐的偏离，同时运行独立的静态信道示例。第二条覆盖四个方法包。

~~~sh
python -I integration_trial.py point.json
python -I -m pytest -q --import-mode=importlib batch core solver/tests pure/tests
~~~

## 按私信号选择，核对整个策略空间

[动态批执行](dynamic/README.md) 用同一批任务评估确定策略。每个物理步骤仍由原 SDK 做单席投影、合法性检查、抽样和结算。并行发生在独立路径之间。需要证明均衡或复查最佳应对时，另用相应求解器。

[图方法](graph/README.md) 接收一次同时行动的有限联合类型与加性收益表。它不会从世界猜测谁知道什么。若前段是固定机制，后段每人只选一次，可以逐个种子先跑前段，按真实私有信息分型，再写出每个状态的收益表。

从集成包根目录运行以下命令，输出路径可替换。第一次执行请选择新的结果目录。

~~~sh
python -I dynamic/trial.py --seeds 128 --workers 4
python -I graph/graph_trial.py graph-results --frontier solver/frontier_trial.py
python -I feedback_trial.py feedback.json
~~~

[联调例子](feedback_trial.py) 固定发信人按自己可见的质量如实发信，其余两人只根据自己的到达信号同时决定是否购买。高质量购买得 1，低质量得 −2，双方都买时各加 2，未买为零。等权种子 0 到 15 给出联合先验，发送表达噪声在收件人间共享。未送达也是一种信息。脚本检查每名收件人的三种类型都出现，同一类型的整个决策视图一致，菜单恰为购买和闲置。在 64 个完整条件剖面上跑 1024 次动态路径，重放指纹，按实际结算行动另计收益。逐人逐剖面穷举换策，与图方法比较收益、偏离增益、纯均衡数和福利两端。结论只针对这套固定发送机制和有限种子先验。若发送者也能改策或收件人先后行动，需要重新论证信息结构与策略空间。
