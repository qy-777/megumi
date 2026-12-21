# 一次同时行动的全部纯策略均衡

如果问题是“每个私有类型应该选什么，哪些组合使双方都不愿单独改变决定”，可用此包枚举纯策略贝叶斯纳什均衡。允许一般和、零和、相关类型、不同类型有不同动作，以及多种状态对应同一对类型。需要混合策略或接收人能看到发送人的动作时请看 [solver](../solver/README.md)。

在预览包根目录安装。只做纯策略分析无需安装 PyGambit、Nashpy 或 SciPy。Windows x64 实测 Python 3.12.13，使用 OR-Tools 9.15.6755（Apache 2.0），第三方依赖单独安装。

```sh
python -m pip install ./megumi_engine-2.0.0rc24.dev6-py3-none-any.whl ./megumi_solve-0.5.2-py3-none-any.whl ./megumi_pure-0.5.2-py3-none-any.whl pytest
python -I -m pytest -q pure/tests
```

## 在自己的研究问题上用

在 core 的 Game 中把先验写进 cases，每方能看到的私有类型写进 private。两方在同一轮独立提交动作，payoff 读取实际结算和研究者知道的状态。把构建好的 game 传给下列函数，也可以直接用 core 导出的树字典。信号传递示例中的接收人可以看见先手动作，不适合此方法。

```python
from megumi_methods import tree
from megumi_pure import pure, verify_pure

def analyze(game):
    data = tree(game, limit=4096)
    result = pure(data, limit=1000, seconds=30)
    count = verify_pure(data, result)
    print(result["status"], count)
    for solution in result["solutions"]:
        print(solution["plans"], solution["values"])
    return data, result
```

每项 plans 按角色、信息集给出确定动作，values 按 players 顺序给出先验下的期望收益，用有理数字符串表示。实际执行某一解时给每方自己的计划，按 plan[view["info"]] 取动作。不同解之间未定义抽签或推荐顺序。保存树和完整结果为 JSON 即可交给另一位研究者复核。

| status | 如何解读 |
| --- | --- |
| complete | 搜索穷尽，complete 为真。此时空列表才表示所声明范围内没有纯策略均衡，不能据此排除混合策略均衡 |
| limit | 已达到解数上限，即使最后一项碰巧是最后一个解也保守标为未穷尽 |
| timeout | 搜索到时，可能只找到部分解或尚未找到任何解 |

verify_pure 对每个提交的解按原始分支概率用分数核算收益，并逐类型比较所有备选动作，拒绝重复、非法或有利可偏离的计划。完整性声明另通过排除每个已提交的计划对，再用 CP-SAT 寻找遗漏解来核对。只有剩余约束不可行才接受完整性，60 秒内无法确认也会拒绝。未穷尽时只检验所列解，无法从数据证明当时的停止原因。返回值为通过验证的解数。

## 范围、规模和测试

树必须从一次正整数权重的机会选择开始，每个分支随后恰有双方各一个决策，再直接到达终局。序列化时后写入的一方必须在先手的任何动作后具有同一信息集。core 略去的强制单动作节点可能使某些分支不满足此形状。沿用 solver 的公共树限制，另限两方合计 64 个信息集，每个至多 12 个动作。每次最多收集 1000 解，搜索时间可设为大于 0 且至多 60 秒。该时间仅约束求解阶段，树生成、模型构造和复核另计。

每个信息集恰选一个动作。对每个候选动作与备选动作，按先验加权两者对各个对手类型和动作的收益差，再以对手选择变量表示期望差。选中候选动作时差值必须非负。该类型总概率为正，因此无需除以类型概率。按行清除分母，整数系数绝对值之和必须小于 2⁶⁰。单线程 CP-SAT 枚举满足所有约束的赋值。此方法不需要列举全部计划对。

测试中的一个独立问题有两方各 6 种类型、每类 3 个动作，类型相同的分支权重为 2，其余为 1。动作一致时双方分别得 1 和 2，否则均得 0。枚举得到 153 解，测试另用 NumPy 对 729 × 729 个完整计划对计算最佳应对，逐项比对解集。测试还覆盖并列最优、无纯解、漏解、超时、数量上限和暴露先手行动的拒绝。

## 只查指定信息集采取相同行动的均衡

0.4.0 可通过 equalities 指定候选范围。研究者需自行判断角色、类型、先验和收益是否具有要研究的对称性。这个选项只要求同组信息集选择同一动作标签，不判断博弈是否对称。所有单方偏离仍可改变任意单个信息集的选择，即使这样会打破组内相等关系。

下面是可直接在预览包根目录执行的完整例子。保存为 check_scope.py，运行 `python -I check_scope.py`。示例读取随包测试的可信本地构造函数。每方有五个类型，每类有两个动作，在这个特例中所有动作对的收益相同。先验按 (0,0)、(0,1)、…、(4,4) 排序。研究者在同类型的五个分支中分别把两个角色的决定配对。

```python
import json
import runpy
from megumi_pure import case_info, pure, verify_pure

make = runpy.run_path("pure/tests/test_pure.py")["simultaneous"]
data = make(5, 2, ties=True)
diagonal = [0, 6, 12, 18, 24]
groups = [[case_info(data, k, role) for role in data["players"]]
          for k in diagonal]
print(groups)
unrestricted = pure(data)
assert unrestricted["status"] == "limit"  # 2**10 超过 1000
restricted = pure(data, equalities=groups)
submitted = json.loads(json.dumps(restricted))
assert submitted["complete"]
assert verify_pure(data, submitted, equalities=groups) == 32
```

换成自己的研究问题时，用 data = tree(game)；case_info(data, k, role) 按 game.cases 从 0 开始的第 k 项找该角色在该分支的 [角色名, 信息集标识]，无须猜哈希值。若两类信息集从未一起出现，可分别选择不同分支下标，例如 `groups = [[case_info(data, 1, "A"), case_info(data, 3, "B")]]`。如果两个分支对某人不可区分，返回的同一标识只应在同一组出现一次。最多 64 组，每组 2 至 64 个不同标识。组内菜单的标签集合必须完全相同，顺序不限，不自动翻译异名动作。

非空约束按输入顺序写入结果的 equalities 字段，complete 仅声明该范围内已经穷尽。复核方应从自己认可的研究设计重建 groups，再传给 verify_pure，切勿从提交结果里复制约束当作可信输入。复核要求范围与顺序完全一致，检查每项解满足这些等值关系，并在相同约束下排除已给解后重新求解以检查遗漏。省略 equalities 或传入空列表时沿用 0.1.0 无条件格式，结果不含此字段。无条件复核会拒绝受限结果，反之亦然。
