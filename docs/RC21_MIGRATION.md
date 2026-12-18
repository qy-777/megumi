# WorldKit 2.0.0rc21 接入与验收

由 rc20 升级。独立安装本目录 wheel，浏览器同时替换 manifest.json 与 browser-sdk.zip，按 SHA256SUMS 核验。上游世界、视角、回放三份 Schema 均不变。作者协议请读 capabilities.json 和 authoring_spec.json，按能力键判断。大型展开菜单可能增加动作族元数据并改变配置哈希。请保留原包验真旧局，更新后重新编译，重新生成试演和回放。无须新增运行依赖。

## 最短接线

运行 `python -I history_probe.py`，比对 history.vectors.json。history.json 是可编辑的单文件世界。多模块输入仍为路径到 UTF-8 JSON 文本的映射，先调用 validate_project，再用 assemble_project 取世界和来源表。浏览器强制沙箱，桌面预检请先设置 MEGUMI_SANDBOX_MODE=1。功能从 megumi.worldkit 导入。

```python
w,names,menu,signals = compile_world(d)
seats = policies_for(d,names,menu,signals,diagnostics=True)
s = w.session(17,seats=seats,streams=streams_for(d,seed))
async for event in s.stream(auto=True):
    pass
wire = w.export(s).to_dict()
views = await views_for(d,wire,"r0")
other = await branch_once(d,wire,1,"r0",["idle"])
```

## 从尝试到下一步

* 人物动机用 people[].motives 的 id 和正整数 weight，规则用 motive 指定本人值。可用不同角色规则与优先级配置寻人、协作、替代方案。strategy 为 rules 时无命中等待。规则不增加合法行动。开局按稳定键抽一次。streams_for 使用独立的 initial、policy、channel 坐标，可显式替换其中一个。主种子 17 仍控制发现等其他过程。重放和分叉保留原始抽样。
* 世界可加 environment 数组，例如 [{"id":1,"chance":50}]，概率为 0 到 100 的整数百分比，最多 16 项。普通即时 task 用 hiddenEnv 指向该项，不能与 hiddenBy 或 process 并用。隐藏结果不改变尝试资格。失败仍付硬成本，传出的行动消息只证明尝试。成功才执行该任务的成功效果并记入发起者累计回执。单次尝试可通过 when="attempted", event=8 检查上一引擎步本人是否执行任务 8，source 可指定当时对象或 -1。规则 checks 中 {"kind":"ack","ref":8,"value":1} 指本人任务 8 成功累计至少一次，适用于 hiddenEnv 或即时 hiddenBy。重复尝试后不能用累计数证明最近一次成功。禁止把 ack 当动作门禁或读取他人回执。
* rules[].history 是 1 至 12 个同时满足的条件，独立于 checks 的 anyCheck。例 [{"kind":"no","action":3,"source":2,"within":6,"minAge":2,"min":1}]。按引擎步计算，最近已结算步年龄为 1，两个端点都含。source 是作者人物 ID，-1 为任意。默认 direct 只含给本人的内容，seen 包含合法旁观内容，群体报价和非定向公开任务用 seen。按解码后 kind 与作者行动 ID 计次，接触、未察觉均不算内容。max=0 仅表示没见到，不能据此推断未发出或违约。诊断 passes 中命中核对 history 的 index、count、passed。此计数不提供跨事件因果归属。
* 取消每席固定 20 条限制。按步数、追加次数、每条检查、菜单长度、历史扫描量核算。上界分别为 131072 个条件单位、524288 个候选扫描单位和 8388608 个观察扫描单位。多槽和全历史规则增加工作量，建议先用 25 到 35 条短规则跑 validate_project，再测目标设备。

## 私有复盘与授权

* views_for 返回该角色从开局至终局的 rounds+1 份 PlayerView。第 step 步行动前取 views[step-1]。逐步可用 evidence_for(d,names,signals,view.info)。宿主必须在调用前授权该席位。完整 wire、诊断和全局事件均为宿主私有。
* audit_events(d,wire,authorized=True) 要求全局审计授权，按 (step,sender,event) 关联真实动作与每条交付。step 从 1 开始，received.turn 从 0 开始。id 是运行时键，action 是作者 ID，target 是行动对象，receiver 是实际观察端。状态 content 才有 received，contact 与 absent 均为空。stages 是仅供审计的原值及三层符号，接触时也可能包含原文标识。禁止将整行或 stages 发给玩家。转述另计新事件，不能推断因果。
* 可选 reveal 示例 {"activity":[0,1],"messages":[{"from":0,"to":1,"action":3}]}。activity 只声明可展示活动类别的席，messages 逐个指定有向发收与作者动作，反向另列。curtain 只管地点。宿主必须独立授权、逐条过滤、白名单构造展示字段。声明本身没有提升权限或自动脱敏的能力。
* branch_once 仅收普通 WorldKit 完局 wire 字典、从 1 起的有效步号、角色键和非空合法行动键列表。跨局转移不支持。保留前缀和当步其余席位行动，之后全席按传入工程重决策。使用原工程才能检查同策略反事实，行动日志不绑定作者的策略版本。若原局后来有人手动控制，建议同时跑原动作分叉作对照。差异只说明该设定下的轨迹变化。

## 工作量与证据

外部 YAML 仍限 64000 字符且禁别名。内部编译出的纯数据单独按紧凑 UTF-8 限 256 KiB，经过同一 ScenarioTemplate 和沙箱，禁外部解析器。大菜单逐席核算，宽恒等通道需能证明共享和采样开销，多槽、信道投影、动态矩阵仍可能拒绝。没有手机帧率保证。

独立安装 518 项回归通过。Chrome 无头浏览器用本地 Pyodide 载入候选包，主种子 17、streams_for(d,2)，以下为单次桌面测量，不含加载解释器。三局的 CPython 与 Chrome 指纹一致，均已校验完整重放、逐席中的首席投影和首步原动作分叉。

| 作者输入 | 编译至导出秒 | 含复盘及分叉秒 | 指纹 |
|---|---:|---:|---|
| romance/full-first.json | 0.472 | 2.325 | f154a1c2929331caec065e46af423761 |
| court/early.json | 0.140 | 0.889 | 51d45cf96352d3dcfb2257d5e15c4dbd |
| court/world.zip | 0.129 | 0.904 | 1bc6ca975b3279685de222ddb2316b6e |

作者原稿不随 SDK 分发。可用 history_probe.py 独立复验核心语义。
