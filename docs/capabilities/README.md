# MEGUMI 能力交接 v1 · 修订 2

新增的目标、组装、时钟和快进协议见 CYCLE.md，直接运行 verify.py 可同时验证首版与新增能力。index.json 中 revision 为 2。首版封存目录继续独立使用 revision 1 的回执。

这是封板 2.0.0rc11 的局部契约，覆盖设备尝试、反馈及多阶段计划。SDK 版本与交接修订号独立。index.json 的 capabilities 对象键跨版本稳定，语义不兼容时分配新键。新增能力必须给公开入口、限制及 runner 可执行的正反检查名。未列能力视为尚未验收。World.capabilities() 只供宿主诊断接线，不替代本索引。不得把校验包及世界定义作为玩家资源发布。

## 从零复验

1. 在可信环境校验封板目录及本目录各自的 SHA256SUMS，核对 index.json 中 wheel 与 browser-sdk.zip 的 SHA-256。在干净环境安装该 wheel。选择 CPython 完整检查时同时安装 httpx。不要从产品或 SDK 源码目录导入。
2. 在本目录运行 `python -I verify.py`，输出 passed 和 skipped。3 组 HTTP 检查使用 MockTransport，绝无真实模型调用。禁网沙箱运行 `python -I verify.py --offline`，明确跳过这 3 组。
3. 可选浏览器门禁使用本地已备齐依赖的 Pyodide 目录 PYODIDE_DIR 和 Node。PYTHON 可指向 Python 可执行文件。运行 `node verify_browser.cjs ../2.0.0rc11/browser-sdk.zip`。脚本校验压缩包和内部运行时，只把数据与检查脚本放入虚拟文件系统。
4. `python -I check_consumer.py --self-test` 仅验证比对器。下游实际结果使用 `python -I check_consumer.py lab-results.json`。任何失败应保留具体能力键、检查名和复现输入。下游无需引入任何 Core 私有模块。

## 纯数据边界

- cases.json 给出世界文件名、种子、动作轨迹、接收端预期、重放指纹和 12 个独立阻断变体。blocked 的 path 是对成功世界现有值的单点替换，每例从原始输入重新开始。不得向玩家解释未授权原因。
- devices.ok.json 与 devices.fail.json 只差 rx 私有 headroom 取 5 或 4。devices.invalid.json 从失败世界给 tx 加隐藏门槛，必须拒绝，不能静默忽略、改写成禁用按钮或自动公开余量。世界文件为 JSON，直接将文本传给 World.from_yaml。保持 actors 声明顺序，按各自 World.observe(session, role).info.actor 映射席号。
- 两台设备都用 actors。地点按本机可见区间和授权同地判断。已锁定、质量达标、温度未越界、至少剩三步、上一步收到 rx 的符号 0 必须同时成立。设备的 energy 和 bandwidth 是硬预算。读取 resource_names 对齐各轴，不能依赖数组位置。整个计划用 plans 或 PlanSpace.restore(view.space) 校验，不能从单项合法直接推出组合合法。
- 第 0 步同步，第 1 步发送，第 2 步接收方可反馈，第 3 步发送方才看见反馈。按每步决策前取样。tx.expected.json 含前 3 步共同视图与反馈分支，hint 是示例适配器的稳定提示键。不要把下一步反馈或另一方菜单提前拼入提示。
- transmit 已执行即扣电能 2 和带宽 2。effects 据尝试前的私有余量更新 rx 的 outcome 和 wear，分别为 1、1 或 −1、2。wear 是额外损耗记录，不会自动消耗硬预算。若业务需要余额约束，须另用真实账户与结算。rc11 没有按隐藏值动态改变动作硬成本的入口。并发门槛读取同一步初值，不能预支。
- 本例 outcome 指处理尝试结果，不是收件凭证。即使本次信号未送达，动作效果仍可发生。只有 rx 收到符号 1 才能发相应回执，也可以保持沉默。需要以实际收件为前提的业务完成，应使用后续受证据约束的动作或授权结算。普通信道可能失真，观察符号不等于不可伪造的承诺。
- 私有字段不得映射到位置、可见中间标志、成本、动作 ID、未授权提示、诊断或模型上下文。social.positions 明确授权披露同地关系，复用 headroom 为位置可泄露相等性。projection_boundary 实测该反例，SDK 不会替作者分析所有间接数据流。Lab 编译器必须隔离用途，禁止把私有字段别名当成公开位置。要核验任意新模板，必须分别建立仅秘密不同的成对世界。回放初值、宿主日志、config_hash、全局指纹和编译异常均不属于席位视图。

## Lab 交接回执

下游在合成验收环境执行 cases.json 两条成功编译轨迹与拒绝例。以结构化 JSON 交给 check_consumer.py，字段如下。

|字段|约定|
|---|---|
|protocol / revision / sdk|取 index.json 的 protocol、revision、sdk.version|
|role / invalid_gate|tx 和 rejected，后者要求实际捕获拒绝|
|runs.ok / runs.fail|分别包含 fingerprint 和按步排序的 steps 数组，长度 4|
|每个 step 的 view|World.observe(...).model_dump(mode="json")，保留空值，直接与 tx.expected.json 比较|
|每个 step 的 hint|按发送尝试可用性映射 attempt_available 或 attempt_unavailable|
|每个 step 的 presentation_sha256|以实际席位渲染输入为准，涵盖显示顺序、按钮、禁用原因、文字与标记|
|每个 step 的 input_sha256|对策略实际输入作摘要，有模型时使用发送前完整请求体，禁网时使用宿主交给决策者的完整输入|

摘要采用小写十六进制 SHA-256。固定时间、标识、随机源和序列化顺序，先固定无关环境变量再采集。禁止将秘密不同的字段从实际输入中事后删除来通过比较。不要记录密钥或真实用户内容。回执只用于这两份合成世界。比对器能检查输入一致性，不能证明上报数据的真实性或代替产品端采集。无适配时报告缺口，不得伪造摘要或把自测当作产品验收。
