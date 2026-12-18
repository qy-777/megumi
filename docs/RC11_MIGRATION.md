# MEGUMI 2.0.0rc11 本地候选

## Lab 接入

核对 SHA256SUMS 和 manifest.json。独立安装同目录 wheel，浏览器整体替换成配套 browser-sdk.zip 中的运行时、菜单脚本及契约。保留 rc9 手机基线。rc10 的表达契约见 RC10_MIGRATION.md。

运行 `python -I commitment_probe.py`。Pyodide 可载入该文件后执行 `await verify()`。预期物理指纹为 `18919d76e1e273993537a8849f5a6c80`。此例仅用公开 SDK，无模型调用。

在 runtime.systems.accounts 中声明同一资产的两个不同持有人账户，初值写入 runtime.initial_state。余额是否向席位展示继续由 visible_fields 控制。下面是 runtime.systems.commitments 的一项。

```json
{
  "loan1": {
    "request": "ask1", "accept": "yes1", "decline": "no1",
    "withdraw": "cancel1", "revoke": "stop1",
    "source": "cash_b", "target": "cash_a", "amount": 3,
    "wait": 1, "reply": 3, "term": 4,
    "pay": {"pay1": 1}, "claim": {"draw1": 1}
  }
}
```

- 每个键在一局中只能发起一次。绑定独立的真实动作，写明各自动作成本。目标账户持有人 A 独占 request、withdraw、claim，来源账户持有人 B 独占 accept、decline、revoke、pay。双方保留 idle。decline、withdraw、revoke 可省略。pay 与 claim 至少声明一类。省略 claim 则 A 不能自行支取。
- 金额用正整数最小单位，最多 2^53−1。用不同动作提供不同额度，作者应提供能覆盖尾款的选项。每人对同一实例每步最多做一次操作。不同实例可以组合，仍须满足原有向量预算、互斥和沙箱限制。跨实例组合需让预算容纳多个动作，客户端提交整组合法动作。
- 批量模板见 commitment_probe.py 的 add_request。它是可选的作者侧示例函数，按编号展开额外实例，使用独立请求信号。无需复制引擎或使用私有接口。

```python
import runpy
sample = runpy.run_path("commitment_probe.py")
doc = sample["document"]()
sample["add_request"](doc, 2, priority=2)
world, session = sample["start"](doc)
assert ["ask1", "ask2"] in world.observe(session, "a").plans
list(session.events({0:["ask1","ask2"], 1:["idle"], 2:["idle"]}))
assert ["yes1", "yes2"] in world.observe(session, "b").plans
```

## 信道与资格

请求信号须在发送者动作中唯一，必须存在 A 到 B 的有向边。仍由作者配置听众、群组、发现与披露。可用独立私有组限制收件人。只有 B 实际收到该事件的完整符号才得到登记和回复资格。零是内容，未发现和仅知接触均不产生资格。A 不能从等待状态推知是否送达。

仅请求方向要求无符号替换。例如世界 noise=[1,0,1] 时，将该边 noise 设为 [1,1,1]，含义为三层保真率均为 1。另检查矩阵、发送者失真及条件修饰。反向及其他边可保留噪声。同一方向共用信道，首版不支持在同一条边上为私聊另设替换噪声。

接受、拒绝、撤回、撤销与收付为双边登记操作。建议按示例省略它们的 signal，避免额外公告。如显式赋予信号，信号传播与登记结果独立。不要把操作同时注册成 speech_actions、social.requests、转移或交易授权。文字、私有估值和看到普通信号均不能操作登记簿。使用标准编译、完整记忆和 passthrough。以最终执行动作结算，模型降级遇到登记动作会拒绝整步。

## 时序、优先级与回执

时间按引擎步计，从 0 开始，含截止步。发送于 t 时，t+1 至 t+reply 可回复。wait 可省略，默认等于 reply。超过 wait 只改变提示，仍可在 reply 内回复。接受于 u 后，u+1 至 u+term 才能履约。授权不冻结存量。withdraw 在等待期优先于同轮回复，revoke 在履约期优先于同轮支取。已经成交的款项不回滚。到期、拒绝、撤回、撤销、付清后均不可重开。

每笔每步最多一次收付。双方同时发起时按 B 的 pay 金额，失败不再尝试 A 的 claim。现有 exchanges 先执行，随后按承诺 priority 降序、键名升序结算。共享期初可扣存量，同轮入账不能预支。单次付款全额成功或失败，失败不减少授权余量。实际动作的硬成本仍扣。

- `world.observe(session, role).info.commitments` 是实例键到记录的映射，未获授权时可为 None。Python 读取 `info.commitments["loan1"].status`，JSON 用同名属性。状态为 waiting、waiting_elapsed、accepted、partial、fulfilled、declined、withdrawn、revoked、expired。paid 是累计实付，remaining 是未付差额，关闭后仍可能非零。实际可用操作以合法菜单为准。
- `info.commitment_receipts` 是按时间累计的双边收付记录，可为 None。以 id 和 step 去重。sent 和 accepted 定位请求与授权。paid、claimed、failed 描述实际结果，amount 是本次实付，失败为 0。撤销优先时没有收付记录，读取 revoked 状态。不要从动作意图推断成交。
- V4 重放沿用原 Schema，已执行动作与事件重新构造登记簿。私有断点可续玩，分叉继承分叉点之前的登记。整局引擎记录和断点仅限可信宿主，切勿作为单席投影对外展示。校验和不承担身份认证。

首版每局至多声明 128 个实例，且受实际动作、信号、菜单和沙箱工作量限制。只处理一个资产的一笔有上限授权。还款需单独授权，跨局债务、动态无限实例、违约裁决与策略偏好均不自动生成。无声明时沿用原有物理路径。
