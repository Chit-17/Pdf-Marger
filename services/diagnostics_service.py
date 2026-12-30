"""Process diagnostics used for merge and preview performance logging."""

from __future__ import annotations

import logging
import os
from typing import Optional

import psutil


class DiagnosticsService:
    """Collect process memory and CPU measurements.

    Measurements are informational only. They are never used as hard pass/
    fail thresholds because results vary by machine, PDF content and cache
    state.
    """

    def __init__(self, process: Optional[psutil.Process] = None) -> None:
        self.process = process or psutil.Process(os.getpid())

    def get_memory_usage(self) -> dict[str, float]:
        """Return current process memory usage in megabytes."""

        memory = self.process.memory_info()

        return {
            "rss_mb": round(memory.rss / (1024 * 1024), 2),
            "vms_mb": round(memory.vms / (1024 * 1024), 2),
        }

    def get_cpu_usage(
        self,
        interval: Optional[float] = None,
    ) -> float:
        """Return process CPU usage percentage.

        The first non-blocking call can return ``0.0`` because psutil needs
        an interval between measurements.
        """

        return float(self.process.cpu_percent(interval=interval))

    def get_diagnostics(self) -> dict:
        """Return a combined memory and CPU snapshot."""

        return {
            "memory": self.get_memory_usage(),
            "cpu_percent": self.get_cpu_usage(),
        }

    def take_snapshot(self, label: str = "") -> dict:
        """Return diagnostics annotated with an optional label."""

        snapshot = self.get_diagnostics()
        snapshot["label"] = label
        return snapshot

    def log_snapshot(
        self,
        logger: logging.Logger,
        label: str,
    ) -> dict:
        """Log a diagnostics snapshot and return the measured values."""

        snapshot = self.take_snapshot(label)
        memory = snapshot["memory"]

        logger.info(
            "Diagnostics [%s]: RSS=%.2f MB VMS=%.2f MB CPU=%.2f%%",
            label,
            memory["rss_mb"],
            memory["vms_mb"],
            snapshot["cpu_percent"],
        )

        return snapshot

    @staticmethod
    def memory_delta(
        before: dict,
        after: dict,
    ) -> dict[str, float]:
        """Return the RSS/VMS difference between two snapshots."""

        before_memory = before.get("memory", before)
        after_memory = after.get("memory", after)

        return {
            "rss_mb": round(
                after_memory.get("rss_mb", 0.0)
                - before_memory.get("rss_mb", 0.0),
                2,
            ),
            "vms_mb": round(
                after_memory.get("vms_mb", 0.0)
                - before_memory.get("vms_mb", 0.0),
                2,
            ),
        }
