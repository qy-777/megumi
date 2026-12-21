# 受信宿主接入

本地候选 2.0.0rc24.dev4。适用于 Python 3.11+ 离散仿真及受信的 Pyodide 调试端。宿主提供世界、种子和每一步的选择。SDK 通过原有 Session、ExternalSeat、PlayerView 和回放逻辑执行。

## 从已有世界推进一步

```python
from megumi import HostSession, World, history_fingerprint

world = World.load("examples/minimal.yaml")
game = HostSession(world, seed=7)
view = game.observe("sender")
assert ["send"] in view["plans"]
game.advance(step=view["step"], plans={"sender": ["send"], "receiver": ["idle"]})
assert game.step == 1
```

组织世界可用以下方式取得同一个 World。保存输入的原始 JSON 以便复验。

```python
from megumi.organization import compile_structure

world, scenario, index = compile_structure(data["base"], data["structure"])
game = HostSession(world, seed=7)
```

- `observe(role)` 返回该席完整的 PlayerView 字典，可直接编码为 JSON。宿主在受信端绑定角色、校验权限并限制提交大小。播放器只能接收本席视图，`info.events` 是该席可见记录。不要下发原始会话事件、其他座位视图、世界、索引、种子、异常详情、指纹或回放。若世界必须保密，运行引擎的进程须受信。在玩家浏览器本地运行无法向其隐藏私有状态。
- 每次读取全部当前 `active` 席位的授权输入，按角色名各提交一条 `plans` 中的完整列表，保留顺序和重复次数。单项 `legal` 不能证明组合合法。禁止给非活动席位补输入。在解析请求时拒绝重复 JSON 键，合并输入前拒绝同席重复提交，SDK 收到的字典无法恢复已覆盖的键。由宿主区分对局并串行处理每局请求。
- `step` 是从 0 起的整数阶段序号，`finished` 表示终局。成功推进一步返回 None。过期、重复轮次、缺席、多余席位或非法计划会抛出 ValueError，预算和步数不变，可重新取视图并提交。在事件循环内用 `await game.advance_async(step=t, plans=orders)`。实际执行仍遵守世界声明的执行噪声等原生规则。
- 受信端可读 `game.fingerprint`。终局用 `wire = game.export()` 导出，并核对 `history_fingerprint(world.replay(wire)) == game.fingerprint`。历史指纹用于复现，不能替代工件校验或身份认证。
- 仅支持标准数据世界、原生可见性、显式枚举计划及完整批次。加载不受信数据前启用 MEGUMI_SANDBOX_MODE=1。宿主构造时检查原生世界规模和全局负载，默认最多 12 席，超出估算上限即拒绝，可能保守拒绝动态约束很强的案例。拒绝紧凑菜单、对话、外部解析器、引擎槽位覆盖、干预及目录清单 events 扩展。其他用法仍可在受信环境直接使用 World 与 Session。
- 无信号、无网络时可省略结构声明中的 routes 和 networks。信号仍须逐项声明路由及对应网络。
- 仅在本地受信 CPython 进程、数据也经过审核时，可显式使用 `HostSession(world, seed=7, trusted_local=True)`。该选项只放宽宿主的 12 席限制。图规模、通道、回合、计划搜索、事件及历史工作量等检查仍生效。不得从玩家输入中读取此选项。Pyodide 和启用 MEGUMI_SANDBOX_MODE=1 的环境仍执行沙箱上限，可能在编译阶段就拒绝大世界。
