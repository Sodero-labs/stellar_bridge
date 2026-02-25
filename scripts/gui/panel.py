from __future__ import annotations

from typing import TYPE_CHECKING
import weakref

from omni.kit.menu.utils import add_menu_items, remove_menu_items
from isaacsim.gui.components.menu import make_menu_item_description

from .device_manager import DeviceManagerPanel

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Dict, List, Union, TypeAlias

    ConfigValue: TypeAlias = Dict


class PanelManager:
    def __init__(self,
                 ext_id: str,
                 device_update_function: Callable[[], Dict[str, Dict[str, Dict[str, Union[str, bool]]]]],
                 get_attr_fn: Callable[[str, str], Union[ConfigValue, None]] = None,
                 set_attr_fn: Callable[[str, str, ConfigValue], None] = None):
        self._ext_id = ext_id
        self._device_update_function = device_update_function

        self._device_manager_panel = DeviceManagerPanel(
            ext_id=ext_id,
            device_update_function=device_update_function,
            get_attr_fn=get_attr_fn,
            set_attr_fn=set_attr_fn
        )

        self._menu_items = [
            make_menu_item_description(
                ext_id, "Device Manager", lambda a=weakref.proxy(self): a._toggle_device_manager_panel()
            )
        ]
        add_menu_items(self._menu_items, "StellarBridge")

        self._device_manage_callback = {}

    def add_device_enable_status_change_callback(self, name: str, callback: Callable[[List[str]], None]) -> None:
        self._device_manage_callback[name] = callback
        self._device_manager_panel.update_callback(self._device_manage_callback)

    def remove_device_enable_status_change_callback(self, name: str) -> None:
        if name in self._device_manage_callback:
            del self._device_manage_callback[name]
            self._device_manager_panel.update_callback(self._device_manage_callback)

    def terminate(self) -> None:
        self._models = {}
        remove_menu_items(self._menu_items, "StellarBridge")

    def _toggle_device_manager_panel(self):
        self._device_manager_panel.window.visible = not self._device_manager_panel.window.visible
