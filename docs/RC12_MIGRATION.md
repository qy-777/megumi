# MEGUMI 2.0.0rc12 本地候选

## 安装与复验

校验 SHA256SUMS 及 manifest.json。安装本目录 wheel，网页加载配套 browser-sdk.zip 的运行时、菜单脚本及契约，禁止混用 rc11 运行时。执行 `python -I cycle_budget_probe.py`，Pyodide 载入后使用 `await verify()`。预期指纹为 `0bf19e6309ba246650ce41869a59e958`。同目录 cycle_budget.json 是可直接送入 World.from_yaml 的完整纯数据样例。

## 一个新字段

```yaml
runtime:
  phases:
    - {id: sense, active: [hub]}
    - {id: dispatch, active: [hub]}
    - {id: settle, active: []}
  renewable: [slot]
  cycle_renewable: [energy]
```

- rounds 仍计逻辑周期。引擎步 t 的周期编号为 t // max(1, len(phases))。无 phases 时每个周期一步。
- 用每席原有 budget 声明额度。例如 hub 有 energy 3、slot 2、battery 6。未声明的该轴额度为零。energy 跨同周期的全部阶段共享，只有进入下一周期才恢复至该席初始额度。slot 每步都有同一上限。battery 在全局累计消耗。
- 两个列表必须互斥。cycle_renewable 不允许重复或未知轴。优先使用具名硬预算。自定义 initial_budget、resolver 和 gain 不能与此模式组合。空列表和省略均保留 rc11 默认语义。
- 最后阶段的计划仍受旧余额限制。所有动作结算完成后，进入下一周期时旧余量失效，发放新额度，不结转、不预支。StepRecord.costs 记实际动作成本，StepRecord.budgets 记下一步起始干预前的提交余额。进入新周期的 clamp_budget 仍可进一步限额。未行动席及空阶段照常过界。终局没有下一个周期，保留实际余额。
- 只影响指定硬预算轴。不会重置账户存量、承诺、私有信息、动作收据或模型调用配额。已发出但未成交的动作仍付硬成本。delay、received.within 和承诺期限仍按引擎步计，跨周期继续有效。

## Lab 接入

按 World.observe(session, role).info.resource_names 配对 budget。当前席从 view.plans 或 PlanSpace.restore(view.space) 读取合法计划。点击仅用 extend 和 canonical，本地组装后一次提交。浏览器用 planMenu。跨步、换席及接管后重新读取当前授权视图。不要从全局时钟在 UI 手动补预算。快进用 Session.stream(auto=True) 逐步执行，等待下一次真实输入。

样例六步的步首 energy 为 3、2、0、3、2、1，slot 每步均为 2，battery 为 6、5、3、3、2、1。终局余量为 1、2、1。步 0 的 scan 在步 3 开始时写入 ready。步 1 可同时选择两个 poll 对象。其余动作族使用方式参见 rc11 能力交接修订 2，旧验收包仍锁 rc11，不能据此认定新能力已接入产品。

只有 world.schema.json 增加可选字段。PlayerView 和 replay Schema 未变。配置更改会改变规则哈希，应新开世界或重新生成轨迹，不能在原重放中补写字段。仅本地候选，未部署。
