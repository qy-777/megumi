import itertools

import networkx as nx
import pytest

from megumi.worldkit import Forest


def test_conservation_collectives():
    # Two workshops and a bystander. The apprentice comes with the conservator.
    f = Forest((-1, 0, -1, 2, -1), 2)
    before = f.view(4)
    f, _ = f.step({2: ("apply", 0)})
    assert f.view(0)["requests"] == (2,)
    refused, _ = f.step({0: ("reject", 2)})
    assert refused.step({0: ("accept", 2)})[0] == refused
    f, _ = f.step({0: ("accept", 2)})
    assert f.parent == (-1, 0, 0, 2, -1)
    assert f.permits(0, 2) and not f.permits(2, 0)
    assert f.step({1: ("appoint", 2), 4: ("dismiss", 2)})[0] == f
    f, _ = f.step({0: ("appoint", 2)})
    assert f.permits(2, 0)
    assert not f.step({0: ("revoke", 2)})[0].permits(2, 0)
    assert f.step({0: ("dismiss", 2)})[0] == f.step({2: ("leave", -1)})[0]
    f, _ = f.step({2: ("leave", -1)})
    assert f.parent == (-1, 0, -1, 2, -1)
    assert not f.officers and f.view(4) == before


def test_conflicts():
    f = Forest((-1, -1), 1)
    g, _ = f.step({0: ("apply", 1), 1: ("apply", 0)})
    plans = {0: ("accept", 1), 1: ("accept", 0)}
    assert g.step(plans) == g.step(dict(reversed(list(plans.items()))))
    assert g.step(plans)[0].parent == (1, -1)
    assert g.step({0: ("leave", -1), 1: ("accept", 0)})[0] == f
    full = Forest((-1, 0, 1), 1)
    requested, _ = full.step({2: ("apply", 0)})
    assert requested.step({0: ("accept", 2)})[0] == full
    assert requested.step({1: ("leave", -1), 0: ("accept", 2)})[0].parent == (-1, -1, 0)
    for plan in ({True: ("leave", -1)}, {0: ("apply", -1)}, {1: ("apply", False)}):
        with pytest.raises(ValueError):
            g.step(plan)
    assert g.step(plans)[0].parent == (1, -1)


def test_all_four_seat_single_transfers_against_networkx():
    for parents in itertools.product(range(-1, 4), repeat=4):
        graph = nx.DiGraph()
        graph.add_nodes_from(range(4))
        graph.add_edges_from((i, j) for i, j in enumerate(parents) if j >= 0)
        if not nx.is_directed_acyclic_graph(graph):
            with pytest.raises(ValueError):
                Forest(parents, 3)
            continue
        for i, j in itertools.permutations(range(4), 2):
            f, _ = Forest(parents, 3).step({i: ("apply", j)})
            g, _ = f.step({j: ("accept", i)})
            expected = list(parents)
            if not nx.has_path(graph, j, i):
                expected[i] = j
            assert g.parent == tuple(expected)
