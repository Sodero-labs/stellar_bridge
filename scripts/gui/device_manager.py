from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import omni.ui as ui
import omni.kit.app
from isaacsim.gui.components.element_wrappers import ScrollingWindow
from isaacsim.gui.components.ui_utils import get_style

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Dict, List, Union, TypeAlias
    from omni.ui import SimpleBoolModel

    ConfigValue: TypeAlias = Dict


class DeviceManagerPanel:
    def __init__(self,
                 ext_id: str,
                 device_update_function: Callable[[], Dict[str, Dict[str, Dict[str, Union[str, bool]]]]],
                 get_attr_fn: Callable[[str, str], Union[ConfigValue, None]] = None,
                 set_attr_fn: Callable[[str, str, ConfigValue], None] = None):
        self._ext_id = ext_id
        self._device_update_function = device_update_function
        self._get_attr_fn = get_attr_fn
        self._set_attr_fn = set_attr_fn

        self._panel_name = 'Device Manager'

        self._window = ScrollingWindow(
            title=self._panel_name,
            width=500, height=600, visible=False,
            dockPreference=ui.DockPreference.LEFT_BOTTOM
        )
        self._window.set_visibility_changed_fn(self._on_window)

        self._device_map = {}
        self._callback_map = {}
        self._models = {}

    @property
    def window(self):
        return self._window

    def update_device_map(self, device_list: Dict[str, Dict[str, Dict[str, Union[str, bool]]]]) -> None:
        self._device_map = device_list

    def update_callback(self, callback_map: Dict[str, Callable[[list[str]], None]]) -> None:
        self._callback_map = callback_map

    def _on_window(self, visible: bool) -> None:
        if self._window.visible:
            self._device_map = self._device_update_function()
            self._draw_device_map_ui()

    def _on_update(self) -> None:
        deactivate_list = []
        for item_map in self._device_map.values():
            for name, data in item_map.items():
                if data.get('enable') is False:
                    deactivate_list.append(name)

        for callback in self._callback_map.values():
            callback(deactivate_list)

    def _create_enable_callback(self, category: str, name: str) -> Callable[[bool], None]:
        def callback(model: SimpleBoolModel):
            self._device_map.get(category).get(name)['enable'] = model.as_bool
            self._on_update()
        return callback

    def _draw_gain_ui(self, name: str, mode: str, joints: List[str], kps: List[float], kds: List[float]) -> None:
        with ui.CollapsableFrame(title=f"Mode: {mode.capitalize()}", height=0, collapsed=True):
            with ui.VStack(spacing=5):
                for i, joint in enumerate(joints):
                    with ui.HStack(height=20):
                        ui.Label(f"{joint}", width=120)

                        # KP
                        ui.Label("KP:", width=30)
                        kp_model = ui.SimpleFloatModel(float(kps[i]))
                        kp_model.add_value_changed_fn(
                            lambda m, mode=mode, j=i: self._set_attr_fn(
                                name, 'gain', {'mode': mode, 'joint': j, 'type': 'kp', 'val': m.as_float}
                            )
                        )
                        ui.FloatDrag(model=kp_model, width=ui.Fraction(1), step=0.1, min=0.0)

                        ui.Spacer(width=10)

                        # KD
                        ui.Label("KD:", width=30)
                        kd_model = ui.SimpleFloatModel(float(kds[i]))
                        kd_model.add_value_changed_fn(
                            lambda m, mode=mode, j=i: self._set_attr_fn(
                                name, 'gain', {'mode': mode, 'joint': j, 'type': 'kd', 'val': m.as_float}
                            )
                        )
                        ui.FloatDrag(model=kd_model, width=ui.Fraction(1), step=0.1, min=0.0)

    def _draw_camera_ui(self, name: str) -> None:
        if not self._get_attr_fn:
            return

        res = self._get_attr_fn(name, 'resolution')
        if not res:
            ui.Label("Camera not initialized or inactive", style={"color": 0xFF0000FF})
            return

        w_model = ui.SimpleIntModel(res[0])
        h_model = ui.SimpleIntModel(res[1])

        def update_res():
            self._set_attr_fn(name, 'resolution', {'width': w_model.as_int, 'height': h_model.as_int})

        with ui.VStack(spacing=5):
            with ui.HStack(height=20):
                ui.Label("Width:", width=50)
                ui.IntField(model=w_model)
            with ui.HStack(height=20):
                ui.Label("Height:", width=50)
                ui.IntField(model=h_model)

            ui.Button("Apply Resolution", clicked_fn=lambda: update_res(), height=20)

    def _draw_articulation_ui(self, name: str) -> None:
        if not self._get_attr_fn:
            return

        data = self._get_attr_fn(name, 'gains')
        if not data:
            ui.Label("Articulation not initialized or inactive", style={"color": 0xFF0000FF})
            return

        settings = data['settings']
        joints = data['joints']

        for mode, (kps, kds) in settings.items():
            self._draw_gain_ui(name, mode, joints, kps, kds)

    def _draw_category_item(self, category: str, item_map: Dict[str, Dict[str, Union[str, bool]]]) -> None:
        frame = ui.CollapsableFrame(
            title=category,
            height=0,
            collapsed=True,
            style=get_style(),
            style_type_name_override="CollapsableFrame",
            horizontal_scrollbar_policy=ui.ScrollBarPolicy.SCROLLBAR_AS_NEEDED,
            vertical_scrollbar_policy=ui.ScrollBarPolicy.SCROLLBAR_ALWAYS_ON,
        )

        with frame:
            with ui.VStack(style=get_style(), spacing=5, height=0):
                for name, data in item_map.items():
                    path = data.get('path')
                    enable = data.get('enable')

                    with ui.HStack(height=20):
                        # Native Checkbox implementation
                        cb_model = ui.SimpleBoolModel(enable)
                        cb_model.add_value_changed_fn(self._create_enable_callback(category, name))
                        ui.CheckBox(model=cb_model, width=20)

                        ui.Label(f" {name}", width=ui.Fraction(1))
                        ui.Label(f"({path})", style={"color": 0x88888888}, width=ui.Fraction(2))

                    if enable:
                        with ui.CollapsableFrame(title="Properties", height=0, collapsed=True):
                            with ui.VStack(spacing=5, height=0):
                                ui.Spacer(height=5)
                                if category == 'Articulation':
                                    self._draw_articulation_ui(name)
                                elif category == 'Camera':
                                    self._draw_camera_ui(name)
                                else:
                                    ui.Label("No configurable properties", style={"color": 0x88888888})
                                ui.Spacer(height=5)

    def _draw_device_map_ui(self) -> None:
        with self._window.frame:
            with ui.VStack(spacing=5, height=0):
                for category, item in self._device_map.items():
                    self._draw_category_item(category=category, item_map=item)

        async def dock_window():
            await omni.kit.app.get_app().next_update_async()

            def dock(space, name, location, pos=0.5):
                window = ui.Workspace.get_window(name)
                if window and space:
                    window.dock_in(space, location, pos)
                return window

            tgt = ui.Workspace.get_window("Viewport")
            dock(tgt, self._panel_name, ui.DockPosition.LEFT, 0.33)
            await omni.kit.app.get_app().next_update_async()

        self._task = asyncio.ensure_future(dock_window())
