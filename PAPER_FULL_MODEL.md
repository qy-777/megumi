# 对称固定策略多主体含噪交互理论（第 1～3 章重构封板稿）

---

## 第 1 章 对称实体抽象、系统公理与复杂度边界

### 1.1 对称交互实体（Peer Agents）系统抽象

彻底取消传统筛选模型中“主动决策主体 vs. 被动受测客体”的非对称二元割裂，将系统中所有参与者统一抽象为地位完全对等的**交互实体（Peer Agents）**，记实体集合为 $\mathcal{V} = \{1, 2, \dots, N\}$（$N \ge 2$；双边交互对应 $N=2$，即实体 $A$ 与实体 $B$）。在无量纲化基准下，锚定双边达成实质匹配的基准价值尺标为 $U_{\text{win}} = 100$。

系统内每一个交互实体 $i \in \mathcal{V}$ 均严格对称地拥有以下五元内禀属性组 $\Omega_i = \big(s_i, \; \eta_i, \; B_i, \; (\lambda_i, \alpha_i), \; \pi_i\big)$：
1. **真实隐状态 $s_i \in \mathcal{S}$**：表征实体 $i$ 客观具备的合作禀赋或底层价值类别（基准二元化取 $\mathcal{S} = \{s_0, s_1\}$，$s_i$ 仅实体 $i$ 自身确知，对其他实体 $j \neq i$ 为待推断隐变量）；
2. **外生有符号人噪 $\eta_i \in \mathbb{R}$**：表征实体 $i$ 在收发信号时的固有失真偏移常数（$\eta_i > 0$ 为增噪模糊个体，$\eta_i < 0$ 为主动降噪高清晰度个体）；
3. **有限预算上限 $B_i < \infty$**：实体 $i$ 在规划周期 $t = 1, \dots, T$ 内可支配的总资源预算上界（每步剩余预算记为 $B_t^{(i)}$）；
4. **个体风险-成本目标参数 $(\lambda_i, \alpha_i)$**：其中 $\lambda_i \ge 0$ 为实体 $i$ 的成本残值权重（$\lambda_i = 1$ 为大数期望评估，$\lambda_i = 0$ 为预算内成功率评估），$\alpha_i \in [0, 1]$ 为实体 $i$ 的翻车概率容忍红线；
5. **给定的固定策略函数 $\pi_i$**：将实体 $i$ 当前持有的自身信念向量 $P_t^{(i)}$、自身剩余预算 $B_t^{(i)}$、全局公开进度状态 $z_t$ 与时间步 $t$ 确定性（或按固定分布）映射为当步目标对象与离散动作的纯函数：
   $$\pi_i\big(P_t^{(i)}, \; B_t^{(i)}, \; z_t, \; t\big) \longrightarrow \big(j, \; a_t^{(i)}\big), \quad j \in \mathcal{V} \setminus \{i\}, \; a_t^{(i)} \in \mathcal{A}$$

---

### 1.2 系统四条对称基本公理

1. **公理 1（对称个体评价泛函公理）**：
   在给定的多主体固定策略组合 $\boldsymbol{\pi} = (\pi_1, \dots, \pi_N)$ 驱动下，任意实体 $i \in \mathcal{V}$ 在该策略组合下所实现的跨期目标评估值由统一的约束泛函度量：
   $$J_i(\boldsymbol{\pi}; \, \lambda_i) = P\big(\text{Success}_i \mid \boldsymbol{\pi}\big) \cdot U_{\text{win}}^{(i)} + \mathbb{E}\big[U_{\text{aux}, i}(\mathbf{s}, z_T) \mid \boldsymbol{\pi}\big] - \lambda_i \cdot \mathbb{E}\left[\sum_{t=1}^{T} C\big(a_t^{(i)}\big) \;\middle|\; \boldsymbol{\pi}\right]$$
   且受限于个体预算硬约束 $\sum_{t=1}^T C(a_t^{(i)}) \le B_i$ 与个体翻车机会约束 $P(\text{Ruin}_i \mid \boldsymbol{\pi}) \le \alpha_i$。

2. **公理 2（观测窗口内实体隐状态外生静态公理）**：
   全体实体的隐状态向量 $\mathbf{s} = (s_1, \dots, s_N) \in \mathcal{S}^N$ 在 $t=0$ 时刻由外生联合先验 $P_0(\mathbf{s})$ 抽样生成，并在整个交互时间窗口 $t \in \{1, \dots, T\}$ 内保持静态时不变（$\mathbf{s}_t \equiv \mathbf{s}_0$），不随交互过程中的信号往返而发生逆转。

3. **公理 3（双边独立预算核销公理）**：
   每当实体 $i$ 在第 $t$ 步执行行动 $a_t^{(i)} \in \mathcal{A}$，仅在实体 $i$ 自身的预算池中核销确定性客观成本 $C(a_t^{(i)}) \ge 0$，即 $B_{t+1}^{(i)} = B_t^{(i)} - C(a_t^{(i)})$。当实体输出终止行动 `STOP` 或其剩余预算不足以支付非零行动成本时，该实体的主动输出通道关闭。

4. **公理 4（外生人噪叠加与唯一成本穿透公理）**：
   任意双边通信失真由环境固有底噪 $\epsilon_{\text{base}}$ 与收发双方的个体有符号人噪 $(\eta_i, \eta_j)$ 共同叠加决定。任何实体均无法通过零成本主观微操压低信道失真；**降低定向传输有效噪声的唯一合法物理途径，是发起方支付客观行动成本 $C(a)$ 以换取信号穿透量 $\delta(C(a))$。**

---

### 1.3 理论边界锁死声明（固定策略动力学 vs. 博弈均衡求解）

为彻底阻断多主体无穷阶信念递归（“我猜你在猜我怎么猜你”）引发的计算不可解性，在此严格锁死本理论的数学求解边界：
1. **仅求解给定固定策略组合下的含噪动力学与收益映射**：本理论将各实体的策略函数组合 $\boldsymbol{\pi} = (\pi_1, \dots, \pi_N)$ 视为**外生给定的输入函数族**，严格求解在此固定策略组合驱动下的多步信念随机演化分布、预算耗散轨迹与各方期望净值映射 $\boldsymbol{\pi} \mapsto \big(J_1(\boldsymbol{\pi}), \dots, J_N(\boldsymbol{\pi})\big)$（在策略候选池 $\Pi_i$ 有限时，可通过固定对手策略 $\boldsymbol{\pi}_{-i}$ 在 $\Pi_i$ 内做网格扫描比较）。**本理论明确不涉及动态策略共同演化，亦不联立求解完美贝叶斯均衡（PBE）或纳什均衡不动点。**
2. **拓扑与非平稳禁区**：严格排除观测期内隐状态 $\mathbf{s}_t$ 的非平稳随机突变，以及交互实体间在公开进度状态 $z_t$ 之外的私下串谋结盟与对抗升级。

---

## 第 2 章 对称定向含噪信道与双向贝叶斯更新

### 2.1 离散动作集与可观测感知空间

所有实体共用有限离散动作与信号空间 $\mathcal{A}$（含零成本终止动作 `STOP`），每个动作 $a \in \mathcal{A}$ 由客观成本 $C(a) \ge 0$ 与单调非减的客观成本穿透函数 $\delta(C(a)) \ge 0$（满足 $\delta(0) = 0$）唯一标定。

当发起方实体 $i$（真实隐状态为 $s_i$）向接收方实体 $j$ 执行动作 $a_{i \to j} \in \mathcal{A} \setminus \{\text{STOP}\}$ 时，在理想无噪基准下，实体 $i$ 的隐状态与该动作共同决定一个基准输出分布向量 $\mathbf{e}(s_i, a_{i \to j}) \in \Delta(\mathcal{O})$，其中 $\mathcal{O} = \{0, 1, \dots, K_{\text{obs}}-1\}$ 为接收端的一维离散感知/观测信号空间（标准三桶构型为 `{0: 推进, 1: 模糊, 2: 拒绝}`，记接收方 $j$ 实际感知到的离散信号为 $\hat{a}_{i \to j} \in \mathcal{O}$）。

---

### 2.2 对称双边叠加有效噪声矩阵 $M_{\text{eff}}(i \to j, a)$

当实体 $i$ 向实体 $j$ 发起动作 $a$ 时，信号穿过由环境底噪、**发送方人噪 $\eta_i$**、**接收方人噪 $\eta_j$** 以及**发起动作的成本穿透项 $\delta(C(a))$** 共同决定的统一物理信道。定向有效噪声标量定义为：

$$\epsilon_{\text{eff}}(i \to j, \, a) = \text{clip}\Big( \epsilon_{\text{base}} + \eta_i + \eta_j - \delta\big(C(a)\big), \; \epsilon_{\min}, \; \epsilon_{\max} \Big)$$

其中 $0 \le \epsilon_{\min} < \epsilon_{\max} \le 1$。上式具备严格的**双边物理对称性**：
- 无论噪声源头是发送方表达含糊（$\eta_i > 0$）还是接收方识别粗糙（$\eta_j > 0$），二者在信道中对称可加地推高失真度；反之，任一方具备高透明度或高识别降噪能力（$\eta < 0$），均对称地为该双边通道贡献信噪比增益；
- 在同一对实体 $(i, j)$ 之间，$\eta_i + \eta_j \equiv \eta_j + \eta_i$，正反向通道的固有基底噪声完全一致，仅由当步发起方实际支付的动作成本穿透量 $\delta(C(a))$ 产生定向不对称穿透。

由有效噪声标量经无失真单位阵 $I$ 与归一化失真结构矩阵 $D$（各行和为 $1$）线性插值，生成定向有效噪声转移矩阵：

$$M_{\text{eff}}(i \to j, \, a) = \Big(1 - \epsilon_{\text{eff}}(i \to j, \, a)\Big) \cdot I + \epsilon_{\text{eff}}(i \to j, \, a) \cdot D$$

由此，真实隐状态为 $s_i$ 的实体 $i$ 向实体 $j$ 发起动作 $a$ 时，接收方 $j$ 观测到感知信号 $\hat{a}_{i \to j} \in \mathcal{O}$ 的定向似然函数为：

$$L_{i \to j}\big(\hat{a}_{i \to j} \;\big|\; s_i, \, a\big) = \Big[ \mathbf{e}(s_i, a) \cdot M_{\text{eff}}(i \to j, \, a) \Big]_{\hat{a}_{i \to j}}$$

---

### 2.3 对称双向贝叶斯信念更新

在交互进程中，实体 $j$ 维护关于实体 $i$ 隐状态的边缘主观信念 $P_t^{(j)}(s_i)$；完全对称地，实体 $i$ 维护关于实体 $j$ 隐状态的边缘主观信念 $P_t^{(i)}(s_j)$。

- **正向更新（$i \to j$）**：当实体 $i$ 向实体 $j$ 执行动作 $a_t^{(i)}$，实体 $j$ 接收到含噪观测 $\hat{a}_{i \to j, t} \in \mathcal{O}$ 后，实体 $j$ 对 $s_i$ 的后验信念更新为：
  $$P_{t+1}^{(j)}\big(s_i \;\big|\; \hat{a}_{i \to j, t}\big) = \frac{P_t^{(j)}(s_i) \cdot L_{i \to j}\big(\hat{a}_{i \to j, t} \mid s_i, \, a_t^{(i)}\big)}{\sum_{s' \in \mathcal{S}} P_t^{(j)}(s') \cdot L_{i \to j}\big(\hat{a}_{i \to j, t} \mid s', \, a_t^{(i)}\big)}$$
- **反向更新（$j \to i$）**：完全对称地，当实体 $j$ 向实体 $i$ 执行动作 $a_t^{(j)}$（同步或交替轮次），实体 $i$ 接收到穿过有效噪声 $\epsilon_{\text{eff}}(j \to i, a_t^{(j)}) = \text{clip}(\epsilon_{\text{base}} + \eta_j + \eta_i - \delta(C(a_t^{(j)})), \epsilon_{\min}, \epsilon_{\max})$ 的观测 $\hat{a}_{j \to i, t} \in \mathcal{O}$ 后，按完全相同的分式结构对称更新其自身持有的后验信念 $P_{t+1}^{(i)}(s_j \mid \hat{a}_{j \to i, t})$。

---

## 第 3 章 对称三定理体系与单边非对称退化推论

### 3.1 定理 1（$T = 1$）：单步对称静态双边支付矩阵退化定理

**定理 1**：考虑双边实体 $(A, B)$ 在单步规划周期（$T = 1$）下的对称交互。在给定初始先验 $(P_0^{(A)}, P_0^{(B)})$ 与固定单步策略对 $(\pi_A, \pi_B)$ 时，由于不存在 $t \ge 2$ 的后续策略分支，双方的后验信念更新映射 $(P_1^{(A)}, P_1^{(B)})$ 不介入任何后续行动决策。系统严格退化为静态双边策略支付映射：对任意候选单步动作对 $(a_A, a_B) \in \mathcal{A}_{\text{feas}}^A \times \mathcal{A}_{\text{feas}}^B$，双方的评估净值直接构成静态双边支付矩阵（Bimatrix Payoff Table）：

$$\big( J_A(a_A, a_B; \lambda_A), \; J_B(a_A, a_B; \lambda_B) \big)$$

其中 $J_i(a_A, a_B; \lambda_i) = P(\text{Success}_i \mid a_A, a_B, P_0) \, U_{\text{win}}^{(i)} - \lambda_i C(a_i)$（$i \in \{A, B\}$），其期望对双方隐状态先验分布 $P_0(s_A, s_B)$ 及单步有效噪声矩阵 $M_{\text{eff}}(A \to B, a_A), M_{\text{eff}}(B \to A, a_B)$ 仅做一次有限离散加权求和即可精确得出。$\square$

---

### 3.2 定理 2（$T > 1$）：双边耦合马尔可夫链定理与单边非对称退化推论

**定理 2（固定策略对下的双边耦合马尔可夫演化定理）**：
在 $T > 1$ 的双边多步交互系统中，给定双方各自锁定的固定策略函数 $(\pi_A, \pi_B)$ 及真实底层隐状态 $(s_A, s_B)$，定义五元系统增广联合状态向量：

$$\mathbf{X}_t = \Big( P_t^{(A)}, \; P_t^{(B)}, \; B_t^A, \; B_t^B, \; z_t \Big)$$

其中 $P_t^{(A)}$ 为 $A$ 对 $s_B$ 的信念，$P_t^{(B)}$ 为 $B$ 对 $s_A$ 的信念，$B_t^A, B_t^B$ 为双方剩余预算，$z_t$ 为双边公开里程碑状态。则在固定策略对 $(\pi_A, \pi_B)$ 驱动下：
1. 每步双方的发出动作 $a_t^A = \pi_A(P_t^{(A)}, B_t^A, z_t, t)$ 与 $a_t^B = \pi_B(P_t^{(B)}, B_t^B, z_t, t)$ 由当前状态 $\mathbf{X}_t$ 唯一确定；
2. 预算扣减、阶段演进 $z_{t+1}$ 与双向贝叶斯更新 $(P_{t+1}^{(A)}, P_{t+1}^{(B)})$ 仅依赖当步状态 $\mathbf{X}_t$ 及独立抽自 $M_{\text{eff}}(A \to B, a_t^A)$ 与 $M_{\text{eff}}(B \to A, a_t^B)$ 的当步离散观测 $(\hat{a}_{A \to B, t}, \hat{a}_{B \to A, t})$。

因此，$\{\mathbf{X}_t\}_{t=0}^T$ 严格构成一条**状态转移核完全确定、无历史路径纠缠的齐次耦合马尔可夫链**，双方的全周期期望收益 $(J_A(\pi_A, \pi_B), J_B(\pi_A, \pi_B))$、成功率与翻车率均由该有限步马尔可夫链的前向概率传播或蒙特卡洛抽样唯一确定。$\square$

#### 推论 2.1（单边非对称序贯筛选的精确退化定理）
令双边系统中的实体 $B$ 绑定如下**“无记忆被动策略” $\pi_B \equiv \pi_{\text{passive}}$**：
1. 实体 $B$ 自身零预算消耗（$C(a_t^B) \equiv 0, \; B_t^B \equiv B_0^B$），且不依赖亦不维护关于 $A$ 的主观信念 $P_t^{(B)}$；
2. 每当接收到 $A$ 发出的行动后，实体 $B$ 仅依据自身静态隐状态 $s_B$ 机械输出基准信号 $\mathbf{e}(s_B, a_t^A)$。

在此特殊策略绑定下，联合状态向量 $\mathbf{X}_t$ 中的冗余维度 $(P_t^{(B)}, B_t^B)$ 完全解耦脱落，系统状态严格坍缩为三元组 $(P_t^{(A)}, B_t^A, z_t)$（将 $B_t^A$ 并入阶段状态 $z_t$ 即为二元组 $(P_t^{(A)}, z_t)$）；有效信道噪声合并退化为 $\epsilon_{\text{eff}}(a_t^A) = \text{clip}(\epsilon_{\text{base}} + \eta_{\text{total}} - \delta(C(a_t^A)), \epsilon_{\min}, \epsilon_{\max})$（其中 $\eta_{\text{total}} = \eta_A + \eta_B$）。此时，若在固定 $\pi_B = \pi_{\text{passive}}$ 下单独对实体 $A$ 的策略空间 $\pi_A$ 求最大化 $\max_{\pi_A} J_A(\pi_A, \pi_{\text{passive}})$，定理 2 **100% 精确退化为经典单主体部分可观测马尔可夫序贯筛选模型（POMDP）**。即单边筛选仅为对称双边固定策略理论在 $\pi_B = \pi_{\text{passive}}$ 截面上的退化特例。$\square$

---

### 3.3 定理 3（$1 \to N$）：中心对称星型并行的 $O(N)$ 双边更新解耦定理

**定理 3**：考虑中心实体 $0$ 与 $N$ 个外部对称实体 $\{1, 2, \dots, N\}$ 组成的 $1 \to N$ 星型交互拓扑——其中外部实体之间互不发生直接通信，每个实体 $k \in \{0, 1, \dots, N\}$ 均各自运行给定的固定策略函数 $\pi_k$（中心实体 $0$ 维护对 $N$ 个实体的边缘信念向量 $\mathbf{P}_t^{(0)} = (P_t^{(0)}(s_1), \dots, P_t^{(0)}(s_N))$，每个外部实体 $i \in \{1, \dots, N\}$ 各自对称维护其对中心实体 $0$ 的信念 $P_t^{(i)}(s_0)$ 与自身预算 $B_t^{(i)}$）。

在各实体初始隐状态相互独立（或给定有限组级隐因子 $E_g$ 条件独立）的前提下：
1. 在任意时间步 $t$，对于中心实体 $0$ 与任一活跃交互实体 $i$ 之间发生的双边信号传输 $(0 \leftrightarrow i)$，其正向更新 $P_{t+1}^{(i)}(s_0 \mid \hat{a}_{0 \to i, t})$ 与反向更新 $P_{t+1}^{(0)}(s_i \mid \hat{a}_{i \to 0, t})$ 仅依赖局部通道参数 $(\eta_0 + \eta_i)$ 及该对实体的当步动作，与其余 $N-1$ 个外部实体 $\{j \neq i\}$ 的信念和信号完全条件独立；
2. 系统中需要追踪的全部信念变量总数仅为**中心实体的 $N$ 个边缘信念 + $N$ 个外部实体各自对中心的 $1$ 个反向信念 = $2N$ 个一维标量**（附加 $N+1$ 个标量剩余预算 $B_t^{(k)}$ 与全局进度 $z_t$）。

因此，即便扩展至全对称双向信念更新与双边固定策略并行交互，整个 $1 \to N$ 星型系统的单步状态存储与贝叶斯更新计算复杂度仍严格保持为线性级 **$O(N)$**，彻底消除了多主体联合状态空间的 $O(2^{N+1})$ 指数爆炸。$\square$


---


# 底层统一数据结构规范（JSON Schema）与四大鲁棒性可证伪基准案例集

---

## 第一部分：模板驱动的双层底层数据结构（JSON Schema，$U_{\text{win}} = 100$ 无量纲锚定）

每个内置模板或用户自定义导出文件均严格遵循以下顶层结构：强制隔离前台轻度旋钮 **`exposed_knobs`**、后台博弈结构 **`template_structure`** 与双轨策略池 **`policy_pool`**。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "CostNoiseScreeningScenarioTemplate",
  "type": "object",
  "required": ["id", "name", "subtitle", "objective_defaults", "exposed_knobs", "template_structure", "policy_pool"],
  "properties": {
    "id": { "type": "string" },
    "name": { "type": "string" },
    "subtitle": { "type": "string" },
    "objective_defaults": {
      "type": "object",
      "required": ["mode", "lambda", "alpha_ruin_limit", "secondary_metric"],
      "properties": {
        "mode": { "type": "string", "enum": ["ev", "win_rate", "safety"] },
        "lambda": { "type": "number", "minimum": 0, "description": "成本残值权重: 1.0=期望模式, 0.0=成功率模式" },
        "alpha_ruin_limit": { "type": "number", "minimum": 0, "maximum": 1, "description": "翻车率红线上界 alpha" },
        "secondary_metric": { "type": "string", "enum": ["ev", "win_rate"] }
      }
    },
    "exposed_knobs": {
      "type": "object",
      "required": ["knobs", "default_sweep_x", "default_sweep_y"],
      "properties": {
        "default_sweep_x": { "type": "string", "description": "默认1D/2D相图X轴绑定的 knob_key" },
        "default_sweep_y": { "type": "string", "description": "默认2D相图Y轴绑定的 knob_key" },
        "knobs": {
          "type": "array",
          "minItems": 3,
          "maxItems": 6,
          "items": {
            "type": "object",
            "required": ["key", "label", "bind_path", "min", "max", "step", "value"],
            "properties": {
              "key": { "type": "string" },
              "label": { "type": "string", "description": "前台中文直觉标签" },
              "unit": { "type": "string" },
              "bind_path": {
                "type": "string",
                "description": "绑定至 template_structure 的路径，如 'eps_base', 'budget_max', 'entities[0].prior_p0', 'entities[*].eta_human', 'actions.bold.cost', 'distortion_D_bias'"
              },
              "min": { "type": "number" },
              "max": { "type": "number" },
              "step": { "type": "number" },
              "value": { "type": "number" }
            }
          }
        }
      }
    },
    "template_structure": {
      "type": "object",
      "required": [
        "u_win_anchor",
        "horizon_T",
        "budget_max",
        "eps_base",
        "eps_bounds",
        "obs_buckets",
        "distortion_D",
        "entities",
        "actions",
        "utility_rules"
      ],
      "properties": {
        "u_win_anchor": { "type": "number", "const": 100 },
        "horizon_T": { "type": "integer", "minimum": 1 },
        "budget_max": { "type": "number", "minimum": 0, "description": "无量纲综合总预算 B_max (可选附带 multi_budgets 多维池)" },
        "multi_budgets": {
          "type": "object",
          "description": "多样化分类成本池上限与影子折算权重",
          "properties": {
            "enabled": { "type": "boolean" },
            "pools": {
              "type": "array",
              "items": {
                "type": "object",
                "required": ["key", "name", "limit", "shadow_weight"],
                "properties": {
                  "key": { "type": "string" },
                  "name": { "type": "string" },
                  "limit": { "type": "number" },
                  "shadow_weight": { "type": "number" }
                }
              }
            }
          }
        },
        "eps_base": { "type": "number", "minimum": 0, "maximum": 1 },
        "eps_bounds": {
          "type": "array",
          "items": { "type": "number" },
          "minItems": 2,
          "maxItems": 2,
          "default": [0.02, 0.95]
        },
        "obs_buckets": {
          "type": "array",
          "default": ["0: 推进 (Pos)", "1: 模糊 (Amb)", "2: 拒绝 (Neg)"]
        },
        "distortion_D": {
          "type": "array",
          "description": "3x3 行随机失真结构矩阵 D (行: 理想信号 0推进/1模糊/2拒绝 -> 列: 失真后观测桶)",
          "items": { "type": "array", "items": { "type": "number" } }
        },
        "groups": {
          "type": "array",
          "description": "可选小团体/派系共享先验定义 E_g",
          "items": {
            "type": "object",
            "required": ["group_id", "name", "shared_prior_good", "rivalry_penalty_z"],
            "properties": {
              "group_id": { "type": "string" },
              "name": { "type": "string" },
              "shared_prior_good": { "type": "number" },
              "rivalry_penalty_z": { "type": "number", "description": "向竞争派系重注后触发的排他溢出惩罚" }
            }
          }
        },
        "entities": {
          "type": "array",
          "minItems": 1,
          "items": {
            "type": "object",
            "required": ["id", "name", "prior_p0", "eta_human", "reward_u"],
            "properties": {
              "id": { "type": "string" },
              "name": { "type": "string" },
              "group_id": { "type": "string" },
              "prior_p0": { "type": "number", "minimum": 0, "maximum": 1 },
              "eta_human": { "type": "number", "minimum": -0.8, "maximum": 0.8 },
              "reward_u": { "type": "number", "description": "相对于 U_win=100 的实体价值 (如 100 或 75)" },
              "false_commit_loss": { "type": "number", "default": 0, "description": "对 s_0 实体执行最终锁定/重仓时的额外翻车回撤损失" }
            }
          }
        },
        "actions": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["id", "name", "kind", "cost", "delta_penetration"],
            "properties": {
              "id": { "type": "string" },
              "name": { "type": "string" },
              "kind": { "type": "string", "enum": ["probe", "commit", "stop"] },
              "cost": { "type": "number", "minimum": 0 },
              "pool_costs": { "type": "object", "additionalProperties": { "type": "number" } },
              "delta_penetration": { "type": "number", "minimum": 0, "maximum": 1, "description": "客观成本穿透量 delta(C(a))" },
              "Lock_requires_s1": { "type": "boolean", "default": true }
            }
          }
        },
        "utility_rules": {
          "type": "object",
          "required": ["max_winners", "ruin_net_threshold", "exclusivity_bonus"],
          "properties": {
            "max_winners": { "type": "integer", "minimum": 1, "default": 1 },
            "ruin_net_threshold": { "type": "number", "description": "判定发生翻车事件 Ruin 的净亏损阈值 (如净值 <= -35 或对 s_0 错误锁定重仓)" },
            "exclusivity_bonus": { "type": "number", "default": 0 },
            "spillover_penalty": { "type": "number", "default": 0 }
          }
        }
      }
    },
    "policy_pool": {
      "type": "array",
      "description": "统一编译为 policyFn(state, context) => { targetId, actionId } 的策略列表",
      "items": {
        "type": "object",
        "required": ["id", "name", "color", "enabled", "source_type"],
        "properties": {
          "id": { "type": "string" },
          "name": { "type": "string" },
          "color": { "type": "string" },
          "enabled": { "type": "boolean" },
          "source_type": { "type": "string", "enum": ["template", "rule_chain", "js_function"] },
          "template_key": {
            "type": "string",
            "enum": ["low_cost_tau", "direct_bold_commit", "low_eta_first", "fence_sit_then_pick", "blind_all_in"]
          },
          "params": { "type": "object", "description": "模板参数，如 { tau_belief: 0.45, max_fail: 1, t_switch: 2 }" },
          "rules": { "type": "array", "description": "Rule Builder 条件链" },
          "js_code": { "type": "string", "description": "自定义函数体: (state, context) => ({ targetId, actionId })" }
        }
      }
    }
  }
}
```

---

## 第二部分：四大核心鲁棒性压力测试与可证伪性基准案例集

以下 4 个基准案例均锚定 $U_{\text{win}} = 100$，观测空间固定为三桶 $\mathcal{O} = \{0:\text{推进}, \; 1:\text{模糊}, \; 2:\text{拒绝}\}$（无噪基准下，探测动作在 $s_1$ 下输出桶 `0`，在 $s_0$ 下输出桶 `2`）。

---

### 案例 1：失真方向极值测试（假阳性客套 vs. 假阴性冷淡）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：
  - **极值端 A（强假阳性 $b_{\text{dir}} \to +1$）**：高水分简历海选 / 商务应酬场（低价值 $s_0$ 极易输出正向/模糊信号混入桶 `0` 与桶 `1`）。
  - **极值端 B（强假阴性 $b_{\text{dir}} \to -1$）**：发掘低调内向的技术骨干 / 慢热型高价值合作对象（高价值 $s_1$ 极易输出平淡/冷淡信号滑入桶 `1` 与桶 `2`）。
- **冻结参数表（$N=1, \; T=4, \; \lambda=1$）**：

| 变量符号 | 冻结数值 / 参数化公式 | 说明 |
| :--- | :--- | :--- |
| $U_{\text{win}}, \; B_{\max}$ | $U_{\text{win}} = 100, \quad B_{\max} = 45$ | 单目标期望模式（$\lambda = 1, \, \alpha = 1.0$） |
| $P_0(s_1), \; \eta_{\text{human}}$ | $P_0(s_1) = 0.25, \quad \eta_{\text{human}} = 0.0$ | 固定基础匹配率 $25\%$，隔离个体人噪 |
| $\epsilon_{\text{base}}$ | $\epsilon_{\text{base}} = 0.45$（扫描轴范围 $[0.10, 0.75]$） | 中高环境底噪 |
| 候选动作集 $\mathcal{A}$ | `a_probe`: $C=4, \, \delta=0.05$（低成本试探）<br>`a_deep`: $C=12, \, \delta=0.35$（高成本穿透测试）<br>`a_lock`: $C=25$（最终重仓锁定，$s_1$ 获 $+100$，$s_0$ 获 $0$）<br>`STOP`: $C=0$ | 严格仅靠成本 $C$ 与穿透量 $\delta(C)$ 区分动作 |
| 失真方向参数 $b \in [-1, +1]$ | 记 $p_{\text{FP}} = \max(0, b), \; p_{\text{FN}} = \max(0, -b)$，构造参数化矩阵 $D(b)$：<br>• 行 `0`（真 $s_1$ 失真分布）：$[1 - 0.8 p_{\text{FN}} - 0.15, \; 0.15 + 0.3 p_{\text{FN}}, \; 0.5 p_{\text{FN}}]$<br>• 行 `2`（真 $s_0$ 失真分布）：$[0.55 p_{\text{FP}}, \; 0.20 + 0.35 p_{\text{FP}}, \; 0.80 - 0.90 p_{\text{FP}}]$ | $b = +1$ 为强假阳性客套矩阵；<br>$b = -1$ 为强假阴性冷淡矩阵 |
| 竞争策略池 | $\pi_{\text{strict}}$：严苛低容忍（试探遇非 `0` 即 `STOP`，需连续 $2$ 次 `0` 或单次高穿透 `0` 才 `a_lock`）<br>$\pi_{\text{penetrate}}$：前置高成本穿透（首步直接 `a_deep` 压低 $\epsilon_{\text{eff}}$ 消歧）<br>$\pi_{\text{tolerant}}$：高容忍复核（试探遇 `1/2` 不立刻退，允许容忍 $\tau=2$ 次模糊/冷淡继续低成本复核） | 测试不同容忍度与穿透力在 $D(b)$ 翻转下的领地迁移 |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = b \in [-1.0, +1.0]$（失真方向：左假阴性 $\leftrightarrow$ 右假阳性）；纵轴 $Y = \epsilon_{\text{base}} \in [0.10, 0.75]$（环境底噪强度）。
- **预期相图形态**：
  - **左上象限（强假阴性 $b < -0.3$ + 中高底噪）**：由**高容忍复核策略 $\pi_{\text{tolerant}}$** 统治（严苛策略在此因单次冷淡信号大量误杀 $s_1$）；
  - **右上象限（强假阳性 $b > +0.3$ + 中高底噪）**：高容忍策略因被 $s_0$ 假阳性诱导重仓而崩溃，领地清晰相变为**严苛双验策略 $\pi_{\text{strict}}$** 与**高成本穿透策略 $\pi_{\text{penetrate}}$**（右上极高噪角退化为 `STOP` 死区）；
  - **底部低噪带（$\epsilon_{\text{base}} < 0.15$）**：低成本试探一次即清，无需支付额外穿透费或复核费。

#### 3. 可证伪性检查单（Falsification Checklist）
1. **单调性证伪红线**：固定 $\epsilon_{\text{base}} = 0.50$，当 $b$ 从 $-1.0$ 单调增加至 $+1.0$ 时，最优策略的等效退出信念门槛 $\tau^*$（或重仓所需的正向证据数）必须**单调非减**；若出现“假阳性越强，最优策略反而越宽容”的反向倒挂或锯齿状无序震荡，直接判定 $M_{\text{eff}}$ 插值或贝叶斯更新传导失效。
2. **对称零点检查**：在 $b = 0$ 且 $\epsilon_{\text{eff}} \to 0$ 时，$\pi_{\text{strict}}$ 与 $\pi_{\text{tolerant}}$ 的期望收益差必须收敛至 $0$（误差 $< 0.5$）。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：在履历造假/客套成本极低的公开招聘或商务混场（强假阳性环境）中，存活率最高的筛选机构必然采用**前置高门槛硬成本测试（笔试/试单押金）或一票否决制**；若实证数据显示某强假阳性行业中“多次温和面谈给机会（高 $\tau$ 低穿透）”的机构长期净投资回报率显著高于“前置硬测试/严苛淘汰”机构，则本案例关于假阳性逼出高门槛/强穿透的推论被证伪。

---

### 案例 2：目标函数相变测试（大数期望局 vs. 一锤子买卖局）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：**VC 机构批量看早期项目 / 求职者秋招海投（$\lambda=1$，省下的预算可投下一家）** vs. **死磕唯一梦校申请 / 关键岗位唯一晋升答辩（$\lambda=0$，预算专款专用过期作废，叠加翻车率红线 $\alpha$）**。
- **冻结参数表（$N=1, \; T=3$，环境物理参数 100% 锁死不动）**：

| 变量符号 | 冻结数值 | 说明 |
| :--- | :--- | :--- |
| $U_{\text{win}}, \; B_{\max}$ | $U_{\text{win}} = 100, \quad B_{\max} = 50$ | 预算上限允许打满高成本组合 |
| $P_0(s_1), \; \epsilon_{\text{base}}, \; \eta$ | $P_0(s_1) = 0.28, \quad \epsilon_{\text{base}} = 0.45, \quad \eta = +0.05$ | 存在显著噪声但非绝望的中等偏低先验局 |
| 失真矩阵 $D$ | 均衡双向混叠矩阵（行 `0`: `[0.15, 0.55, 0.30]`；行 `2`: `[0.30, 0.55, 0.15]`） | 低成本动作极易产生误判 |
| 候选动作集 $\mathcal{A}$ | `a_cheap`: $C=4, \, \delta=0.0$（常规试探）<br>`a_heavy_prep`: $C=18, \, \delta=0.40$（高昂定制穿透探测）<br>`a_commit`: $C=25$（冲刺锁定：$s_1$ 成功获 $+100$；若对 $s_0$ 错误冲刺则触发声誉/资格重创记为 $1$ 次 `Ruin` 翻车事件！）<br>`STOP`: $C=0$（安全退出，无 `Ruin`） | 定义 `Ruin` 事件为“对真实状态为 $s_0$ 的对象错误执行了 `a_commit`（或累计净亏损 $\ge 38$）” |
| 待切换控制变量 | 成本权重 $\lambda \in [0, 1]$；翻车红线 $\alpha \in [0.05, 1.00]$ | **唯一允许变动的控制轴** |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = \lambda \in [0.0, 1.0]$（左端 `0` 一锤子成功率局 $\leftrightarrow$ 右端 `1` 大数期望局）；纵轴 $Y = \alpha \in [0.04, 0.50]$（最大允许翻车概率红线）。
- **预期相图形态**：
  - **右下区（$\lambda \to 1$, $\alpha > 0.20$ 大数期望自由区）**：由**低成本试探止损策略**统治（花 $18$ 做高成本穿透不划算，直接用 $C=4$ 试探，不好就退以节省成本残值）；
  - **左上激进区（$\lambda \to 0$, $\alpha > 0.25$ 宽松风控一锤子局）**：领地翻转为**打满预算的高成本穿透 + 积极冲刺策略**（因为成本不扣分 $\lambda=0$，烧掉 $18+25=43 \le 50$ 能把有效噪声从 $0.50$ 压到 $0.10$ 并最大化捕获 $s_1$ 的总成功率 $P(\text{Success})$）；
  - **底部严苛保底带（$\alpha < 0.08$ 极低翻车容忍带）**：无论 $\lambda$ 取 $0$ 还是 $1$，激进冲刺策略均因翻车率 $P(\text{Ruin}) > \alpha$ 被硬性切掉，相图底部出现一条水平的**高确定性保守确认策略或 `STOP` 保护带**。

#### 3. 可证伪性检查单（Falsification Checklist）
1. **$\lambda$ 翻转证伪红线**：在 $\alpha = 1.0$（无翻车约束）下，将 $\lambda$ 从 $1.0$ 切换至 $0.0$ 时，胜出策略的期望预算消耗量 $\mathbb{E}[\sum C]$ 与成功捕获率 $P(\text{Success})$ **必须严格上升（或非减且在中等先验区发生严格策略跃迁）**；若切换 $\lambda=1 \to 0$ 后最优策略完全不变或预算消耗反而下降，判定目标函数模块存在逻辑错误。
2. **$\alpha$ 截断证伪红线**：当 $\alpha$ 下调至低于某激进策略的固有翻车率（如 $P(\text{Ruin}) = 0.22$，调 $\alpha = 0.10$）时，该激进策略必须在 `0` 毫秒内从可行胜出池中被彻底剔除，不得出现任何软惩罚残留。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：面对完全相同的目标难度与信息不对称，拥有“跨期多样本复用预算”的主体（如流水线式风险基金）与“预算单次作废”的主体（如专项申报突击组）在单项目尽调投入强度上必呈现显著分叉；若实证观察到单次专项无残值预算主体在无风控红线限制下依然普遍保留大量未用预算而放弃高穿透行动，则该目标函数切换机制被反驳。

---

### 案例 3：$N > 1$ 预算竞争与“验证税”测试（高价值高人噪 vs. 中价值负人噪）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：**职场转岗 / 核心合作团队二选一**——实体 1 是“成事回报极高（$U^{(1)}=100$），但内部职责混乱、负责人极爱画饼释放模糊烟雾（高正人噪 $\eta^{(1)} = +0.30$）”的明星组；实体 2 是“成事回报中等（$U^{(2)}=75$），但信息高度透明、负责人有话直说主动降噪（负人噪 $\eta^{(2)} = -0.25$）”的务实组。决策者的总考察与试错预算 $B_{\max}$ 严格受限。
- **冻结参数表（$N=2, \; T=5, \; \lambda=1$）**：

| 变量符号 | 冻结数值 | 说明 |
| :--- | :--- | :--- |
| 实体 1（明星高噪组） | $P_0^{(1)} = 0.35, \quad U^{(1)} = 100, \quad \eta^{(1)} = +0.30$ | 表面静态期望 $0.35 \times 100 = 35.0$ **更高** |
| 实体 2（务实降噪组） | $P_0^{(2)} = 0.35, \quad U^{(2)} = 75, \quad \eta^{(2)} = -0.25$ | 表面静态期望 $0.35 \times 75 = 26.25$ **较低** |
| 环境底噪与名额约束 | $\epsilon_{\text{base}} = 0.35, \quad \text{max\_winners} = 1$（最终只能锁定入职/签约 $1$ 家） | 此时实体 1 试探有效噪声 $\epsilon_{\text{eff}}^{(1)} = 0.65$，实体 2 仅 $\epsilon_{\text{eff}}^{(2)} = 0.10$！ |
| 候选动作集 $\mathcal{A}$ | `a_probe`: $C=5, \, \delta=0.0$（单轮考察试探）<br>`a_audit`: $C=14, \, \delta=0.35$（深度背调穿透）<br>`a_join`: $C=20$（正式入局锁定：目标为 $s_1$ 兑现各自 $U^{(i)}$，为 $s_0$ 兑现 $0$ 并结束）<br>`STOP`: $C=0$ | 考察两家共享同一个总预算池 $B_{\max}$ |
| 竞争策略池 | $\pi_{\text{star\_first}}$：高回报优先（按静态名义期望 $P_0^{(i)} U^{(i)}$ 排序，优先将预算砸向实体 1 考察确认，确认失败还有余钱才看实体 2）<br>$\pi_{\text{low\_eta\_first}}$：低人噪优先（优先用 $1$ 轮低成本 `a_probe` 极速验明零迷雾的实体 2：若实体 2 为真直接锁定拿稳 $+75$；若实体 2 为假，仅花 $5$ 块钱即排除，把充裕剩余预算全留给实体 1！） | 压力测试定理 3 跨实体预算分配与“隐性验证税” |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = B_{\max} \in [25, 75]$（共享总预算紧缺度）；纵轴 $Y = \Delta \eta = \eta^{(1)} - \eta^{(2)} \in [0.0, 0.70]$（两实体的个体人噪差值，固定 $\eta^{(2)}=-0.25$ 扫描 $\eta^{(1)}$）。
- **预期相图形态**：
  - **底部低人噪差带（$\Delta \eta < 0.15$）**：名义价值高出 $25$ 点的实体 1 占优，$\pi_{\text{star\_first}}$ 统治；
  - **中高人噪差 + 紧/中预算核心区（$B_{\max} \in [25, 55], \; \Delta \eta > 0.30$）**：由于在实体 1 上分辨真伪需要多次复核或支付高昂 `a_audit`（这就是高人噪征收的**“隐性验证税”**，直接挤占了原本可用于备选方案的预算并推高误锁风险），**低人噪优先策略 $\pi_{\text{low\_eta\_first}}$ 大面积反超统治**！

#### 3. 可证伪性检查单（Falsification Checklist）
1. **验证税显著性证伪红线**：在紧预算区间 $B_{\max} = 35$（仅够 `1~3 次低成本试探 + 1 次入局锁定`）且人噪差 $\Delta \eta = 0.55$（$\eta^{(1)}=+0.30, \eta^{(2)}=-0.25$）下，若仿真算出“优先死磕明星组 $\pi_{\text{star\_first}}$”的期望净收益依然高于“先验透明务实组 $\pi_{\text{low\_eta\_first}}$”，则说明 $25$ 点的回报差足以碾压信息清晰度优势，“验证税导致次高价值透明对象占优”的假设在该现实参数尺度下**被直接证伪**！
2. **$O(N)$ 解耦一致性检查**：对实体 1 执行任意轮次 `a_probe`，独立先验下实体 2 的边缘信念 $p_t^{(2)}$ 必须精确保持 $0.350000$ 零漂移（浮点误差 $< 10^{-12}$）；一旦发生未授权交叉污染，判定定理 3 代码实现存在 Bug。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：在总尽调周期与经费受限的多标的并购或求职选择中，账面估值略低（约低 $15\%\sim 25\%$）但财务与权责高度透明的标的，其尽调转化率与买方事后净收益率应显著高于账面估值最高但治理结构黑箱的标的；若实证统计表明有限预算买方重仓黑箱高估值标的的平均净回报仍持续跑赢透明次优标的，则“验证税”推论不成立。

---

### 案例 4：零套利死区与极端退化测试（防模型幻觉与数学边界校准）

#### 1. 现实映射与核心变量冻结表
- **现实对应**：**极低先验的陌生盲打电销 / 高底噪纯匿名网聊筛选（$P_0 \to 0.02, \; \epsilon_{\text{base}} \to 0.65$）**。
- **冻结参数表（$N=1$，覆盖 $T=1 \sim 5$ 与极端参数角点）**：

| 变量符号 | 冻结数值 / 扫描区间 | 说明 |
| :--- | :--- | :--- |
| $U_{\text{win}}, \; B_{\max}, \; \lambda$ | $U_{\text{win}} = 100, \quad B_{\max} = 50, \quad \lambda = 1.0$ | 标准期望损益核算，不允许掩盖亏损 |
| 恶劣环境扫描域 | $P_0(s_1) \in [0.01, 0.30], \quad \epsilon_{\text{base}} \in [0.00, 0.90]$ | 覆盖极低先验与从零噪到全盲信道的全谱系 |
| 候选动作集 $\mathcal{A}$ | `a_probe`: $C=4, \, \delta=0.0$<br>`a_bold`: $C=12, \, \delta=0.35$<br>`a_commit`: $C=30$（$s_1$ 获 $+100$，$s_0$ 获 $0$）<br>`STOP`: $C=0$（不入局基准，恒得 $0.00$） | 任何非 `STOP` 策略必须与 `0.00` 硬碰硬比大小 |

#### 2. 相变扫描轴与预期相图形态
- **2D 相图坐标轴**：横轴 $X = P_0(s_1) \in [0.01, 0.30]$；纵轴 $Y = \epsilon_{\text{base}} \in [0.00, 0.90]$。
- **预期相图形态**：
  - **左侧及左上大片连续灰色死区（`STOP / 不入局` 唯一占优区）**：当 $P_0 < \frac{C_{\text{probe}}}{U_{\text{win}} - C_{\text{commit}}} \approx \frac{4}{70} \approx 5.7\%$ 时，即便在**零噪声（$\epsilon_{\text{base}} = 0$）**下也必须完全落入灰色死区！随着 $\epsilon_{\text{base}}$ 升高，灰色死区边界必须向右上方平滑扩张（在 $\epsilon_{\text{base}} = 0.65$ 时，死区吞没至 $P_0 \approx 12\%\sim 15\%$ 以上），绝不允许出现任何花哨策略在死区内“虚假胜出”。

#### 3. 可证伪性检查单（Falsification Checklist）
1. **防幻觉死区红线**：在 $(P_0 = 0.02, \; \epsilon_{\text{base}} = 0.65)$ 处，所有主动交互策略（试探、直球、重注、任意自定义 JS 函数策略）算出的期望净值 $\text{EV}$ **必须全部严格为负（$\le -2.0$）**，系统胜出判定器必须 100% 输出灰色 `STOP（直接放弃/不入局，EV = 0.00）`；若界面推荐了任何“相对亏得少一点”的主动动作，直接判定系统存在严重误导幻觉。
2. **零噪退化精确解析校验（$\epsilon_{\text{eff}} = 0$）**：令 $\epsilon_{\text{base}} = 0, \, \eta = 0, \, P_0 = 0.20, \, T = 2$。此时 `a_probe` 一步即可 $100\%$ 无误差揭晓底牌，理论精确期望必为 $\text{EV}^* = -4 + 0.20 \times (100 - 30) = -4 + 14 = \mathbf{+10.00}$。蒙特卡洛模拟（$N_{\text{mc}} \ge 20,000$）输出均值与 $+10.00$ 的偏差若超过 $\pm 0.35$，判定随机数或结算逻辑有误。
3. **$T=1$ 静态退化校验**：令 $T=1, \, P_0 = 0.20$。此时任何 `a_probe`（仅花成本不锁回报，$\text{EV}=-4$）与 `a_commit`（$\text{EV} = 0.20\times 100 - 30 = -10$）均劣于 `STOP`（$0$）；当调 $P_0 = 0.40, \, T=1$ 时，唯一胜出动作必须精确切换为 `a_commit`（$\text{EV} = +10.00$），且改变 $\epsilon_{\text{base}}$ 对 $T=1$ 直接锁定的 $\text{EV}$ 影响必须严格为 $0$（验证定理 1）。

#### 4. 外部现实检验标准
- **可被经验反驳的推论**：当某一获客或社交渠道的基础有效转化率 $P_0$ 跌破 $\frac{C_{\text{min\_probe}}}{U_{\text{win}} - C_{\text{fulfill}}}$ 物理下界（即单次最低触达筛选成本已超过潜在毛利乘以基础率）时，该渠道内任何优化话术或跟进流程的团队均无法实现正向净利，市场均衡必表现为该渠道被整体废弃（或退化为零人工成本的纯自动化群发，即把 $C_{\text{probe}} \to 0$）。
