from src.investment_agent import PortfolioAllocator, Recommendation, SimulationEngine


def test_allocate_max_five_and_sum_one():
    recs = [
        Recommendation(symbol=f"S{i}", theme="t", score=100 - i, rationale="r")
        for i in range(10)
    ]
    alloc = PortfolioAllocator().allocate(recs, "balanced")
    assert len(alloc) == 5
    assert abs(sum(alloc.values()) - 1.0) < 1e-9


def test_simulation_positive_change():
    class Snapshot:
        def __init__(self, c):
            self.change_pct = c

    sim = SimulationEngine().run_daily_mark_to_market(
        amount=10000,
        allocation={"A": 0.6, "B": 0.4},
        snapshots={"A": Snapshot(2), "B": Snapshot(-1)},
    )
    assert round(sim["total_pnl"], 2) == 80.0
    assert round(sim["equity"], 2) == 10080.0
