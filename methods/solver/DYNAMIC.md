# 多人完美记忆树的偏离检验

**先选对信息制度。** 有可信协调者、开局就能看到自己整份计划时用 search 或 audit。没有协调者时用 independent 评估独立策略。若规定开局承诺且不能反悔、逐步揭示建议、协调者知道真值、允许联手改策或不完全记忆，这里没有相应的求解模式。可选安装 solver 的 dynamic 依赖，复用 SciPy/HiGHS。验算已有策略不需要 LP 后端。

~~~python
import json
from pathlib import Path
from megumi_solve.dynamic import search, audit, independent

game = json.loads(Path("evidence/tree.json").read_text())
result = search(game, rounds=20, tolerance="1/10000000")
print(result["status"], result["max_gain"], result["max_arrival_gain"])
review = audit(game, result["library"], result["support"])
print(review["values"])
fixed = json.loads(Path("evidence/fixed.json").read_text())
print(independent(game, result["library"], fixed["marginals"])["gains"])
~~~

先执行 `python -I solver/dynamic_trial.py evidence` 生成样例。上例的 fixed 针对同一版求解产生的计划编号，其他解应按计划内容重配。提交给研究者时连同计划库一起保存。必须在可信宿主执行。全局树、案例、联合分布的实际抽签结果和审计记录不可交给玩家。执行一条私人计划只需返回 `plan[view["info"]]`，每次使用同一份计划。条件改策可在指定到达点切换到返回的最佳响应计划。

## 输入和输出

- game 接收 [建模接口](../core/README.md) 的 Game 或 tree 输出。支持 2–12 席且角色互异。终局按席序给有理数字符串，机会用正整数权重。决策节点使用本席 info 和有序菜单。同席同一标识的菜单及此前本人信息集与选择序列必须相同。原始 JSON 无法证明 info 只包含授权观察。任意编造标识可能泄露真值。SDK 树才提供实际投影轨迹，仍需自查回调和输入。整棵树的机会律固定且与推荐独立。
- library 按席名给完整纯策略列表。每份计划须为该席在树上所有显式决策信息集各填一个合法行动，包括偏离后才到达的点，必须无重复计划。SDK 的 tree 已自动执行并折叠强制行动。手写 JSON 若保留单一行动的决策节点，也须填写其 info 到唯一标签的映射。无决策席使用一个空字典。support 是联合分布的正支持列表，每项含 profile 和 probability。前者按 players 顺序列各席计划下标，从零起，后者是正有理数字符串。严查重复和归一化，未列剖面质量为零。
- audit 按席给 values，再在 audit 列表内逐席逐正质量推荐输出推荐下标 recommendation、质量 mass、遵循收益 base、最优收益 best、增益 gain 及一个可执行的完整最佳响应 plan。后三个数以本人的推荐为条件。arrivals 列出遵循至本席各正概率信息集 info 的条件到达率 reach 及再条件此处的 base、best、gain。收益包括全局历次结算，之差是从这里起允许任意改策的好处。未到达处没有条件判断。max_gain 和 max_arrival_gain 是两种不同增益的最大值，空到达表按零计。
- independent 接收每席与计划列表对齐的概率串列表 marginals。私人抽签相互独立，开局各抽一次，沿用 audit 检查。gains 是各席抽签前的最优收益减原混合收益，max_gain 仍是按本人抽中哪一份计划分条件的最大增益。纯剖面可用单元素列表。可以验证给定剖面，未提供独立混合纳什搜索。
- search 的 initial 为可选初始库，默认每席一份计划，各信息集选首项。输出最终 library、support、audit 结果和逐轮 trace。每轮 sizes 按席序给最终库前缀的长度。restricted_gain 为库内逐席逐推荐最大偏离正部。每轮以非负、归一的剖面概率为变量，每席每个推荐 r 对库内每个替换 d 加一行约束。对本人收到 r 的所有剖面，将替换净增益按剖面概率加总，要求不大于零。按各席收益之和最大化选一个数值候选。将微负值截到零后用浮点数的精确有理表示归一化，分数复核所有正质量推荐。库外正增益超过 tolerance 的逐推荐最佳响应去重并加入原席库，重新建完整交叉表。相同最优动作取菜单首项。
- verified 仅表示分数重算后的 max_gain 不超过指定非负有理容差，检查的是战略式相关均衡。稀有到达的 max_arrival_gain 可能更高。若要求两者都为零，设 tolerance="0" 并检查两列。limit 为轮数耗尽，numerical 为库内增益已超容差。输入、后端或内部一致性错误抛出异常。没有全域福利界、均衡唯一性、离轨信念、序贯理性或连续真实噪声保证。

## 最佳响应与预算

固定本席推荐，保留对手整组计划及联合质量。对手在本人改策后仍按实际到达的历史查表。遍历机会和所有本人合法行动，不能给本人分支再乘遵循概率。将叶收益按机会和整组计划质量累计到本人最末行动序列。完美记忆保证每个信息集有唯一父序列，首次深度遍历顺序中父集在前。逆序对同一信息集先合并隐藏历史，再选一次最大，将值累加给父序列。另沿原荐行动求遵循值。空序列的差除以推荐质量就是条件增益。到达信息集时，已遵循的本人前缀唯一，两种延续值之差除以该点联合到达质量即可。离轨分支仍影响开局改策收益。随机混合的期望不超过最佳纯响应。

整树上限 4096 节点、深度 64，收益绝对值至多一百万。设每席库长 K，联合剖面数 N 为各 K 之积，替换行数 M 为各 K(K−1) 之和。每次搜索限 N ≤ 65536，N 乘以 M 加席数的和 ≤ 2000000。独立乘积支持也限 65536。建表、审计和保留全部轮次可能昂贵。用 megumi_budget.measure 包装，指定 nodes、plans、cells、bits、seconds、rss_bytes 等，参照[总说明](../README.md)。plans 在此限制每席当前库长，cells 按上述乘积。超限不交完整解。协作计量不能限制原生工作区、所有中间值、未包装的输入构造或硬中断。

## 分别验开局和途中

用同版本轮和 solver/check_arrivals.py 在解压目录执行。默认两项容差均为 1/10000000。示例模式输出六行，其中 first 固定一轮，strict 以零容差重新搜索。文件模式使用 audit 在原树上重算提交库和联合分布的偏离，要求原搜索状态 verified 并且两项都不超过所给容差，合格退出 0，未过线退出 1。只检查正质量推荐下遵循可达点，未认证输入来源或搜索过程。

~~~sh
python -I solver/check_arrivals.py
python -I solver/check_arrivals.py --files evidence/tree.json evidence/search.json --opening 0 --arrival 0
~~~

示例中 x 仅以一亿分之一的概率到达 i。行动 a 得 0，b 得 10 + d/10¹⁷，d 取 −1、0、1。首轮遵循 a，开局增益 10⁻⁷ + d/10²⁵，精确比较分别得 verified、verified、limit。三者到达 i 时都可多得约 10，默认途中判据全拒绝。零容差重搜改为 b 后两项都归零。violations 逐项列出席位、推荐下标、信息集、到达概率和条件收益。示例模式只展示比较，实际验收请使用文件模式。
