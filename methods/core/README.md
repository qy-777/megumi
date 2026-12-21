# 把你的假设写进模型

请先用[根目录说明](../README.md)安装引擎 wheel。一个问题只需一份 SDK 世界和少量 Python 回调。无需求解器也可以执行策略。

## 谁在什么时候知道什么

| 要改变的假设 | 在哪改 | 如何检查 |
| --- | --- | --- |
| 谁能行动，能花多少 | YAML 的 actors、budget、actions、cost | 比较 seat 中 resource_names 与 budget，消耗后检查下一步 actions |
| 谁能看到什么 | YAML 的 signal、edges、detection、noise、controls | 在策略中查看 seat 的 events。用同一动作分别测试通路和断路 |
| 行动先后 | YAML 的 rounds 和 Python 的 menu | 步数从 0 开始。同一步各席同时选，下一步才看本步送达的信号 |
| 谁知道项目质量 | cases 的 private | 比较不同情形的 info。收到相同线索的投资人应面对同一个决策 |
| 各人偏好 | payoff | 分开列出两人的净收益。SDK 的资源扣减不会自动折算效用 |
| 给定行为 | policies | 改成无条件选 idle，检查回放中各席实际提交的动作 |

在副本目录运行 `python -I example.py`。若只想看收益或写出求解输入，在副本目录启动普通 Python 后执行以下代码。

```python
import json
from pathlib import Path
from example import game, policies
from megumi_methods import play, tree, preflight

Path("audit.json").write_text(json.dumps(preflight(game), indent=2), encoding="utf-8")
print(game.players)
for i, c in enumerate(game.cases):
    print(c.weight, play(game, policies, i)["payoffs"])
Path("tree.json").write_text(json.dumps(tree(game), indent=2), encoding="utf-8")
```

## 替换示例

保留 `World.from_yaml` 读取文本的方式。给新席位添加预算和可用动作，并在收益和策略字典中使用相同的角色名。多人可能共用动作时，按席位区分历史记录。可先在受信的 payoff 中打印 `[step.actions for step in history]` 核对索引。示例的发送与投资动作各归一人，所以直接检查值即可。

`Case(weight, seed, private, state=None, kind="default")` 定义一次外生抽取。正整数权重除以总权重就是概率。seed 是非负 SDK 种子。private 按席位提供各自的 JSON 值，缺席键给 None。state 可放无人直接知道的真值，仅用于计分。以下两种情形中，发信人的线索相同，投资人事前没有线索，真值不同。使用时把 payoff 中判定质量的表达式改为 `case.state`。

```python
cases = [Case(3, 0, {"sender": 1}, state=1, kind="good"),
         Case(1, 0, {"sender": 1}, state=0, kind="bad")]
scope = Scope({"good": 3, "bad": 1}, "finite-seeds", "perfect-recall")
```

可在同一行中给多人相关的私有线索。若希望信道抽样与质量独立，为每种质量列出同样的种子分布。共同种子能对齐随机来源。有限样本的概率与真实信道分布可能不同。示例以确定性信道隔离这个问题。

`Game(world, cases, payoff, menu=menu, scope=scope)` 复用 SDK 的世界、预算、可见性和结算。默认保留 SDK 所有合法计划。单动作标签是原 ID，其他计划的标签是紧凑的 JSON 字符串数组。组合的计分需读取每步 events 中的全部事件，actions 只含首项。menu 可省略，也可从收到的 actions 返回非空、无重复的子列表。唯一动作自动提交。若想改成同时决策，可把 rounds 改为 1，省略 menu，并把收益计算中两人的动作都从 history[0] 读取。

策略接收一个字典，返回 actions 中的一个字符串。player、step、private 分别是本席名、当前步和本席线索。seat 是 SDK 单席观察里的 info，past 记录本席过去活动步的观察、菜单和选择，包括强制动作。策略另有 info，取本席这些输入的规范 JSON 的 SHA-256，作为完全记忆信息集标识。菜单函数在生成该标识前运行。策略和菜单都收不到情形编号、种子、他席提交或真值。Python 回调应为确定性纯函数，禁止通过共享变量或闭包传递隐藏信息。这里没有沙箱隔离。

`payoff(case, history)` 读取已通过指纹核对的 SDK 重放历史，按角色返回 int 或 fractions.Fraction。输出保留有理数字符串。回放只记录 SDK 运行，复算收益还需要同一份代码、情形和输入。

## 树与边界

`tree(game, limit=4096)` 不读取示例策略。每条终局都从原始世界按动作前缀运行并重放。根的 chance 是按 cases 排列的权重和子树对。决策节点包含 player、info 与动作名和子树对组成的 actions。强制动作省略。同一步虽按 players 顺序展开，各席仍只看到结算前的观察。终局 payoffs 按 players 排列。树包含全局信息，只给研究者和求解器使用。

树的根、决策和终局合计超过 limit 即抛出 ValueError。深树还受 JSON 编码深度限制。规模随分支迅速增长，可先单独用 play 跑一条路径。拒绝空先验、非法权重、未知私有席位、空菜单、越权选择、缺失收益及浮点收益。仅支持 SDK 标准显式计划的受信同步宿主，默认最多 12 席并受负载估算限制。具体见 [HostSession](../HOST.md)。连续类型、动态新增随机分支和不完全记忆需要另行建模。
## 先核对研究声明

从 megumi_methods 导入 Scope、preflight 和 sampling_scope。先复制示例，独立填写目标权重和研究假设，再生成审计记录。旧版未声明 scope 的 Game 不能执行。调用 game.check() 只做静态检查，preflight(game, limit=4096) 另在受信宿主上枚举可达路径。它会调用 menu 并推进物理过程，不调用策略和 payoff。请在小题上先核对以下各列，再运行 play 或 tree。

|核对对象|声明与记录|
|---|---|
|初始分布|按 kind 指定正整数相对权重 prior。每个 kind 对应一份固定 private 和 state，细分类型请另取名字。target 和 actual 是归一化分数。cases 含每行 weight、probability、seed、scoring_state、SDK 实际数值初态 initial 和因子抽样 sampling。评分字段不写入物理初态。按种子抽初态也可能引入额外相关性。|
|后续机会|仅支持 chance="finite-seeds"。类型 k 下种子 s 的条件质量为同类同种子权重和除以该类总权重，见 seeds。默认要求各类种子律相同，故意绑定须写 conditional_seeds=True。相同分布仍只覆盖指定种子，真实信道期望另算。|
|信息划分|仅支持 memory="perfect-recall"。对照 cases 每条 paths 下每一项 view 的当前投影、本人线索、过去活动期投影与选择、菜单和 info。同拍行动都在结算前选择。memory_window 仅裁当前投影。强制动作进入记忆，即使在求解树上没有节点。|
|行动与费用|plans 列出完整标签到计划的映射。默认 plans="all"。声明 plans="single" 才筛掉组合。可另传 menu 缩减，excluded 标记各项原因，view.actions 为有序菜单，submitted 为提交标签。对照回放 costs、gains 与下一步余额。期初逐轴检查，已执行但未送达仍扣费。|
|抽样单位|默认发现独立、各层逐边逐事件。配好世界后须独立声明 discovery、shared_expression 和 groups。例见下文。|

```python
scope = Scope({"default": 1}, "finite-seeds", "perfect-recall",
              groups=(("a", "b", "out", "x"), ("a", "c", "out", "x")))
```

sampling_scope(world) 返回标准世界各物理边的层坐标规则。sources 只标记来源。shared_expression=("a",) 表示 a 的同一事件共享表达，事件间可不同。上例的组坐标在同一步同层替代两端和事件号，重复发送也共用随机数。层间坐标分开。共同随机数在不同矩阵行上可能产生不同结果。decoders 冲突擦除可再改变接收结果。抽样范围不证明矩阵值、路由或具体发现率正确，须核原始配置及逐事件轨迹。

这些检查按 v5 的有限特例区分初始律、转移抽样、信息映射和可行集。审计只覆盖声明和可达路径，不检验回调纯度、科学假设或任意原始树的来源。play 和 tree 复查声明，不隐式预建审计树。求解器仍消费原 players、root 两字段。请在同一份未改动的输入和回调上运行，分开保存审计、树、世界、源码、环境和回放。审计记录含全局私有信息，禁止交给玩家。

## 按固定策略推进

`evaluate_paths(game, policies, rows.append)` 只校验一次先验，依次运行每个案例一条路径，逐行交给可信接收端。每行含 index、probability、payoffs 和 replay。返回各席在原案例表上的精确加权收益。只接受确定性单席策略这一研究假设，代码无法排除回调借用外部信息。可配合 [measure](../README.md) 使用。中止时接收端保留已完成行，不把部分和归一化，不做偏离保证。不执行预检或建树。若只需一个案例，使用 play。

tree、preflight 和 evaluate_paths 仍为同步接口，Python 3.11 起可用。每次调用独享一个 asyncio.Runner，逐步串行调用公开的 HostSession.advance_async，异常时退出上下文关闭。不得在当前线程运行中的事件循环内调用。每条路径独立创建 HostSession，保留原始种子、完整历史与记忆。树仍逐叶重走前缀并核回放，预检仍跳过结算回调。play 保留 HostSession.advance。
