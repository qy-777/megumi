# MEGUMI: Visibility, Signal Distortion and Resource Constraints in Multiplayer Interaction

## Abstract

A message goes unanswered. Meanwhile, a bystander learns that the two parties have been in touch and intervenes before the recipient replies. Traditional bilateral models struggle to explain such everyday frictions in cooperation and competition.

We introduce MEGUMI, a framework for simulating dynamic games on any finite directed network. It tracks who notices an action at the same time, who learns of a contact without knowing its content, how meaning changes during expression, transmission and decoding, and how each action draws on limited resources such as time and effort. Players need neither share an objective nor strictly maximize payoffs. Their choices may reflect bounded rationality, habits or commitments. The same computational core supports interactions ranging from a fixed number of rounds to nearly permanent ties, both in competition among peers and in organizations with several levels of authority.

We establish which features of distortion can be inferred from final outcomes alone and give sufficient conditions for simplifying histories while preserving the distribution of outcomes of interest. We first check the computation against exact results for small games that can be enumerated in full. We then simulate larger networks in parallel on GPUs, using orthogonal experiments and out-of-sample perturbations to make the attribution of effects to mechanisms reproducible. Across settings, greater disclosure often improves average performance yet can worsen outcomes in the bottom decile. The same deterioration in communication can even move payoffs in opposite directions in peer competition and hierarchical reporting.

# 1 Introduction and related work

## 1.1 Four frictions in the MEGUMI prototype

Several people seek the approval of the same person. This person tends to go unnoticed and rarely gives a clear response to overtures. We call this pattern of interaction around a pivotal but inconspicuous person who offers little feedback the MEGUMI prototype.[^origin] One contender has already invested considerable time in the opportunity, while rivals continue to make frequent appearances. Bystanders see only that the two have been in touch, yet word spreads that the choice has already been made. While the contender waits for an answer, a rival hears the rumor and acts first.

[^origin]: The name MEGUMI and the recipient's design draw on two traits of the fictional character Megumi Kato, low salience and weak feedback.

**Detection and response.** Someone who attracts little attention may still notice others. The initiator's approach may have gone unnoticed, or the initiator may have missed a quiet reply.

**Expression and interpretation.** An offer to take responsibility for a task becomes “I can help.” An intermediary omits the schedule. The recipient hears a courtesy. Rephrasing, shortening the route and asking for confirmation target different stages.

**Contact and attribution.** An observer infers agreement from a meeting. A rival mistakes that inference for the recipient's promise. The meeting was real, but the promise may never have been made.

**Verification and delivery.** Another meeting clarifies the commitment but delays delivery. The delay itself becomes evidence of reliability.

Some participants want the position, others value trust, and still others act from habit or keep a promise. The framework accommodates different objectives, bounded judgment and behavior that does not maximize payoffs. All participants face the same rules of information transmission and resource settlement.

Section 2 separates the stages of an encounter. Section 3 explains how to compare strategies and test reductions. Section 4 examines peer competition in MEGUMI. Section 5 applies the same computational core to hierarchical reporting. Section 6 discusses what the comparisons establish, their limits and future tests.

## 1.2 Related work

**Strategic communication, signaling and noisy channels.** Information economics offers complementary accounts of the incentives and constraints that shape communication. Spence explains how differences in the cost of an action make signaling possible \cite{spence}. Crawford and Sobel show how divergent interests limit the precision of cheap talk \cite{crawford}. Kamenica and Gentzkow study how a sender can persuade by designing the information structure in advance \cite{persuasion}. Shannon laid the probabilistic foundations for modeling channel distortion \cite{shannon}, and Blume and colleagues show that noise in strategic communication can alter equilibrium welfare under certain conditions \cite{blume}. Much of this work studies noise on one side of an exchange or takes its joint distribution as given. The distinction between a single ambiguous utterance heard by many and independent errors of interpretation has received less attention. We assign separate conditional transition matrices to expression by the sender, transmission through the environment and decoding by each recipient. This lets us compare the joint distributions of observations that the two sources of error generate.

**Information acquisition, learning over time and judgment noise.** Nelson distinguishes search goods, whose quality can be assessed before purchase, from experience goods \cite{nelson}. Jovanovic models how workers and firms learn about match quality as employment continues \cite{jovanovic}. Together these accounts highlight the time required to acquire information and the role of continued interaction. Individuals differ systematically in their ability to express and interpret emotions \cite{emotion}, and even the same person’s judgments can vary substantially across situations \cite{noise}. Quantal response equilibrium (QRE) models departures from full rationality through probabilistic choice \cite{qre}. We distinguish randomness in choice from distortion in observation by placing action selection, the three stages of signal distortion and resource accounting at distinct points in each round. We can thus trace which actions become infeasible later because verification has consumed scarce resources.

**Limited attention, network learning and private monitoring.** Sims relates the effects of rational inattention on decisions to limits on information processing \cite{sims}. Bala and Goyal study how network structure shapes learning from neighbors’ experience \cite{bala}. In repeated games, even small differences in private signals can reshape equilibrium expectations when monitoring is almost public \cite{mailath,sugaya}. Network models often represent confidentiality by removing a link, which also erases evidence that contact occurred. We hold the directed network fixed and distinguish the visibility of contact from the visibility of content. Observers can therefore receive metadata about an exchange without learning what was said. This distinction lets us compare institutions that conceal the message with those that conceal the contact itself.

**Information transmission and strategic distortion in hierarchies.** Research on the division of knowledge \cite{garicano}, delegation of authority \cite{dessein} and coordination across divisions \cite{alonso} sheds light on how information is lost as reports move up an organization. Prendergast shows why subordinates may have incentives to tailor reports to their superiors’ expectations \cite{prendergast}. Many analytical models represent middle managers as one-way filters or assign them fixed reporting rules. In our directed game, each manager can forward, revise or hold a report. A separate audit channel allows frontline staff to bypass their supervisors. We examine how strategic screening by managers induces such bypasses and whether collapsing the middle tier changes the joint distribution of terminal outcomes.

**Solving games of imperfect information and reducing models.** Partially observable stochastic games (POSGs) provide a common formalism for private information and the timing of interactions among multiple players \cite{kovarik}. Counterfactual regret minimization (CFR) \cite{cfr}, its Monte Carlo sampling variant (MCCFR) \cite{mc} and the improved CFR+ algorithm \cite{plus} are widely used to solve large games of imperfect information. As networks grow, compressing histories and merging states become unavoidable. Numerical errors in the solver can then be difficult to distinguish from changes in outcome distributions caused by merging information sets. We quantify the two separately by checking small games against exact full-tree calculations and testing whether reductions preserve distributions in large games.

## 1.3 Contributions

1. **A common model.** Detection, interpretation, responses and expenditure share one timeline.
2. **Identification and reduction.** We ask what a final response identifies and which records preserve a target distribution.
3. **Auditable comparisons.** We check activation, reproduce the baseline under independent zero-shift retraining and compare each outcome in new environments.
4. **Institutional comparisons.** We trace how disclosure, contact evidence and intermediary choices affect means and adverse outcomes.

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

Identification asks whether different parameters imply the same observable distribution \cite{rothenberg}.

If $d$ out of $n$ independently recorded actions are detected under comparable conditions, the empirical detection probability is $d/n$. Recording only detected actions loses the denominator. Marginal detection frequencies also lose joint occurrence unless observations are linked to the same underlying action.

At fixed history, action, shock and directed pair, the conditional content channel is

$$
C=M_{\mathrm{out}}M_{\mathrm{base}}M_{\mathrm{in}}.
$$

For any nonidentity stochastic $C$, the triples $(C,I,I)$, $(I,C,I)$ and $(I,I,C)$ agree on terminal observations. Replacing expression by the identity changes only the first product to the identity. A common observational law thus permits distinct intervention effects.

With unobserved shocks the detected sample identifies an average product conditional on detection. Correlated layers need not yield the product of their means. Estimating a particular layer requires intermediate labels or an intervention isolating it. Rows without input support remain unknown. Before calibration we check whether a parameter can affect an active path. Policy comparisons under drift use matched training and aggregation, including an independent zero-shift check.

## 3.4 Distribution-preserving reduction

State equivalence asks which transitions survive aggregation \cite{givan}. We specify the terminal target to be retained.

Let $Z_t=g_t(H_t)$ and let $Y$ be the terminal target. Joint adverse events require a joint target.

**Proposition 1.** In a finite discrete model, fix each strategy profile under consideration. The law of $Y$ can be propagated using $Z_t$ alone if the reduced model shares the initial distribution of $Z_0$, any two reachable histories with the same retained record have identical conditional laws of $Z_{t+1}$, and $Y=f(Z_T)$ for some function $f$.

**Proof.** The second condition defines a unique transition kernel $Q_t$ at each reachable record. Total probability gives

$$
\Pr(Z_{t+1}=z')=\sum_z Q_t(z'\mid z)\Pr(Z_t=z).
$$

Induction from the common initial law gives equal distributions at each date. For every terminal event $B$, both models assign probability $\Pr(Z_T\in f^{-1}(B))$ to $Y\in B$. $\square$

Two histories with equal contact counts may differ in whether a misunderstanding was followed by verification. If that distinction affects withdrawal, counts alone fail the transition condition. For a fair binary variable $X$, the vectors $(X,X)$ and $(X,1-X)$ have identical marginals but probabilities $1/2$ and zero of simultaneous zeros. Even marginal distributional agreement can miss joint losses. Resolving a reduced game additionally requires attention to feasible policies and deviations.

For common bins, total variation is $\frac12\sum_b|P_b-\widetilde P_b|$ and relative entropy is $\sum_bP_b\log(P_b/\widetilde P_b)$. We report reference direction, smoothing and bins. Keeping key count and each error separate yields an empirical Pareto frontier of undominated representations. Zero observed discrepancy on finitely many paths does not establish the transition condition on every reachable history.

# 4 Information and opportunity in peer competition

**What is being simulated?** Initiator A has limited time and energy to earn the recognition of decision maker M. Two rivals seek the same scarce opportunity. Four colleagues or acquaintances may pass on a rumor or intervene after seeing contact alone. Over eight rounds, A can approach M, respond or save resources for delivery.

[PEER]

**Four outcomes.** Selection share measures how much recognition A receives. Balance is the fraction of time and energy left. Stability describes the relationship. Distraction measures effort diverted to other contacts and demands. Share is a weight rather than a binary win.

## 4.1 Reading the results in Sections 4 and 5

[GUIDE]

The symmetric and attribution models use different settlement rules. Each contrast is made within its own design. All 17 activation checks passed in the extended model. Normalized regret fell by 98.10% at the anchor. This measures local changes in incentives. The peer archive lacks the five-initialization comparison available for the hierarchy and does not establish uniqueness.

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

Only the $A\to M$ channel changes in the unilateral probe. For ten shifts between −0.08 and −0.03, mean absolute elasticity is 0.109738. Share rises in all ten environments, by 0.003589 to 0.007935, averaging 0.006053. Accuracy measures agreement with input, whereas evaluation depends on the decoded symbol. Under symmetric distortion the signal is retained with some probability and otherwise replaced by a uniform draw from four grades. Normalized grades have midpoint 0.5. If low grades are frequent enough to bring the input mean below 0.5, more uniform replacement raises the expected recorded grade. The archive does not decompose the increase by input grade, so this mechanism explains a possible sign rather than a measured contribution. Input frequencies, attribution and subsequent choices determine the net effect. Global Dirichlet drift and unilateral movement along a symmetric matrix family differ in direction as well as scope. Their gap cannot be assigned entirely to cancellation.

## 4.6 Lessons for everyday competition

**Ask who else saw the message.** Clearer communication can help everyone without changing average chances much. Once content can be compared, the least favorable situations may become harder.

**Visibility and recognition differ.** First impressions shape later evaluations. Before counting appearances, check who received credit for each part of the work.

**Leave room for several explanations of silence.** A recipient may have missed an approach or the sender may have overlooked a quiet reply. Check whether a response was possible before interpreting its absence as unwillingness.

**Budget for waiting and checking.** Staggering approaches can reduce conflicts while extending the time spent coordinating. What matters is how much capacity remains for delivery.

**When relationships look more stable, ask who left.** Exit can truncate difficult encounters. Less friction among those who remain does not show that earlier misunderstandings were resolved.

# 5 Reporting and accountability in hierarchies

**What is being simulated?** Two employees who discover a hazard can report to a supervisor who may edit, suppress or delay the report. They can conceal the problem or bypass the supervisor through an independent audit channel at the risk of retaliation. An executive assigns credit and accountability from the reports received.

[ORG]

**Six outcomes.** Promotion tracks recorded merit, balance measures time and energy left, and trust measures the reliability of frontline relationships. Bypass and concealment rates record how often staff circumvent supervisors or hide problems. Penalty incidence is the fraction of posts below the trust threshold at the end.

## 5.1 Reporting rules and baseline

Two supervisors each manage one post and report to one executive. Three auditors offer independent checks and alternative routes. Credit depends on decoded format and attributed source. Checking a report against the underlying hazard requires a separate event record.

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

At bypass visibility $v$, subtract the frequency of concealment from that of truthful or dual reporting.

$$
D(\lambda,v)=r_{\mathrm{honest}}(\lambda,v)-r_{\mathrm{conceal}}(\lambda,v).
$$
 Opposite signs at adjacent grid points would permit interpolation of an equal-frequency boundary. Crossing one half in penalty incidence is a separate criterion.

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

## 5.6 Lessons for organizations

**Check how incidents were recorded.** Supervisors may simply see more bypass attempts or mistake another contact for bypass. Compare actual reports with the signals supervisors received.

**Trace the source as well as the content.** Better access lets executives reward good reports. People previously given neutral credit can also lose out when words or names change in transit. Follow low-scoring reports back through the chain.

**Inspection and punishment need different measures.** More scrutiny uncovers previously hidden events. Higher penalties can change earlier choices. Both may reduce concealment while recorded punishments move in opposite directions.

**Keep a record of supervisory decisions.** Supervisors wait, filter and rewrite. Staff anticipate these choices. Transit time alone cannot explain a later switch to an alternative channel.

**Separate continued employment from accountability.** Someone may remain in a post and still incur a terminal penalty. Low exit alone says little about the pressure on those who stay.

# 6 Conclusions, limitations and future research

## 6.1 A common framework for different institutions

MEGUMI starts from the possibility of overlooking a quiet response. Directed links separate who notices an action, who sees contact alone, who learns content and who can restrict subsequent choices. Periodic settlement lets verification produce information and narrow the next set of feasible actions at the same time.

Different paths of distortion can produce the same final understanding. Distinguishing them requires intermediate observations or targeted interventions. Proposition 1 specifies sufficient conditions for retaining a target distribution. Full-tree checks test path calculations. Independent zero-shift retraining tests comparability of policies. Replicated environments and two forms of out-of-sample intervention track the mean and lower tail of each outcome.

Changing routes, decision rights and settlement rules within one computational core generates contrasting outcomes. Peer shares must sum to one. Both reporting lines can earn credit at once.

**Table 6-1. Three contrasts between institutional settings**

|Dimension|Peer competition|Hierarchy|
|:---|:---|:---|
|Content access|Mean share +0.002832, below Tier 1. Lower tail −0.084530.|Mean promotion +0.062585 and lower tail −0.058380, both Tier 1.|
|Reduction|Pooling shifts mean share from 0.330996 to 0.333333. Joint KL is 14.769460.|Folding changes promotion by +0.002573. Joint KL is 0.012145 and total variation is 0.055414.|
|Unilateral degradation|Share rises in all ten cases. Mean change +0.006053, absolute elasticity 0.109738.|Promotion falls in all ten cases. Absolute elasticity 0.239112.|

Both content contrasts run from zero to 90%. Different bins and settlement rules preclude comparing reduction difficulty by the ratio of KL values. Interpreting the direction of unilateral effects requires tracing interpretation, attribution and responses.

## 6.2 Limitations

1. **Synthetic calibration.** The three channels have yet to be estimated from linked records of real interactions or reports. Simulated frequencies cannot be read as workplace prevalence.
2. **Approximate strategies.** Discrete records merge histories and players in the same role share policy tables. Local deviation estimates and finite training do not yield a closed-form perfect Bayesian equilibrium or guarantee sequential optimality. The full-support check covers the enumerated fixture.
3. **Wide contrasts.** Binary ablations and nearly full-range changes in content access measure regime differences. Local elasticities and turning points require denser designs and independent tests.
4. **Fixed networks and horizons.** Players can cease activity but cannot form new ties, reorganize departments or choose new long-term partners. Reputational recovery and relationship replacement beyond the horizon remain unobserved.

## 6.3 Future research

**Link successive versions of a message.** With informed consent and data minimization, record intent, expression, delivery, paraphrase and missed attempts. Randomize relay and restatement tasks to estimate layer errors, then test prediction of joint mistakes in held-out groups.

**Introduce natural language.** Let humans and large language models (LLMs) alternate as sender, intermediary and recipient under matched information and time budgets. Vary omissions, politeness and context. Independent ratings of intent, interpretation and attribution can test the discrete model.

**Allow ties to evolve.** In crisis communication, let audiences switch sources and examine whether corrections catch up with rumors. In long-lived families or organizations with high exit costs, permit alternative contacts, temporary disconnection and renewed ties.

**Build a reproducible benchmark.** Share enumerable games, standardized shifts and joint outcome measures. Match anchor and retrained policies at zero shift, then change the entire network or a specific route. Compare means, tails, distributional distances and computation under common information and budgets.

# Technical appendix

## A Designs and evidence

The master seed is 20261215. Ten independent matrices per design row estimate environmental variation. Paths estimate conditional outcomes within each matrix. The peer attribution and main hierarchy designs each use 64 corner and four center rows. Center rows assess curvature. The five-factor peer cognition design has 16 resolution V rows. The four-factor hierarchy contact design is fully crossed.

For $m$ balanced corner rows, the high-minus-low contrast is $\widehat\Delta_j=(2/m)\sum_r x_{rj}\bar y_r$ with signed unit levels. Resolution IV separates main effects from two-factor interactions. Resolution V also separates distinct two-factor interactions. Earlier designs report variance shares and intervals.

Total sums of squares below $10^{-6}$ indicate degeneracy and absolute effects below $10^{-4}$ are negligible. Extended designs use within-row matrix variation, Benjamini–Hochberg adjustment separately for mean and lower-tail families \cite{bh} and Lenth's pseudo-standard error for sparse effects \cite{lenth}. Tier 1 requires practical relevance and conventional, adjusted and Lenth probabilities all below 0.01. Failure to qualify does not establish a zero effect.

The peer joint detection test moves between Fréchet bounds at fixed margins 0.55 and 0.625. Maximum marginal error was zero across 16 rows. Terminal penalties use posts and exit occupancy uses post-periods.

## B Reduction and transfer

Table 4-5 bins winner identity and four levels per remaining dimension, adding $10^{-9}$ per bin. Table 5-5 uses four bins per outcome and adds 0.5 per cell. KL runs from full to reduced. Total variation is half the sum of absolute cell differences.

Both calibration designs cross four binary factors. Peer comparisons subtract the reference outcome from the estimated-policy outcome, hierarchy comparisons reverse that order. Both use the true simulated environment. Selection and evaluation are separated to control selection bias \cite{cawley}.

Global shifts use 50 environments per band, with absolute accuracy changes 0.005–0.02 and 0.03–0.08. The absolute slope divides summed absolute outcome changes by summed absolute accuracy shifts. Unilateral probes use ten environments with drops of 3–8 percentage points and average absolute ratios. Signed changes establish direction. Zero-shift training matches budgets, aggregation and random streams.

## C Data and code

- [Exact check](../results/megumi_n8_t8/crosscheck_details.json) · [Activation](../results/megumi_n8_t8/factor_wiring_check.json) · [Design and ANOVA](../results/megumi_n8_t8/suite_a_anova.md)
- [Peer data notes](../paper/section4_zh_review.md) · [Hierarchy data notes](../paper/section5_zh_review.md) · [Audit and Tier 1 results](../results/MORNING_AUDIT_SUMMARY.md)
- [Baseline](../results/megumi_n8_t8/audit_manifest.json) · [Peer extension](../results/megumi_n8_t8_ext/audit_manifest.json) · [Hierarchy](../results/bureaucracy_n8_t16/audit_manifest.json) · [Engine](../ENGINE.md)
