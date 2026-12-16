# Visibility, Signal Distortion and Resource Constraints in Multiplayer Interaction

## Abstract

An unanswered proposal may have gone unnoticed. A third party may have noticed the contact without learning its content. Repeated attempts to clarify the proposal can exhaust the resources needed to fulfil it, and trust built over many rounds can collapse after a single adverse signal. Intuition about interpersonal skill offers little guidance in separating these mechanisms. A bilateral model with reliable delivery obscures the decisions of observers. We develop a dynamic game on finite directed networks that separates joint detection from distortion in expression, transmission and decoding. Each player may observe nothing, contact alone or decoded content. Private records guide choices under several resource constraints, with relationships ranging from brief encounters to binding commitments over the observation horizon. We characterize what final observations identify and give sufficient conditions for compressing histories while preserving the distribution of a specified outcome. Full-tree calculations provide a numerical check on a trajectory solver, which uses parallel GPU simulation at larger scales. Orthogonal designs and paired interventions distinguish changes in access, interpretation and strategic response. Applications to peer competition and hierarchical reporting show how the same computational framework can locate changes in collective behavior and measure what is lost when networks are simplified.

# 1 Introduction and related work

## 1.1 The ambiguity of silence

An initiator who has received no response can wait, explain the proposal again or approach someone else. A reminder can help when the recipient missed the proposal. If the recipient is already weighing a commitment, another inquiry consumes time on both sides. The same private record can therefore call for opposite decisions.

An observer who cannot read the proposal may infer a prospective agreement from the frequency of contact. A rival may then act earlier. A reminder changes both the recipient's opportunity to notice the proposal and the rival's timing. Knowing each person's probability of detection leaves open which people will notice the same event together.

Verification also changes the feasible actions available tomorrow. Public clarification can attract new observers and delay delivery. If trust takes several successful deliveries to restore but one failure can end cooperation, the order of errors matters even when their frequency is fixed. We ask how the joint distribution of outcomes changes when we vary who detects an action, how recipients understand it and how long they retain its record. Holding behavior fixed isolates propagation through existing rules. Solving again allows strategic adaptation.

## 1.2 A running example

In the MEGUMI prototype, the prospective partner $M$ attracts little attention and offers weak feedback.[^origin] Initiator $A$ has limited time and energy. Rival $R$ makes frequent public approaches. Observer $D$ can detect some contacts and intervene.

[^origin]: The name and the specification of $M$ draw on two traits of the fictional character Megumi Kato, low salience and weak feedback.

**Detection and feedback.** The probability that others notice $M$ is distinct from the probability that $M$ notices $A$. An unanswered proposal may reflect a missed approach, a missed reply or deliberate silence.

**Expression and interpretation.** An offer to take responsibility for a task may be expressed as a vague willingness to help. An intermediary may omit conditions. The recipient may read the result as a courtesy. Rewriting, shortening the route and asking for confirmation target different stages.

**Contact and content.** If $D$ reports an agreement after observing contact alone, $R$ may act on an inference attributed to $M$. Identical message records would conceal the distinction between the observer's conjecture and the recipient's commitment.

**Verification and delivery.** Time spent clarifying intent may delay performance. The delay itself becomes evidence about reliability. In the notation of Section 2, $p_{ij,t}$ concerns detection by $j$ of an action by $i$. The observation partition $\mathcal O_{it}$ distinguishes events observable to player $i$, while $\Phi_{it}$ determines which records remain available for decisions.

## 1.3 Related work

**Signaling and persuasion.** Spence (1973) relates informative signals to differences in signaling costs. Crawford and Sobel (1982) examine communication under divergent preferences. [Kamenica and Gentzkow (2011)](https://www.aeaweb.org/articles?id=10.1257%2Faer.101.6.2590) study commitment to information structures. [Blume, Board and Kawamura (2007)](https://www.econtheory.org/ojs/index.php/te/article/viewArticle/20070395) analyze noisy communication. Our comparison holds individual accuracy fixed while allowing a shared expression error and independent decoding errors to produce different joint observations.

**Attention and networks.** [Sims (2003)](https://www.sciencedirect.com/science/article/pii/S0304393203000291) studies information-processing constraints. [Bala and Goyal (1998)](https://academic.oup.com/restud/article-abstract/65/3/595/1565396) relate social learning to network structure. Deleting an edge to represent privacy also removes evidence of its use. Separate observation rules allow a direct comparison of hiding content and concealing contact.

**Extensive games.** [Zinkevich et al. (2007)](https://proceedings.neurips.cc/paper_files/paper/2007/hash/08d98638c6fcd194a4b1e6992063e944-Abstract.html) decompose counterfactual regret at information sets. [Lanctot et al. (2009)](https://proceedings.neurips.cc/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html) develop sampling methods for these updates. Joint detection, private interpretations and resource balances enlarge the history space. Compressing it can change the distinctions a player can make. Numerical error within a given game and distributional changes from replacing its information structure require separate tests.

## 1.4 Contributions

We specify joint detection, noisy directed communication, observation and settlement within one game. We separate identification of the channel from preservation of a target distribution under compression. We combine numerical replication with orthogonal designs, independent matrix replicates and paired out-of-sample tests. Finally, we use a common computational core for peer competition and hierarchical reporting, where the intermediary can decide what to forward.

[MODEL]

# 3 Equilibrium computation, identification and distribution-preserving reduction

## 3.1 Behavioral strategies and coarse correlated equilibrium

At each reachable information set $I_{it}=\Phi_{it}(H_t)$, behavior assigns probability only to actions feasible under opening resources. Nodes with the same decision key must induce the same distribution. Observable resource conditions affecting feasibility enter the key or the legal-action mask.

Write $\Pi_i$ for the admissible strategies of player $i$. The outcome vector $\mathbf J_i(\pi)$ retains the dimensions of interest. To assess deviations, fix preferences represented by terminal payoff $s_i(H_T)$ and write $V_i(\pi)=\mathbb E_\pi[s_i(H_T)]$. Different preferences can reverse the ranking of the same outcome vectors.

Let $\mu$ be a joint distribution over strategy profiles. A player may commit before observing the draw to another strategy $\tau_i$, which can still respond to subsequent private observations. Define

$$
e_i(\mu)=\sup_{\tau_i\in\Pi_i}\mathbb E_{\pi\sim\mu}
[V_i(\tau_i,\pi_{-i})-V_i(\pi)].
$$

If $e_i(\mu)\le\varepsilon$ for every player, $\mu$ is an $\varepsilon$-coarse correlated equilibrium. Conditioning a deviation on a recommendation would enlarge the deviation set. For profiles $\pi^r$ drawn with weights $w_r\ge0$ and $W=\sum_r w_r>0$, the empirical distribution satisfies

$$
e_i(\widehat\mu)=W^{-1}\sup_{\tau_i\in\Pi_i}
\sum_r w_r[V_i(\tau_i,\pi^r_{-i})-V_i(\pi^r)].
$$

This identity requires one complete deviation throughout the weighted comparison. Averaging behavior separately at each key need not preserve correlations across players or dates. A bound on local updates alone cannot certify this equilibrium criterion.

## 3.2 Full-tree and sampled calculations

### 3.2.1 Full support

The tree represents joint detection, conditional channels and shocks as chance events. Undetected actions yield the empty observation directly. A shared expression draw contributes its probability once. For information set $I$, counterfactual value $v_i^\pi(I,a)$ weights arrival by chance and the other players' reach, then evaluates continuation after forcing action $a$. The update uses

$$
g_i^\pi(I,a)=v_i^\pi(I,a)-\sum_b\pi_i(b\mid I)v_i^\pi(I,b).
$$

Tabular CFR+ alternates players and truncates negative cumulative regrets at zero. Positive regret determines probabilities over legal actions, with a uniform fallback. The average policy weights behavior by iteration and own reach.

An independent implementation aggregates terminal paths by information set and action. In the perfect-recall fixture with $N=T=K=3$, 1,093 nodes, 91 information sets and 729 terminals, both configurations ran for 200 iterations. Maximum absolute differences in policies and four-dimensional expected outcomes were each 0.0. Enumeration removes sampling variance in this comparison.

### 3.2.2 Paired deviations

Sample one player and date per trajectory. Keep the prefix, force each legal alternative and replay subsequent decisions using the same underlying random draws. A change in detection probability may cause the same draw to yield a different observation. For the paths $B_I$ selected at key $I$, the conditional estimate is

$$
\widehat g_i(I,a)=\frac{1}{|B_I|}\sum_{\ell\in B_I}
[s_i(H_T^a(\omega_\ell))-s_i(H_T(\omega_\ell))].
$$

Fix the current strategy and condition on a positive visit count. If paths are independent, selection does not anticipate continuation and both simulations implement their conditional laws, linearity of conditional expectation gives the expected one-decision gain under the selected visit distribution. Shared draws change covariance and can reduce variance. Shared keys mix players according to visit frequencies. These weights include own reach, which counterfactual reach excludes. The two estimands can differ when compressed histories merge distinct action sequences.

### 3.2.3 Discount and evaluation

With discount $\lambda$, the trajectory solver uses

$$
R_{r+1}^+(I,a)=\max\{0,\lambda R_r^+(I,a)+\widehat g_r(I,a)\}.
$$

Unvisited keys receive no new gain. The policy average uses visits and iteration weights. The GPU batches paths and alternative actions, then reduces by key. Independent evaluation streams yield componentwise means and Monte Carlo standard errors. Discount, visitation and compression all affect normalized positive regret. The complete deviations in Section 3.1 require a separate calculation.

## 3.3 Calibration and partial identification

If $d$ out of $n$ independently recorded actions are detected under comparable conditions, the empirical detection probability is $d/n$. Recording only detected actions loses the denominator. Marginal detection frequencies also lose joint occurrence unless observations are linked to the same underlying action.

At fixed history, action, shock and directed pair, the conditional content channel is

$$
C=M_{\mathrm{out}}M_{\mathrm{base}}M_{\mathrm{in}}.
$$

For any nonidentity stochastic $C$, the triples $(C,I,I)$, $(I,C,I)$ and $(I,I,C)$ agree on terminal observations. Replacing expression by the identity changes only the first product to the identity. A common observational law thus permits distinct intervention effects.

With unobserved shocks the detected sample identifies an average product conditional on detection. Correlated layers need not yield the product of their means. Estimating a particular layer requires intermediate labels or an intervention isolating it. Rows without input support remain unknown. Before calibration we check whether a parameter can affect an active path. Policy comparisons under drift use matched training and aggregation, including an independent zero-shift check.

## 3.4 Distribution-preserving reduction

Let $Z_t=g_t(H_t)$ and let $Y$ be the terminal target. Joint adverse events require a joint target.

**Proposition 1.** In a finite discrete model, fix each strategy profile under consideration. The law of $Y$ can be propagated using $Z_t$ alone if the reduced model shares the initial distribution of $Z_0$, any two reachable histories with the same retained record have identical conditional laws of $Z_{t+1}$, and $Y=f(Z_T)$ for some function $f$.

**Proof.** The second condition defines a unique transition kernel $Q_t$ at each reachable record. Total probability gives

$$
\Pr(Z_{t+1}=z')=\sum_z Q_t(z'\mid z)\Pr(Z_t=z).
$$

Induction from the common initial law gives equal distributions at each date. For every terminal event $B$, both models assign probability $\Pr(Z_T\in f^{-1}(B))$ to $Y\in B$. $\square$

Two histories with equal contact counts may differ in whether a misunderstanding was followed by verification. If that distinction affects withdrawal, counts alone fail the transition condition. For a fair binary variable $X$, the vectors $(X,X)$ and $(X,1-X)$ have identical marginals but probabilities $1/2$ and zero of simultaneous zeros. Even marginal distributional agreement can miss joint losses. Resolving a reduced game additionally requires attention to feasible policies and deviations.

For common bins, total variation is $\frac12\sum_b|P_b-\widetilde P_b|$ and relative entropy is $\sum_bP_b\log(P_b/\widetilde P_b)$. We report reference direction, smoothing and bins. Keeping key count and each error separate yields an empirical Pareto frontier of undominated representations. Zero observed discrepancy on finitely many paths does not establish the transition condition on every reachable history.

# 4 Peer competition and the distribution of outcomes

Three initiators compete for one recipient's response, with four peripheral actors. The eight players interact for eight periods using four content symbols. We follow initiator $A$'s selection share, resource balance, stability and distraction. Higher distraction represents greater diversion of attention. The symmetric and source-attribution models use different settlement rules, so comparisons are made within designs.

## 4.1 Computational audit

All 17 activation checks passed in the extended model. Normalized regret fell by 98.10% at the anchor. Matrix replicates measure environmental variation. The peer archive lacks the five-initialization comparison available for the hierarchy.

For a balanced design with $m$ corner rows and coded levels $x_{rj}\in\{-1,1\}$, the high-minus-low effect is

$$
\widehat\Delta_j=\frac{2}{m}\sum_{r=1}^m x_{rj}\bar y_r.
$$

Resolution IV separates main effects from two-factor interactions. Resolution V additionally separates pairs of two-factor interactions. The attribution design has 64 corner rows and four center rows. The cognition design has 16 resolution V rows. Each row has ten matrix replicates. Center rows assess curvature. Paths within a matrix estimate conditional outcomes.

A total sum of squares below $10^{-6}$ flags degeneracy. Absolute effects below $10^{-4}$ are negligible. The original analysis reports variance shares and confidence intervals. Extended analyses apply Benjamini–Hochberg adjustment separately to mean and tail families and use Lenth's pseudo-standard error as a sparse-effects check. Tier 1 requires practical relevance and conventional, adjusted and Lenth probabilities all below 0.01. Lower-tail CVaR averages the bottom tenth within each matrix before comparing matrices. This tail represents low distraction for the distraction measure.

## 4.2 Who gains from more information?

### 4.2.1 Shared improvements and relative position

Exchangeable selection shares summing to one have equal expectations of one third. A common intervention preserving exchangeability can change the dispersion of shares and the resources spent competing. In the symmetric design the mean was 0.333216. Raising end-to-end accuracy from 0.50 to 0.80 changed $A$'s share by −0.00042, with a 95% interval of [−0.00069, −0.00015]. Relaxing the common budget raised share by 0.00013 and remaining resources by 0.34925. The budget explained 0.94106 of the variance in remaining resources.

**Table 4-1. Relative position and changes in selection share**

[TABLE
|Factor|Low to high|Mean change|Bottom 10% change|
Prior favoring $A$|0.20 to 0.50
Visibility shift for $A$|−0.20 to +0.20
Source error probability|0 to 0.30
Content visibility|0 to 0.90
END]

Prior advantage and differential visibility passed the Tier 1 criteria for both mean and lower tail. Source error yielded a similar mean gain to prior advantage, but its tail effect failed the Lenth test.

### 4.2.2 How contact alone changes competition

A contact with an identifiable source earns a fixed credit even if content is inaccessible. A false alarm without a valid source has no corresponding account. Raising content visibility reduced contact-only records by 0.740786 and increased full observations by 0.724075. The mean share change failed the Lenth test ($p=0.15609$), while the lower tail fell by 0.084530.

**Table 4-2. Content access and attribution, 160 matrix records per cell**

[TABLE
|Content|Error probability|Contact only|Full content|Wrong source|Share|Bottom 10%|
END]

The wrong-source statistic counts misattributed full messages per candidate contact opportunity. With no content its numerator is necessarily zero. Contact labels still affect credit. In the first two rows the mean rises from 0.335908 to 0.464714 as the lower tail falls from 0.258140 to 0.241577.

When $A$ loses credit, either rival may receive it. When either rival loses credit, the recipient is $A$. Equal error probabilities thus leave two possible sources of inflow to $A$. This routing asymmetry explains why the mean benefit of source error can coexist with little protection in low-share outcomes.

## 4.3 Silence, memory and breakdown

### 4.3.1 Joint detection and interpretation

Holding the two detection probabilities at 0.55 and 0.625, the experiment moves joint detection between the Fréchet bounds. Maximum marginal error across 16 rows was zero. Share changed by −0.00020, with a 95% interval of [−0.00072, 0.00031]. Stability changed by +0.00008.

Encoding missing content as an adverse signal instead of neutral absence raised stability by 0.01713, with interval [0.01408, 0.02019], explaining 42.428% of its variance. Share changed by only +0.00001. An adverse interpretation changes subsequent choices, so its sign need not determine the sign of the terminal effect. The treatment covers all missing content. Its interaction with a confirmable observation window was −0.00156 for stability, with interval [−0.00461, 0.00150]. These data cannot isolate deliberate silence.

### 4.3.2 Whose memory matters?

Replacing one-period memory with cumulative statistics for the recipient reduced stability by 0.04780, with interval [−0.05024, −0.04535] and variance share 0.49527. Extending the initiator's memory increased stability by 0.00409 and distraction by 0.02237. The stability interaction was +0.00019 with an interval spanning zero.

Greater prior persistence reduces the response to new evidence. Raising it from 0.10 to 0.75 increased share by 0.056544, resources by 0.162728 and stability by 0.023233. The frequency of missing or lowest-level feedback changed by −0.003392 ($p=0.08448$). Persistence in beliefs and repeated weak feedback are empirically distinct.

### 4.3.3 The half-trigger boundary

For terminal stability $s$, threshold $c$ and adverse-to-favorable updating gain ratio $a$, the five-by-five grid measures $B(c,a)=\Pr(s<c\mid c,a)-1/2$. Moving the threshold changes both the penalty region and incentives to avoid it.

At $a=1$, raising $c$ from 0.705 to 0.740 raised trigger frequency from 0.364888 to 0.525511. Linear interpolation places the crossing at 0.73444. At $c=0.740$, increasing $a$ from 1 to 2 reduced frequency to 0.470313, with a crossing at 1.46217. Increasing $a$ from 3 to 4 raised frequency from 0.453508 to 0.465533. The two crossings locate a local boundary without establishing global monotonicity.

## 4.4 Resources, timing and exit

### 4.4.1 Resource abundance and substitutability

Raising the budget from 0.55 to 1.05 times the maximum-cost benchmark increased remaining resources by 0.34903 and reduced distraction by 0.08435. The budget's variance share for remaining resources was 0.96660. Separate time and energy constraints raised stability by 0.01774 [0.01462, 0.02085]. Share changed by −0.00040 [−0.00088, 0.00008]. A shortage of either resource rules out actions that a pooled budget might permit.

### 4.4.2 Does staggering improve coordination?

**Table 4-3. Event rates and outcome changes relative to simultaneous play**

[TABLE
|Timing|Collision|Mismatch|Δ share|Δ balance|Δ stability|Δ distraction|
Simultaneous
Recipient last
Staggered peers
END]

Mismatch counts disagreement between a strong signal and recipient participation. The first two regimes count two or more active core players making high investments. Staggered play additionally requires two designated initiators to take action 2. The lower collision count partly reflects a narrower definition. Staggering reduces mismatch slightly while using more resources and increasing distraction. Letting the recipient move last lowers collision but increases mismatch slightly.

### 4.4.3 Continued participation and absorbing exit

**Table 4-4. Timing of returns and the option to exit**

[TABLE
|Returns|Relationship|Contact|Share|Balance|Stability|Distraction|
Terminal|Bound
Terminal|Exit
Discounted flow|Bound
Discounted flow|Exit
END]

The flow regime changes the discount to 0.85 and the flow weight to 0.40 together. Share is measured at the terminal date. Exit reduces contact and distraction and preserves resources in both regimes. With terminal rewards, stability rises by 0.014413. With flow rewards, the gap is smaller. Ending low-trust paths changes exposure to future interactions. Higher stability need not mean a damaged relationship was repaired. Binding applies throughout the eight-period window.

## 4.5 What can be simplified?

### 4.5.1 Distributional cost of reduction

The full policy is projected onto reduced keys and evaluated without retraining. The grid uses 8, 16 and 24 for both population and duration. Each solve runs for 60 iterations with 1,024 training paths and 4,096 evaluation paths. Joint bins record the highest-share identity and four bins each for resources, stability and distraction.

**Table 4-5. Eight players and eight periods, full-to-reduced KL and median runtime**

[TABLE
|Representation|Share|Balance|Stability|Distraction|KL|Keys|ms|
Full
Remove peripheral paths
Pool peer statistics
Compress history
All reductions
END]

Pooling leaves all four means close but yields KL 14.769460. Equal shares receive the first maximizing index. Pooling can concentrate previously distinct identities in the same cell. Relative entropy is sensitive to this change of support and the $10^{-9}$ smoothing count. An identity-sensitive application should retain distinguishing records or represent ties explicitly.

Compression reduces the key space from 17,280 to 960 while increasing median runtime from 26.52 to 29.33 milliseconds. For key space and joint KL, the full and compressed models form the empirical frontier. For time and KL, the full model minimizes both in this comparison.

### 4.5.2 Deployment after miscalibration

A four-factor design varies missing detection denominators, intermediate labels, shock dependence and finite-sample matrix error. Each fitted policy is evaluated on 65,536 paths in the true environment. Here the difference is estimated-policy outcome minus reference outcome. Averaging over the other eight combinations, overestimating detection by 35% shifts the resource difference from −0.064982 to −0.068306 and distraction from +0.085018 to +0.089714. Stability changes from −0.084583 to −0.076736 and share from −0.000176 to −0.000540. Both groups include other errors. The contrast between groups measures the denominator effect.

### 4.5.3 Global drift and unilateral degradation

The anchor and independently retrained Oracle agree exactly in all four dimensions at zero shift. Training budgets, random streams and aggregation match. Paired evaluation fixes the anchor strategy while shifting all channels in 50 environments per band. Local absolute accuracy shifts are 0.005–0.02 and stress shifts are 0.03–0.08. For shifts $q_e$ and outcome changes $d_{ej}$, absolute slope is $\sum_e|d_{ej}|/\sum_e|q_e|$.

**Table 4-6. Global drift under a fixed policy**

[TABLE
|Outcome|Local slope|Stress slope|Stress r|Mean absolute change|2 × paired SE|
Share
Balance
Stability
Distraction
END]

Distraction has the largest absolute stress response. Its local correlation is −0.989279, consistent with the stress sign. The paired error measures path noise within the sampled environments. Stress retention of share averages 0.999789. Oracle minus fixed policy averages −0.000053 for share, +0.003627 for resources, +0.001619 for stability and +0.001811 for distraction.

Only the $A\to M$ channel changes in the unilateral probe. For ten shifts between −0.08 and −0.03, mean absolute elasticity is 0.109738. Share rises in all ten environments, by 0.003589 to 0.007935, averaging 0.006053. Accuracy measures agreement with input, whereas evaluation depends on the decoded symbol. A low-value input can be misread upward. Input frequencies, attribution and subsequent choices determine the net effect. Global Dirichlet drift and unilateral movement along a symmetric matrix family differ in direction as well as scope. Their gap cannot be assigned entirely to cancellation.

# 5 Hierarchical reporting on a different network

A supervisor can learn that a subordinate contacted a higher office without learning what was said. A senior decision maker may receive a complete report yet have to determine who filtered it and who deserves credit. Observing a contact now gives one party an opportunity to restrict another's future actions.

## 5.1 Reporting routes, private records and accountability

Two frontline officers $A_1,A_2$ report to supervisors $M_1,M_2$. Both routes reach executive $E$. Three auditors provide alternative channels and independent checks. The eight players share policy tables within four roles and use private records over 16 periods with four content symbols. The audit channel intersects the three ranks of the line hierarchy.

Each post faces a hazard with probability 0.30 per period. The regular route is $A_j\to M_j\to E$. A local hazard or lateral witness can make bypass available. Each link has its own detection probability and expression, transmission and decoding matrices. The supervisor may forward, recode or withhold a decoded report. A bypass travels through an audit post and can leave contact evidence with the supervisor.

The two applications share joint detection, channel sampling, information encoding, resource settlement and replay. The scenario specifies roles, active links, feasible actions and payoffs. An intermediary receives a message on one edge and decides what to send on another.

Executive credit depends on the format of the decoded report and its source label. Two codes qualify as valid. Missing reports receive a neutral evaluation at baseline. Executive participation determines how far evaluation departs from neutrality. The promotion index for $A_1$ divides cumulative attributed credit including its prior by the horizon plus one. It measures recorded merit. Verifying correspondence to hazards requires independent event records. Resources and terminal trust average over both frontline posts. Bypass and concealment rates use post-periods.

At the calibrated anchor, promotion was 0.577215, resources 0.411398, trust 0.682233, bypass 0.236830 and concealment 0.412812. All 29 wiring checks passed. Across five initializations, promotion had sample standard deviation 0.000129. The largest of the five standard deviations was 0.000903 for bypass. These runs characterize sensitivity near the tested starting points.

## 5.2 What supervisors learn from contact

### 5.2.1 Contact metadata and content

Opening a content channel to the executive and making bypass visible to a supervisor change different players' information. The full factorial crosses these changes with supervisory sanctions and the accountability coefficient. Each cell below averages over both remaining factors and contains 40 matrix records.

**Table 5-1. Contact and content visibility**

[TABLE
|Content|Bypass visibility|Contact only|Bypass|Concealment|Promotion|Bottom 10%|
END]

With content closed, increasing bypass visibility raises contact-only records from 0.108310 to 0.258682 while bypass falls from 0.235722 to 0.231929. Detection and false alarms both contribute to records. Actual bypass depends on feasibility and incentives. A count observed by supervisors cannot recover the underlying frequency.

Across the design, greater bypass visibility raises contact-only frequency by 0.084502 and reduces bypass by 0.006466. Stronger supervisory sanctions reduce bypass by 0.010411. All three effects meet Tier 1. The concealment change of −0.000512 under greater visibility does not. The clearest behavioral response concerns route choice.

### 5.2.2 A higher mean and a lower tail

With content closed, equal prior credit and neutral treatment of missing reports fix both mean and lower-tail promotion at 0.5. Opening content to 0.90 increases mean promotion by 0.062585 and lowers bottom-decile CVaR by 0.058380. Both pass Tier 1. Evaluation now varies with the symbols received. Distortion, rewriting and attribution allow some histories to fall below neutral credit. The comparison does not track the same people across ranks.

Content access reduces concealment by 0.133001, raises truthful reporting by 0.097591 and reduces bypass by 0.036483. Truthful reporting counts regular truthful reports and dual actions. Bypass is a separate category.

### 5.2.3 False alarms and independent checks

A supervisor can receive a contact signal even when no bypass occurred. A sanction then raises subsequent costs and, at high intensity, excludes dual action. An erroneous record changes what the officer can do.

In the 17-factor design, raising false-alarm probability from zero to 0.25 increased contact-only records by 0.201567 and the frequency of sanctions or missing feedback by 0.010075. Both passed Tier 1. Changes in bypass (+0.000997) and concealment (−0.000862) did not. The composite lock measure cannot identify penalties alone.

Increasing audit visibility from 0.20 to 0.80 reduced concealment by 0.185843 and increased truthful reporting by 0.155970. Bypass rose by 0.018624, trust fell by 0.014952 and penalty incidence rose by 0.131534. Audit witnesses can enable bypass while making concealment more likely to enter accountability records. Punishment counts alone would suggest worsening discipline even as concealment falls.

## 5.3 Does stronger accountability reverse the ordering of reports?

### 5.3.1 Severity and incidence

For terminal trust $b_j$, threshold $c$ and coefficient $\lambda$, the terminal loss is

$$
L_j=\lambda [\max\{0,c-b_j\}]^2.
$$

Incidence averages the indicator $b_j<c$ over posts and paths. Executive accountability uses trust formed from reports received by the executive. A frontline officer can enter the penalty region before the executive sees the risk.

Section 4 varied the threshold. Here it remains at 0.667499. For given trust, increasing the coefficient leaves the indicator unchanged. Any change in incidence must pass through behavior and trust. Raising the coefficient from 0.15 to 1.20 reduced concealment by 0.022177, increased truthful reporting by 0.016488 and reduced penalty incidence by 0.071809. All three pass Tier 1. Higher severity and greater audit visibility both reduce concealment, with opposite effects on incidence.

### 5.3.2 Testing for a boundary

At bypass visibility $v$, define $D(\lambda,v)$ as the frequency of truthful or dual reporting minus the frequency of concealment. Opposite signs at adjacent grid points would permit interpolation of an equal-frequency boundary. Crossing one half in penalty incidence is a separate criterion.

**Table 5-2. Reporting frequency difference by penalty coefficient and bypass visibility**

[TABLE
|Coefficient / visibility|0.1500|0.3375|0.5250|0.7125|0.9000|
END]

Concealment is more frequent at all 25 points. The smallest gap, 0.050623, occurs at coefficient 0.9375 and visibility 0.90. Raising the coefficient to 1.20 at that visibility widens the gap to 0.101812 while incidence falls from 0.444016 to 0.378102. Fewer posts incur a penalty even as concealment becomes more common relative to truthful reporting.

Incidence ranges from 0.378102 to 0.465089. Neither criterion changes sign on an adjacent pair. The grid supports no interpolated transition line. Moving a threshold and changing the curvature of losses beyond it affect different incentives.

### 5.3.3 Binding and absorbing exit

Beginning at the end of period three, trust below 0.42 can restrict subsequent choices to inactivity when exit is enabled. Exit occupancy measures post-periods already spent in that state. Early withdrawals contribute more observations.

**Table 5-3. Binding and exit under two timing conventions**

[TABLE
|Returns|Relationship|Exit occupancy|Penalty rate|Balance|Bypass|Concealment|
Terminal|Bound
Terminal|Exit
Discounted flow|Bound
Discounted flow|Exit
END]

The flow regime uses discount 0.85 and flow weight 0.40. Exit preserves resources and reduces bypass and concealment in both regimes. Exit occupancy stays below 0.5% of post-periods, while terminal penalty incidence is around 40%. These measures use different trust regions and time units. An officer may remain active throughout and incur a terminal loss.

## 5.4 Can a composite channel replace a supervisor?

### 5.4.1 Timing and strategic response

With simultaneous decisions the supervisor relays an earlier report. Moving from frontline to supervisor to executive within the period allows an immediate response to new content.

**Table 5-4. Hierarchical sequence minus simultaneous decisions**

[TABLE
|Setting|Δ promotion|Δ balance|Δ trust|Δ bypass|Mismatch, simultaneous|Mismatch, sequential|
Baseline
Joint stress
END]

Mismatch measures disagreement between receipt of the highest signal and an intensive executive response. Joint stress sets crowding, sanctions and budget scale to 0.60, 0.70 and 0.50. Sequential decisions reduce mismatch and bypass in both settings. Promotion rises while resources and trust decline.

Replacing a supervisor's fixed observation rule with adaptive choice reduces promotion by 0.037648, increases bypass by 0.059557, raises trust by 0.009276 and lowers penalty incidence by 0.057237. All four pass Tier 1. Other players change their routing when the intermediary changes how it responds. Average transmission accuracy alone misses this adaptation.

### 5.4.2 Distributional consequences of folding the network

Given successful delivery and unchanged forwarding, the two content kernels compose as

$$
C_{A_jE}^{\mathrm{fold}}=C_{A_jM_j}C_{M_jE}.
$$

The intervention places the product on the first link, makes the second an identity and forwards current decoded content without independent managerial choice. This removes strategic screening and the original delay together. Equality of matrix products cannot establish the transition condition of Proposition 1.

Under the fixed anchor policy, promotion, resources, trust and bypass each use four equal bins over $[0,1]$. Each joint cell receives a pseudocount of 0.5. KL runs from the full distribution to the reduced distribution. Outcome differences are reduced minus full. Speedup divides full by reduced simulation time.

**Table 5-5. Structural reductions for eight players and sixteen periods**

[TABLE
|Reduction|Δ promotion|Δ balance|Δ trust|Δ bypass|KL|TV distance|Speedup|
Remove audit
Fold supervisors
Compress history
END]

Folding changes every mean by less than 0.003. Total variation of 0.055414 implies a maximum probability difference of about 5.54 percentage points over events formed from the smoothed bins. Removing audit better preserves mean promotion but yields total variation of 0.208697. The ranking reverses when the target changes from mean promotion to joint risk.

Across populations of 8, 16 and 32 and horizons of 16 and 24, folding yields total variation between 0.029070 and 0.055414 and KL between 0.004413 and 0.012145. Scaling replicates independent eight-person units sharing strategy tables. Later dates reuse the period-16 policy. The strategy comparison isolates responsiveness. The folding experiment measures the combined cost of removing choice and changing delay.

## 5.5 Executive blind spots and calibration

### 5.5.1 Missing reports

A missing report may reflect no hazard, deliberate silence or a failure to relay a report. In the joint detection design, adverse silence coding reduces promotion by 0.133524 and trust by 0.066650, raises penalty incidence by 0.326926, reduces concealment by 0.034114 and raises truthful reporting by 0.020554. All five meet Tier 1. The intervention changes missing-content coding in confirmable windows and executive treatment of failed delivery. Penalties can therefore reflect transmission failure as well as withholding.

### 5.5.2 Deploying a strategy trained on a misspecified channel

We cross missing denominators, layer misspecification, omitted shock persistence and finite-sample error in 16 combinations with ten matrices each. Both policies are evaluated in the true environment. Here the difference is

$$
L_k=J_k^{\mathrm{true}}(\pi_{\mathrm{true}})-J_k^{\mathrm{true}}(\pi_{\mathrm{est}}).
$$

A positive difference implies lower promotion for the estimated policy on the promotion dimension and less concealment on the concealment dimension. The layer treatment changes allocation to (0.70, 0.15, 0.15) and directional skew to 0.25 together. The treatment increases the promotion difference by 0.010703, reduces the resource difference by 0.016557 and increases the concealment difference by 0.017337. All three pass Tier 1.

Overestimating frontline detection by 35% shifts the resource difference by −0.018018, which passes Tier 1. The promotion difference changes by +0.000721 and fails that criterion. Calibration on credited merit alone can miss a denominator error. Records of attempted reports are needed to recover the fraction entering the supervisor's observations.

### 5.5.3 Global drift and local degradation

Both report lines can receive credit for valid reports at the same time. The fixed-sum constraint of peer competition is absent. Independent retraining at zero shift matches promotion, balance, trust and bypass exactly. Across 50 environments per band, local and stress absolute slopes for promotion are 0.262885 and 0.260238, with correlations 0.996909 and 0.997143. Stress mean absolute response is 0.014161 against twice the paired standard error of 0.0000533.

The unilateral probe degrades the four edges of the regular and bypass routes for $A_1$ alone. Its denominator averages the accuracy change on those edges. Promotion falls in all ten environments by 0.008019 to 0.017084. Mean absolute elasticity is 0.239112, slightly below the global stress slope. Peer selection share rose under unilateral degradation. The two settings differ in both active routes and evaluation rules.

One report can provide evidence to an executive, reveal a bypass to a supervisor and allow an auditor to check conduct. These consequences require different information. Contact alone may restrict the officer's next action while the executive still awards neutral credit. Separate records of contact, content and attribution locate the party who obtained information, the party who changed feasibility and the party who bore the loss.

# 6 Conclusion

Communication can change incentives before content reaches its recipient. The framework follows these changes through joint detection, three stages of distortion, private records and constrained action. A common improvement in communication can leave expected competitive shares almost unchanged while raising credited performance on several reporting lines simultaneously. Interpreting an intervention requires specifying the affected links, the players who can act on new observations and the settlement rule.

The same distinctions determine what can be reduced. A model that preserves average outcomes may lose identities and joint losses. Proposition 1 places the relevant test on conditional transitions at reachable histories. The simulations compare distributional error and computational savings for finite samples. Recording attempted contacts, joint detection and intermediate revisions would allow separate empirical tests of mechanisms that agree on final observations.

## Technical appendix and replication index

- [Engine and solvers](../ENGINE.md) · [Design and statistical protocol](../EXPERIMENT_TEMPLATE.md)
- [Factor activation](../results/megumi_n8_t8/factor_wiring_check.json) · [Orthogonality and ANOVA](../results/megumi_n8_t8/suite_a_anova.md) · [Full support](../results/megumi_n8_t8/crosscheck_details.json)
- [Section 4 data notes](../paper/section4_zh_review.md) · [Section 5 data notes](../paper/section5_zh_review.md) · [Tier 1 and audit report](../results/MORNING_AUDIT_SUMMARY.md)
- SHA-256 manifests for the [benchmark](../results/megumi_n8_t8/audit_manifest.json), [extension](../results/megumi_n8_t8_ext/audit_manifest.json) and [hierarchy](../results/bureaucracy_n8_t16/audit_manifest.json).
