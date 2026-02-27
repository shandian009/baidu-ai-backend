from pathlib import Path

from src.investment_platform import EvidenceStore, Recommendation, RiskManager


def test_risk_manager_caps_single_weight():
    recs = [
        Recommendation("A", "t", 99, "r"),
        Recommendation("B", "t", 50, "r"),
        Recommendation("C", "t", 40, "r"),
        Recommendation("D", "t", 30, "r"),
        Recommendation("E", "t", 20, "r"),
    ]
    weights = RiskManager().position_weights(recs, "balanced", max_assets=5)
    assert len(weights) == 5
    assert abs(sum(weights.values()) - 1) < 1e-8
    assert max(weights.values()) <= 0.300001


def test_evidence_store_persistence(tmp_path: Path):
    db_path = tmp_path / "evidence.db"
    store = EvidenceStore(db_path)
    store.save_nav("run1", "balanced", 100000, 1200, 101200)
    data = store.latest_dashboard_data()
    assert len(data["nav"]) == 1
    assert data["nav"][0][0] == "run1"
