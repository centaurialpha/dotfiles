import os
from pathlib import Path

from dbus_fast import Message
from libqtile.core.manager import Qtile
from libqtile.lazy import lazy
from libqtile.utils import send_notification
from libqtile.widget.base import _Widget
from libqtile.widget.battery import (
    BatteryState,
    BatteryStatus,
)
from qtile_extras import widget

from custom.hardware import (
    battery_name,
    cpu_sensor_tag,
    has_nvidia,
    nvidia_asleep,
)
from custom.theme import (
    ICON_FONT,
    ICON_SIZE,
    colors,
)
from custom.widgets.blocks import (
    BLOCK_PADDING,
    icon_block,
    right_deco,
    separator,
)
from custom.widgets.dbus import watch_properties

SYSTEM_MONITOR = "st -e btop"
UPOWER_DISPLAY_DEVICE = "/org/freedesktop/UPower/devices/DisplayDevice"

# Same start and stop as /etc/tlp.d/10-battery.conf, TLP restores them on boot
CHARGE_LIMITED = (75, 80)
CHARGE_FULL = (0, 100)
CHARGE_FULL_COLOUR = "#ffa066"


def make_temperature() -> list[_Widget]:
    return [
        widget.TextBox(
            text="\uedae",
            font=ICON_FONT,
            fontsize=ICON_SIZE,
            **icon_block(colors.system),
        ),
        widget.ThermalSensor(
            decorations=right_deco(),
            format="{temp:.0f}{unit}",
            tag_sensor=cpu_sensor_tag(),
            padding=BLOCK_PADDING,
            update_interval=5,
        ),
        separator(),
    ]


def make_memory() -> list[_Widget]:
    return [
        widget.TextBox(
            text="\uec87",
            mouse_callbacks={"Button1": lazy.spawn(SYSTEM_MONITOR)},
            font=ICON_FONT,
            fontsize=ICON_SIZE,
            **icon_block(colors.system),
        ),
        widget.Memory(
            mouse_callbacks={"Button1": lazy.spawn(SYSTEM_MONITOR)},
            decorations=right_deco(),
            padding=BLOCK_PADDING,
            format="{Available:.1f}{mm}",
            measure_mem="G",
            update_interval=5,
        ),
        separator(),
    ]


def make_storage() -> list[_Widget]:
    return [
        widget.TextBox(
            text="\ued0e",
            font=ICON_FONT,
            fontsize=ICON_SIZE,
            **icon_block(colors.system),
        ),
        widget.DF(
            decorations=right_deco(),
            format="{r:.0f}%",
            visible_on_warn=False,
            padding=BLOCK_PADDING,
        ),
        separator(),
    ]


def make_cpu() -> list[_Widget]:
    return [
        widget.TextBox(
            text="\ueb5b",
            mouse_callbacks={"Button1": lazy.spawn(SYSTEM_MONITOR)},
            font=ICON_FONT,
            fontsize=ICON_SIZE,
            **icon_block(colors.system),
        ),
        widget.CPU(
            mouse_callbacks={"Button1": lazy.spawn(SYSTEM_MONITOR)},
            update_interval=5.0,
            decorations=right_deco(),
            padding=BLOCK_PADDING,
            format="{load_percent:.0f}%",
        ),
        separator(),
    ]


class GpuBlock(widget.NvidiaSensors):
    """
    Temperature while the GPU is in use, without waking it up to ask
    """

    def _get_sensors_data(self, command: str) -> list[list[str]]:
        # nvidia-smi prints decimals since 620 and the parent only parses integers
        rows = super()._get_sensors_data(command)
        return [[str(round(float(value))) for value in row] for row in rows]

    def poll(self) -> str:
        if nvidia_asleep():
            return "off"
        return super().poll() or "n/a"


def make_gpu() -> list[_Widget]:
    """
    Empty on machines without NVIDIA
    """
    if not has_nvidia():
        return []
    return [
        widget.TextBox(
            text="GPU",
            **icon_block(colors.system),
        ),
        GpuBlock(
            # Longer than the GPU idle timeout, or polling would keep it awake
            update_interval=30,
            decorations=right_deco(),
            padding=BLOCK_PADDING,
        ),
        separator(),
    ]


def make_system() -> list[_Widget]:
    return [
        *make_temperature(),
        *make_memory(),
        *make_storage(),
        *make_cpu(),
        *make_gpu(),
    ]


def charge_threshold(edge: str) -> Path:
    supply = Path("/sys/class/power_supply") / battery_name()
    return supply / f"charge_control_{edge}_threshold"


def charges_to_full() -> bool:
    """
    False also on machines without charge limits
    """
    end = charge_threshold("end")
    return end.exists() and int(end.read_text()) == CHARGE_FULL[1]


def toggle_full_charge(qtile: Qtile) -> None:
    """
    Writable without sudo thanks to the udev rules of the qtile package
    """
    limits = CHARGE_LIMITED if charges_to_full() else CHARGE_FULL
    try:
        for edge, value in zip(("start", "end"), limits, strict=True):
            path = charge_threshold(edge)
            if path.exists():
                path.write_text(str(value))
    except OSError as error:
        send_notification("Battery", f"Could not change the limit: {error.strerror}")
        return
    send_notification("Battery", f"Charging up to {limits[1]}%")
    for block in qtile.widgets_map.values():
        if isinstance(block, BatteryBlock):
            block.force_update()


class BatteryBlock(widget.Battery):
    """
    Redraws on UPower changes instead of polling, orange while the charge limit
    is off
    """

    async def _config_async(self) -> None:
        await super()._config_async()
        await watch_properties(self._on_change, path=UPOWER_DISPLAY_DEVICE)

    def _on_change(self, _message: Message) -> None:
        self.force_update()

    def build_string(self, status: BatteryStatus) -> str:
        text = super().build_string(status)
        plugged = status.state != BatteryState.DISCHARGING
        if self.layout is not None and plugged and charges_to_full():
            self.layout.colour = CHARGE_FULL_COLOUR
        return text


def make_battery(notify: bool) -> list[_Widget]:
    """
    notify warns below 10%, clicking toggles between the charge limit and 100%
    where qtile can write it
    """
    on_click = (
        {"Button1": lazy.function(toggle_full_charge)}
        if os.access(charge_threshold("end"), os.W_OK)
        else {}
    )
    return [
        BatteryBlock(
            battery=battery_name(),
            mouse_callbacks=on_click,
            show_short_text=False,
            **icon_block(colors.device),
            format="{char}",
            font=ICON_FONT,
            fontsize=ICON_SIZE,
            discharge_char="\ueaaa",
            charge_char="\uee0a",
            empty_char="\ueaa8",
            full_char="\ueaa6",
            not_charging_char="\ueaac",
            low_foreground=colors.fail,
            update_interval=None,
            notify_below=10 if notify else None,
            notification_timeout=30,
        ),
        BatteryBlock(
            battery=battery_name(),
            mouse_callbacks=on_click,
            show_short_text=False,
            decorations=right_deco(),
            padding=BLOCK_PADDING,
            format="{percent:2.0%}",
            update_interval=None,
        ),
        separator(),
    ]
