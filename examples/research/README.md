# 用自己的组织规则做配对实验

解压本地科研候选包后，在本目录打开终端。只需 Python 3.11+ 和一次安装。下文用 CPython 3.12，普通 CPU，单进程。Linux、macOS 可用以下命令。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ./megumi_engine-2.0.0rc24.dev6-py3-none-any.whl
python -I research.py study.py --out first.jsonl
python -I -c "import json;print([(r['case'],r['metrics']['net']) for r in map(json.loads,open('first.jsonl'))])"
```

Windows PowerShell 用 `py -3.12 -m venv .venv` 和 `.venv\Scripts\Activate.ps1` 替换前两行，或直接用 `.venv\Scripts\python.exe` 替换之后的 python。若 python 只跳转到 Microsoft Store，请使用真实解释器路径。也可用 uv venv --python 3.12 .venv 与 uv pip install ./megumi_engine-2.0.0rc24.dev6-py3-none-any.whl，然后用 .venv\Scripts\python.exe 执行。若系统没有 venv，请先安装对应版本的 venv 组件。依赖是 NumPy、PyYAML、Pydantic 及其依赖，首次安装通常需联网。可在目标同平台、同 Python 版本的联网机用 `python -m pip wheel ./megumi_engine-2.0.0rc24.dev6-py3-none-any.whl -w wheels` 备齐，再将 wheels 目录带到离线机用 `python -m pip install --no-index --find-links wheels megumi-engine==2.0.0rc24.dev6`。保存 `python -m pip freeze` 与平台信息，跨系统重新准备本机依赖包。

本包固定使用未公开发布的 dev6 候选及配套 manifest.json、browser-sdk.zip。轮子 SHA-256 为 `693db58b52ea11a88ea89df109309a163c8620054b05ff25ac589d6486f8ba27`。旧发行版的 World 示例不能保证支持此处的 HostSession 和组织编译，勿混装。research.py 是随包的独立科研脚本。浏览器包用于核对引擎，本脚本仅用 CPython。若仅拿到仓库中的示例源码，须另备对应已安装的引擎和下文所列公开输入。

## 十分钟改一条制度

预期第一局结果为 `[('review', 0.9), ('divert', -0.1), ('strict', -0.1)]`。source 发一次报告花 0.1，reviewer 批准得 1。divert 只把消息送往 archive，strict 只把审批门槛提高到两份。

1. 将 study.py 复制到自己的项目，改名 mine.py。在 DESIGNS 字典增加 `"new": ("archive", 2)`，其余保持不变。运行 `python -I /完整路径/research.py /项目路径/mine.py --out second.jsonl`。第四项应为 −0.1。路径有空格时加引号，输出用新文件名。
2. 把 judge 的函数体换成下面一行，重跑并换输出名。四组都应变为 0.9。这一策略即使没有收到报告也在第二步批准。
   ```python
   return ["approve"] if view["step"] == 1 and ["approve"] in view["plans"] else ["idle"]
   ```
3. 在 score 中把 0.1 改为 0.3，四组现在应为 0.7。引擎扣除的是动作资源 energy，研究者定义的是分析收益，二者分开记账。

## 编写自己的研究文件

研究文件是受信的 Python 代码。仅运行已经审核的文件。无需安装本脚本、改模块路径或访问仓库。文件顶层提供以下约定。

* `CASES` 是有序且不重复的非空字符串列表。可以从参数笛卡尔积生成。用可读案例名区分政策、机制和参数。
* `build(case, seed)` 每局返回 `world, policies, score`。可用 `from megumi import World` 后调用 `World.load(Path(__file__).with_name("minimal.yaml"))`，或像 study.py 那样调用 `compile_structure(base, structure)`。后者返回 World、展开的场景和含授权来源的私有索引。base 写席位、资源、动作、物理边和轮次，bindings 把职责分给席位，grants 授动作，networks 规定职责间有向通路，routes 把信号动作接到通路。添加新通路还须有物理边、对应动作与策略。按席位名排序后的下标用作发送者编号。保持席位和动作顺序稳定，同 seed 跨制度不保证不同图上所有抽样都一一对应。
* `policies` 为每个席位名提供单参数函数。研究者可以用工厂函数把本人的私有位或记忆封进该席策略，每局重新创建。只对活跃席调用，返回本席 `view["plans"]` 中一整项列表。同一步先收齐再结算。错误会指出 case、seed、step 和 role。不要把真值、对手位、种子或共享可变状态放入策略。受信 Python 函数能读全局变量，不具备恶意代码隔离能力。
* 本例标准视图的 `view["step"]` 从 0 开始。`view["info"]["events"]` 是本席可读事件，例 `{"turn":0,"sender":1,"symbol":0,"id":"0/b/0"}` 表示第 0 步发送者 1 传来已知 0，最早下一步读取。相应 observations 为 `[轮次, 发送者下标, 符号]` 构成的列表。没有该记录表示此席没有看见它，不能据此推断全局无人发送。有接触却缺失内容也不能当成 0。按事件 id 或 turn 去重，历史可能跨步保留。预算见 info 的 resource_names 和 budget。不要从其他席推断当前行动。
* `score(history)` 在终局拿到原生回放重建的历史，返回 JSON 字典。用 `step.actions` 读取本例单动作的实际结果，复杂计划需逐事件核对。另有 `step.costs` 与 `step.budgets`。原生回放不会验证自行抽取的真值和收益。所有结果含私有信息，只交给获授权的研究人员。
* 附件在相对研究文件的位置读取，写明 `INPUTS = ["inputs.json"]` 以纳入散列。脚本记录研究文件、入口、声明附件的 SHA-256、依赖版本、案例、seed、角色顺序、指标和原生 replay，包括 config_hash、rng_version、actions 与 fingerprint。外部模型、未声明文件、包外服务和环境变量需另行冻结。散列不能认证作者。

## 单机、分片与复算

```sh
python -I research.py study.py --start 20 --count 4 --out serial.jsonl
python -I research.py study.py --start 20 --count 4 --shard 0 2 --out a.jsonl
python -I research.py study.py --start 20 --count 4 --shard 1 2 --out b.jsonl
python -I research.py study.py --start 20 --count 4 --merge b.jsonl a.jsonl --verify --out checked.jsonl
```

每个 seed 跑全部案例。按同 seed 两案例的指标差配对，再跨 seed 汇总。服务器可把两条 shard 命令交给不同作业。第 i 片从 start+i 起每隔 TOTAL 个 seed 运行，编号从零开始。保持脚本与输入字节一致，传回文件再合并。输出按 seed 与 CASES 顺序排序。环境字段允许不同，复算逐行比较指标和原生轨迹等科学内容。合并在内存中进行，大研究按 start 分段。普通合并检查摘要、来源、覆盖和重复，--verify 还会重跑策略与打分。已有输出拒绝覆盖。失败时检查文件名、分片总数、版本、换行符、私有随机源与模型限制。仅经审核的大席位本地世界可使用 --trusted-local，其余负载限制仍在。见 [宿主边界](HOST.md) 与 [组织编译说明](ORGANIZATION.md)。

## N31 第三节独立核对

使用 Sun Wu (2026), *When Instructions Carry Evidence: One-Bit Aggregation and Team Capacity in MEGUMI*，[DOI 10.5281/zenodo.25434237](https://doi.org/10.5281/zenodo.25434237)。取自 [复现附件](https://zenodo.org/records/25434237/files/MEGUMI-N31-replication.zip) 的原样 inputs.json，案例 510200 从 0 起第 8 行，SHA-256 为 `1f6e8e1c5ead1b5bc7776888cf76cd6888e77210c245938d1541cfaad1d2860e`。数据与论文采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本例独立实现选定协议，只用附件中的输入，保留十进制字符串精度。

```sh
python -I n31.py
python -I n31.py research.py
python -I research.py n31.py --count 10 --out sample.jsonl
```

第一条以有理数枚举真值和三位信号，第二条另核对六组各 16 条 SDK 路径的终判、报告数及原生重放，第三条才是抽样。每位独立条件错误率为 m+(1−2m)eᵢ。模拟用独立于引擎的 Random(seed) 产生真值和私有位，同 seed 各组共用。有限枚举与抽样共用费用函数。小样本均值会波动。

|协议|固定政策|准确率|平均请求|净值|
|---|---|---:|---:|---:|
|ask|总问 1，领队与 1 都赞成才通过|0.814557|1|0.809211|
|conditional|领队位为 1 才问 1|0.814557|0.432217|0.811277|
|fixed|专家回 OR，领队位为 1 才采纳|0.844155|2|0.826204|
|command|领队位为 0 指令 AND，为 1 指令 OR|0.864931|2|0.846979|
|parallel|两人并报，三人多数决|0.864931|2|0.846979|
|adaptive|先问 0，与领队相异才问 1，多数决|0.864931|1.351352|0.849339|

a、b、l、s 依次是 0、1、领队 2、专家。未使用席位只等待。固定领队本人免费，按组付参与非领队的工资一次，conditional 未追问也付 1 的工资。每份外部原报告另扣 q，专家汇总和控制指令不重复收 q。专家或新增回复槽各付 wage 一次，边费为零。这里以有向通道和固定策略控制可接收的报告数，动作 slot 是发送和终判的资源。分析前由 validate_protocol 独立检查原生结算的领队收件上限、逐步有向链路、报告诚实性和动作。即使自写策略跳过 received，超量或错时样本也会报错，不能进入统计。运行 python -I check_n31.py 可见越限和错时两项反例。若改变可行协议，需要同步更新检查规则与精确模型。检查仅针对本例，通用引擎不会自动推断论文假设。条件追问显式占一步，adaptive 的四步依次为首报、条件询问、回复、终判。其余为两个通信步和一个终判步。没有额外时间成本。诚实报告、控制语义和报酬由研究文件建模。

把 COMMAND_FEE 改为 `F("0.01")` 后重新枚举，command 净值降至 0.836979412。改渠道在 organization 的 links 操作，如 "ls" 表示领队至专家。删除必要链路而保留原策略会在 received 的发件人检查失败。换汇总策略可改 specialist 中的 rule。exact 使用独立判决公式，改策略后应先发现路径差异，再按新研究假设更新公式。这里只核对选定政策，未搜索全体可行协议或证明最优。扩展到相关错误或噪声信道须同时重写抽样和精确模型。

整包另见 [新问题与变体](board/) 和 [跨平台验证](portable/)，两者各有独立说明。
