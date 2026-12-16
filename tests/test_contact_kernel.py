import torch
from core.channel import Kernels, sample_broadcast, with_contact
from core.trajectory_engine import decode_row, partition


def test_absorption_and_zero():
    eye = ((1., 0.), (0., 1.))
    for layer in Kernels._fields:
        config = {(0, j): with_contact(Kernels(eye, eye, eye), q, layer)
                  for j, q in enumerate([0., 1., 1.])}
        obs = sample_broadcast(None, None, None, 0, {0: 1, 1: 0, 2: 1, 3: None},
                               config, rng=lambda: .5)
        assert [x.interpreted for x in obs.values()] == [2, 0, 1, None]


def test_factored_decoder_matches_expanded_row():
    row = ((.25, .75), (.5, .5))
    expected = with_contact(Kernels(row, row, row), .5).decode[0]
    u, w = torch.cartesian_prod(*[(torch.arange(4) + .5) / 4] * 2).T
    y, _ = decode_row(torch.tensor(row[0]).expand(16, -1), .5, u, w, u < 1)
    assert tuple((y.bincount() / 16).tolist()) == expected
    raw, _ = decode_row(torch.tensor(row[0]).expand(16, -1), .5, u, w, u > 1)
    assert (raw == 3).all()
    meta, value, _ = partition(torch.tensor([3, 2, 0, 1]), 2, False, False)
    assert list(zip(meta.tolist(), value.tolist())) == [(0, 2), (1, 2), (2, 0), (2, 1)]


def test_device_contact_encoding():
    import pytest
    from core.cuda_graph import BASE, compile_graph

    if not torch.cuda.is_available():
        pytest.skip("CUDA")
    code = "#define PERIODS 8\n#define METRICS 3\n" + (BASE / "graph_ops.cuh").read_text() + """
extern "C" __global__ void simulate(float *out){
    Draw d{13};
    float cdf[48];
    for(int i=0;i<48;i++) cdf[i]=float(i%4 >= (i/4)%4);
    for(int j=0;j<4;j++){
        Message m=channel(cdf,0,1,2,j==3?2:0,j!=0,j==1?0.f:1.f,0,0,0,d,0);
        out[2*j]=m.meta;
        out[2*j+1]=m.value;
    }
}
"""
    out = torch.empty(8, device="cuda")
    compile_graph(code)(1, out)
    assert out.tolist() == [0, 4, 1, 4, 2, 0, 2, 2]
