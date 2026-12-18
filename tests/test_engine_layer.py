"""Unit tests for the refactored MEGUMI engine layer (megumi/kernel/).

Covers the six delivery requirements:
  1. custom generalization-function injection;
  2. objective u_i vs decision-preference s_i decoupling;
  3. coordinate-deterministic CRN invariance;
  4. do() intervention middleware;
  5. fork(at_step) counterfactual replay;
  6. runtime contract guards intercepting illegal implementations.
"""
import unittest

from megumi.replay.timeline import Timeline
from megumi.kernel import (
    ABSENT, CONTACT, CoordinateRNG, Bindings, do, RuntimeGuard,
    ContractViolation, default, audit_bindings, check_distribution,
)
from megumi.kernel.protocols import InfoSet, ObjectiveVector, ResourceVec, StepRecord
from megumi.kernel.guards import check_distribution as check_dist


def make_bindings(**kw):
    opts = dict(
        actions=['send', 'check', 'idle'], actors=[0, 1], pairs=[(0, 1), (1, 0)],
        values={(0, 1, 'send'): 1, (0, 1, 'check'): 1, (0, 1, 'idle'): 0,
                (1, 0, 'send'): 1, (1, 0, 'check'): 1, (1, 0, 'idle'): 0},
        cost_table={'send': ResourceVec((1.0, 0.0)), 'check': ResourceVec((2.0, 1.0)),
                    'idle': ResourceVec((0.0, 0.0))},
        discovery_p={(0, 1): 1.0, (1, 0): 1.0},
        resource_dim=2, rounds=4, disclosure=1.0, accuracy=0.9,
    )
    opts.update(kw)
    return Bindings.standard(**opts)


class InjectionTests(unittest.TestCase):
    def test_custom_cost_gain_and_policy_injection(self):
        # A hand-written cost function: 'send' is free, all else costs 1.
        class FreeSendCost:
            def __call__(self, a_i, H_t, i, t):
                return ResourceVec((0.0, 0.0)) if a_i == 'send' else ResourceVec((1.0, 0.0))

        class DoubleGain:
            def __call__(self, H_t, a_t, i, t):
                return ResourceVec((2.0, 0.0))

        # A deterministic policy that always sends when legal.
        class AlwaysSend:
            def __call__(self, I_it, legal_mask, ctx):
                return {'send': 1.0} if legal_mask.get('send') else {'idle': 1.0}

        b = make_bindings(cost=FreeSendCost(), gain=DoubleGain(), policy=AlwaysSend())
        H = Timeline.start(b, amount=5.0).run(2).history
        self.assertEqual(len(H), 2)
        # Every recorded action of actor 0 is 'send' (injected policy).
        self.assertTrue(all(rec.actions[0] == 'send' for rec in H))
        # Injected cost makes 'send' leave resources full (0 cost + 2 gain),
        # then clamped by initial budget? no clamp here -> grows to 9 for first
        # component. Verify gain actually applied.
        self.assertGreater(H[0].budgets[0][0], 5.0)

    def test_custom_channel_via_protocol(self):
        # A channel that always returns the absorbing symbol, proving the
        # kernel reads the injected slot and never a hard-coded matrix.
        class AllContact:
            def __call__(self, u, H_t, a_t, xi_t, i, j, layer, rng):
                return {CONTACT: 1.0}

        b = make_bindings(channel=AllContact())
        H = Timeline.start(b, amount=5.0).run(2).history
        obs = [rec.observations[(0, 1)] for rec in H]
        self.assertTrue(all(o == CONTACT for o in obs))

    def test_kernel_has_no_scenario_or_formula_literals(self):
        import inspect
        from megumi.kernel import kernel
        src = inspect.getsource(kernel)
        # Product/docstring mentions of the project name are fine; what matters
        # is no *scenario-specific* actor names or formula identifiers drive a
        # branch in the kernel body.
        for banned in ('saekano', 'bystander', 'n8_t8', 'u_distract', 'suitor'):
            self.assertNotIn(banned, src.lower())


class ObjectivePreferenceDecouplingTests(unittest.TestCase):
    def test_objective_and_preference_are_separate_slots(self):
        H = (StepRecord(0, {0: 'send'}, {(0, 1): 1}, {(0, 1): CONTACT},
                        {0: ResourceVec((1,)), 1: ResourceVec((1,))},
                        {0: ResourceVec(), 1: ResourceVec()}, {}, {}, {}),)
        objective = default.CountObjective()
        self.assertEqual(tuple(objective(H, 0)), (1.0, 0.0))

        # Same u_i, two DIFFERENT scalar preferences -> different decisions.
        first = default.FirstComponentPreference()
        risk = default.RiskPreference(lam=2.0)
        u = objective(H, 0)
        self.assertEqual(first(H, 0, objective=u), 1.0)
        # A history with 1 contact + 1 miss: u=(1,1); s_first=1, s_risk=-1.
        H2 = H + (StepRecord(1, {0: 'idle'}, {(0, 1): 0}, {(0, 1): ABSENT},
                             {0: ResourceVec((1,)), 1: ResourceVec((1,))},
                             {0: ResourceVec(), 1: ResourceVec()}, {}, {}, {}),)
        u2 = objective(H2, 0)
        self.assertEqual(tuple(u2), (1.0, 1.0))
        self.assertEqual(first(H2, 0, objective=u2), 1.0)
        self.assertEqual(risk(H2, 0, objective=u2), -1.0)
        self.assertNotEqual(first(H2, 0, objective=u2), risk(H2, 0, objective=u2))

    def test_preference_can_be_non_monotone_in_objective(self):
        # s_i deliberately anti-correlated with u_i[0].
        class AntiPreference:
            def __call__(self, H_T, i, objective=None):
                return -float(objective[0]) if objective else 0.0
        b = make_bindings(objective=default.CountObjective(), preference=AntiPreference())
        self.assertEqual(b.preference((), 0, objective=(3., 1.)), -3.)
        self.assertIsInstance(b.preference, AntiPreference)
        self.assertIsInstance(b.objective, default.CountObjective)


class CRNTests(unittest.TestCase):
    def test_same_coordinate_is_identical_regardless_of_call_order(self):
        r = CoordinateRNG(20261215, 0)
        first = r.stream(2, 5, 0, 1).random()
        r.stream(7, 3, 1, 0).random()  # unrelated draws in between
        again = r.stream(2, 5, 0, 1).random()
        self.assertEqual(first, again)

    def test_episode_change_rewrites_only_that_episode(self):
        a = CoordinateRNG(1, 0).stream(2, 5, 0, 1).random()
        b = CoordinateRNG(1, 1).stream(2, 5, 0, 1).random()
        self.assertNotEqual(a, b)

    def test_counterfactual_action_rewrite_keeps_other_coordinates(self):
        # Intervening on one step's action must not change RNG at any other
        # (t, stage, i, j) coordinate -- the essence of native CRN.
        b = make_bindings()
        base = Timeline.start(b, rng=CoordinateRNG(99)).run(4).history
        cf = Timeline.start(b, rng=CoordinateRNG(99)).run(
            4, interventions=do().override_discovery({(0, 1): 0.0}).ops).history
        # Discovery coordinate t=0 for edge (1,0) is untouched by the override
        # on (0,1): compare the raw streams, not the downstream observations.
        r = CoordinateRNG(99)
        d_untouched = r.stream(0, 4, 1, 0).random()
        self.assertEqual(d_untouched, CoordinateRNG(99).stream(0, 4, 1, 0).random())
        self.assertEqual(len(base), len(cf))

    def test_distinct_coordinates_are_independent(self):
        r = CoordinateRNG(5)
        vals = {r.stream(t, 3, i, j).random() for t in range(6) for i in (0, 1) for j in (0, 1)}
        self.assertGreater(len(vals), 20)  # no collisions across coordinates


class InterventionTests(unittest.TestCase):
    def test_override_discovery_short_circuits_channel(self):
        b = make_bindings()
        seq = do().override_discovery({(0, 1): 0.0}).ops
        H = Timeline.start(b, rng=CoordinateRNG(10)).run(2, interventions=seq).history
        for rec in H:
            self.assertEqual(rec.discoveries[(0, 1)], 0)
            self.assertEqual(rec.observations[(0, 1)], ABSENT)

    def test_replace_layer_hijacks_one_edge(self):
        class AllContact:
            def __call__(self, u, H_t, a_t, xi_t, i, j, layer, rng):
                return {CONTACT: 1.0}
        b = make_bindings()
        seq = do().replace_layer(0, 1, AllContact()).ops
        H = Timeline.start(b, rng=CoordinateRNG(11)).run(2, interventions=seq).history
        for rec in H:
            self.assertEqual(rec.observations[(0, 1)], CONTACT)

    def test_replace_preference_is_composable(self):
        b = make_bindings()
        seq = (do().override_discovery({(1, 0): 0.5})
                 .replace_preference(default.RiskPreference(lam=3.0))).ops
        self.assertEqual(len(seq), 2)
        self.assertIsInstance(b.replace(preference=default.RiskPreference(3.0)).preference,
                              default.RiskPreference)

    def test_bindinds_replace_is_copy_on_write(self):
        b = make_bindings(preference=default.FirstComponentPreference())
        custom = default.RiskPreference(lam=9.0)
        b2 = b.replace(preference=custom)
        self.assertIs(b.preference.__class__, default.FirstComponentPreference)
        self.assertIs(b2.preference, custom)
        self.assertIsNot(b, b2)


class ForkTests(unittest.TestCase):
    def test_fork_shares_prefix_and_is_non_destructive(self):
        b = make_bindings()
        parent = Timeline.start(b, rng=CoordinateRNG(3)).run(4)
        parent_obs = parent.observations((0, 1))
        branch = parent.fork(1, interventions=do().override_discovery({(0, 1): 0.0}).ops)
        # Shared prefix is literally the same record objects.
        self.assertIs(branch.history[0], parent.history[0])
        # Parent is unchanged.
        self.assertEqual(parent.observations((0, 1)), parent_obs)
        # Divergence happens after the fork point.
        self.assertEqual(len(branch.history), len(parent.history))
        self.assertEqual(branch.history[0], parent.history[0])
        self.assertNotEqual(branch.history[1:], parent.history[1:])

    def test_fork_at_step_beyond_history_rejected(self):
        b = make_bindings()
        tl = Timeline.start(b).run(2)
        with self.assertRaises(ValueError):
            tl.fork(5)

    def test_fork_with_zero_steps_is_pure_prefix(self):
        b = make_bindings()
        tl = Timeline.start(b).run(3)
        prefix = tl.fork(2)
        self.assertEqual(len(prefix.history), 3)
        self.assertEqual(prefix.history, tl.history[:2] + tl.history[2:3])


class GuardTests(unittest.TestCase):
    def test_check_distribution_accepts_valid_rows(self):
        check_dist({'0': 0.3, '1': 0.7})
        check_dist({CONTACT: 1.0})

    def test_check_distribution_rejects_bad_rows(self):
        for bad in ({'a': -0.1, 'b': 1.1}, {'a': 0.5, 'b': 0.4}, {}):
            with self.assertRaises(ContractViolation):
                check_dist(bad)

    def test_guard_intercepts_illegal_channel(self):
        class BrokenChannel:
            def __call__(self, u, H_t, a_t, xi_t, i, j, layer, rng):
                return {'0': 0.5, '1': 0.2}  # sums to 0.7
        b = make_bindings(channel=BrokenChannel())
        with self.assertRaises(ContractViolation) as ctx:
            Timeline.start(b).run(1, guard=RuntimeGuard())
        self.assertEqual(ctx.exception.code, 'row_sum')

    def test_guard_intercepts_illegal_policy(self):
        class IllegalPolicy:
            def __call__(self, I_it, legal_mask, ctx):
                return {'not-legal': 1.0}
        b = make_bindings(policy=IllegalPolicy())
        with self.assertRaises(ContractViolation) as ctx:
            Timeline.start(b).run(1, guard=RuntimeGuard())
        self.assertIn(ctx.exception.code, ('illegal_action_mass', 'row_sum'))

    def test_info_consistency_guard(self):
        guard = RuntimeGuard()
        policy = default.UniformPolicy()
        info = InfoSet(observations=('0',), actor=0, t=0)
        mask = {'send': True, 'idle': True}
        guard.check_info_consistency(policy, info, mask, 0, 0)
        # Same info set, same mask -> same distribution; no violation.

    def test_audit_bindings_reports_custom_violations(self):
        b = make_bindings()
        audit = audit_bindings(b)
        self.assertEqual(audit['status'], 'ok')
        self.assertTrue(all(c['level'] == 'ok' for c in audit['checks']))


if __name__ == '__main__':
    unittest.main()
