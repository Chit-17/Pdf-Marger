
import logging

from services.diagnostics_service import DiagnosticsService


def test_memory_usage():
    diagnostics = DiagnosticsService()

    memory = diagnostics.get_memory_usage()

    assert "rss_mb" in memory
    assert "vms_mb" in memory

    assert memory["rss_mb"] > 0
    assert memory["vms_mb"] > 0


def test_cpu_usage():
    diagnostics = DiagnosticsService()

    cpu = diagnostics.get_cpu_usage()

    assert isinstance(cpu, float)
    assert cpu >= 0


def test_combined_diagnostics():
    diagnostics = DiagnosticsService()

    result = diagnostics.get_diagnostics()

    assert "memory" in result
    assert "cpu_percent" in result
    assert result["memory"]["rss_mb"] > 0


def test_snapshot_includes_label():
    diagnostics = DiagnosticsService()

    snapshot = diagnostics.take_snapshot("before_merge")

    assert snapshot["label"] == "before_merge"
    assert snapshot["memory"]["vms_mb"] > 0


def test_memory_delta():
    before = {"memory": {"rss_mb": 10.0, "vms_mb": 20.0}}
    after = {"memory": {"rss_mb": 12.5, "vms_mb": 18.0}}

    delta = DiagnosticsService.memory_delta(before, after)

    assert delta["rss_mb"] == 2.5
    assert delta["vms_mb"] == -2.0


def test_memory_delta_accepts_flat_dicts():
    delta = DiagnosticsService.memory_delta(
        {"rss_mb": 1.0, "vms_mb": 2.0},
        {"rss_mb": 3.0, "vms_mb": 4.0},
    )

    assert delta["rss_mb"] == 2.0
    assert delta["vms_mb"] == 2.0


def test_log_snapshot(caplog):
    diagnostics = DiagnosticsService()

    with caplog.at_level(logging.INFO):
        snapshot = diagnostics.log_snapshot(
            logging.getLogger("diagnostics_test"),
            "unit_test",
        )

    assert snapshot["label"] == "unit_test"
    assert "unit_test" in caplog.text
    assert "RSS=" in caplog.text
