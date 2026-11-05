"""Cross-platform system metrics via psutil."""

from __future__ import annotations

import psutil

from shilex.platform.base import SystemSnapshot


class PsutilSystemInfo:
    def __init__(self) -> None:
        # Prime cpu_percent so the first real reading is meaningful.
        psutil.cpu_percent(interval=None)

    def snapshot(self) -> SystemSnapshot:
        battery = None
        try:
            battery = psutil.sensors_battery()
        except (AttributeError, NotImplementedError, OSError):
            battery = None
        stats = psutil.net_if_stats()
        network_up = any(
            s.isup for name, s in stats.items() if not name.lower().startswith(("lo", "loopback"))
        )
        return SystemSnapshot(
            cpu_percent=psutil.cpu_percent(interval=None),
            memory_percent=psutil.virtual_memory().percent,
            battery_percent=round(battery.percent, 0) if battery else None,
            on_ac_power=battery.power_plugged if battery else None,
            network_up=network_up,
        )
