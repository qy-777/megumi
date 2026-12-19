# WorldKit 离线作者验真工具 v1

使用已核验的 megumi-engine 2.0.0rc22 wheel 或同版浏览器包。工具只依赖标准库和 SDK 公开接口，不加载作品代码，不联机。它在宿主侧持有完整世界和全部席位的记录。**包括摘要在内的输出只交给获授权的作者。** 请勿向玩家下发报告、调试器、整局 wire 或原始发收表。玩家端继续由可信宿主鉴权后用 World.observe 或 views_for 返回该席合法视角。浏览器本地打开完整作品不构成保密隔离。

## 快速复验

在新目录解压后执行以下命令。CLI 强制 SDK 沙箱，输出目录必须不存在。退出码 0 代表所有试验和分叉通过，1 表示失败，请检查明细。配置错误会在执行前报错。

```sh
python -I worldkit_audit.py world.json checks.json --out evidence
node check_worldkit_audit.cjs . /path/to/sdk-directory /path/to/local-pyodide
```

第二条供 CI，SDK 目录需含原版 manifest.json 和 browser-sdk.zip。先从可信交接渠道核验外层 ZIP 的 SHA-256，再核对 manifest.json 中各文件哈希。CI 验证模块与运行时、安装 Pyodide 本地依赖、对照 CPython 向量。模块导入无文件读写。可信作者在 Pyodide 载入 SDK 后，将核验后的 worldkit_audit.py 放上导入路径，用以下代码直接传普通 Python 字典，JS 输入建议先用 JSON 传递。保留 Python 生成的原始 wire JSON，避免前端把浮点值重写成整数。

```python
from worldkit_audit import audit
result = await audit(world, spec)
```

world 为已组装 WorldKit 世界。CLI 另接受 rc22 project 外层或路径到 JSON 文本的模块映射，模块走 assemble_project。按原工程固定顺序编译，禁止在验真时重排席位或动作。输出 summary.json、runs.jsonl、branches.jsonl 和 witnesses/<编号>.json，对应内存的 summary、runs、branches、witnesses。

## checks.json

* role 必填，填编译后真实席位键，例如 r5。它只指定可控席。auto 不换控制器。其他席保留原策略、独立的合法投影和预算。席位 ID 和数组位置分别记录在 names 和 actor。
* seeds 必填，可给不同的无符号 32 位整数列表或 {"start":0,"stop":24}，上限不含。主种子 17，按 streams_for 配置随机源。单批最多 256 个种子、512 个试验及分叉、65536 个席步。大世界先跑单个种子，浏览器建议拆批。全量视角包含逐步累积历史，可能占用大量内存。
* strategies 默认 ["auto"]。wait 只在受控席活跃时等待。固定方案例 {"name":"alternate","choices":[{"step":3,"actions":["a5"]}]}，其余步沿用自动策略。actions 是当时合法的完整计划，使用编译后键与规范顺序。非活动步或非法计划作为失败明细，不改为等待。条件策略复用原工程的 rules 或 utility。模型席位不在范围内。
* events 为名称到精确字段匹配的映射。多字段取交集。按 step、sender、id、kind、action、target、place、route、quantity 匹配执行事件。action 是作者动作 ID，id 是 SDK 键。再指定 receiver、status、receivedKind 或 receivedAction 即按发收双方逐次计数。status 取 content、contact、absent，后两者不匹配具体接收内容。没有交付记录不可推断未送达。转述是新事件。按 (step,sender,event) 关联原始事件，绝不将原始行动解释为接收者所见。
* 独立收据匹配例 {"receipt":"exchange","owner":"r4","settled":true}，可加 exchange、step。承诺用 receipt 为 commitment，可加 id、status、amount、remaining、step。仅按当事人每步实际收据计数。take 或 pay 行动不能代替到账证据。未声明事件不推断业务意义。
* outcomes 例 {"r4":["s1r4"],"r5":["s1r5"]}，指定终局各席 info.visible 中的真实字段。不可用即失败。缺省不判断同结局。utility 用 SDK 评估每席当前可知效用，缺失为 null。核对指定字段不代表证明作者的全部通关条件。
* branches 例 [{"step":1,"actions":["idle"]}]，每项独立干预自动基线的一个决策。原动作可作安慰剂。用 branch_once 与同种子从头单步替换交叉验证，断言开局、前缀和同一步其余行动一致，之后全部角色按工程策略重决策。若旧式有内部记忆的策略无法从断点复现，将报告失败。未改变实际计划的成功分叉不计入 changed。多次手动控制请用固定方案，不能当作单次干预。
* detail 默认 full。选 replay 仅保留 wire、names、actor 作为见证，适合批量筛查。拿原工程、配置、种子和策略以 full 重跑复核，重放指纹校验物理历史，不认证作者策略和手写叙述。SDK 沙箱不限制整个批次的累计时间或总内存。

## 读数边界

summary 按策略分别记录 requested、passed，事件 runs 的分母是通过局数，matches 是累计次数。activeSteps 是活跃席步，choiceSteps 排除唯一计划为 idle 的强制等待。topPlans 统计有选择时的完整计划频数，分母为 choiceSteps。inactiveRuns 无活跃步，noNonIdleRuns 有活跃步但从未执行非等待计划。单局 choices 中计划为 JSON 编码字符串。sameOutcomeDifferentPaths 仅列常规试验中指定结果相同、行动日志不同的两个见证。branches 的同结局另看 outcomeChanged。

索引 step 从 1 起，wire 的 t、diagnostics.turn 和原始观察 turn 从 0 起。projections[席位][step-1] 为决策前合法视角，最后一项为终局。diagnostics 按 turn 查实际策略和合法候选、条件、优先级、权重或效用读数。手动覆盖步只记录提交指令。SDK 没有逐项解释每个非法行动被哪条约束禁止，也不能从历史恢复作者未声明的心理原因。

分叉 first 分席列出首次差异，infoAfter 和 observationsAfter 是结算后信息或收件记录首次改变的步号，menuAt 和 actionAt 是后续决策步号。缺字段表示未见相应差异。bySeat 的分母为 changed。先见到信息差异再改变行动是筛查线索。一次受控替换只支持本局、本策略下的轨迹对照，不能隔离资源、位置、消息等中介的独立因果作用。
