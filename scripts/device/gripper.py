from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import omni.graph.core as og

from .device import WrappedDevice

if TYPE_CHECKING:
    from typing import List, Tuple
    from isaacsim.core.api import SimulationContext
    from omni.graph.core import Attribute, Node
    from pxr.Usd import Prim


class WrappedGripper(WrappedDevice):
    def __new__(cls, sim_context: SimulationContext, path: str, name: str):
        instance = super().__new__(cls)

        close_node_path = path + "/impulse_monitor_close"
        open_node_path = path + "/impulse_monitor_open"
        gripper_node_path = path + "/SurfaceGripperNode"

        # Check and create OmniGraph nodes for gripper control if they don't exist
        if og.get_node_by_path(close_node_path) is None:
            og.Controller.create_node(close_node_path, "omni.graph.action.OnImpulseEvent")
            og.Controller.connect(close_node_path + ".outputs:execOut", gripper_node_path + ".inputs:Close")

        if og.get_node_by_path(open_node_path) is None:
            og.Controller.create_node(open_node_path, "omni.graph.action.OnImpulseEvent")
            og.Controller.connect(open_node_path + ".outputs:execOut", gripper_node_path + ".inputs:Open")

        gripper_node = og.get_node_by_path(gripper_node_path)
        close_node = og.get_node_by_path(close_node_path)
        open_node = og.get_node_by_path(open_node_path)

        instance._simulation_context = sim_context
        instance._name = name
        instance._close_node = close_node
        instance._open_node = open_node
        instance._gripper_node = gripper_node
        instance._close_node_attr = close_node.get_attribute("state:enableImpulse")
        instance._open_node_attr = open_node.get_attribute("state:enableImpulse")

        return instance

    def __init__(self, *args, **kwargs):
        self._simulation_context: SimulationContext
        self._name: str
        self._close_node: Node
        self._open_node: Node
        self._gripper_node: Node
        self._close_node_attr: Attribute
        self._open_node_attr: Attribute

        self._close = False
        self._is_closed = False

    def destroy(self) -> None:
        pass

    @staticmethod
    def is_gripper(prim: Prim) -> bool:
        if prim.GetTypeName() == 'OmniGraph':
            children: List[Prim] = prim.GetChildren()
            for child in children:
                if child.GetTypeName() == 'OmniGraphNode':
                    if child.GetAttribute('node:type').Get() == 'isaacsim.robot.surface_gripper.SurfaceGripper':
                        return True
        return False

    def update_target(self, data_type: str, data: bytes) -> None:
        if data_type == 'target':
            target_data = np.frombuffer(data, dtype=bool)
            self._close = target_data.data[0]

    def get_actual(self) -> List[Tuple[str, bytes]]:
        buffer = []
        if self._is_closed is not None:
            actual_data = np.array([self._is_closed])
            buffer.append((
                'status', actual_data.tobytes()
            ))
        return buffer

    def synchronize(self) -> None:
        if self._close:
            og.Controller.set(self._close_node_attr, True)
        else:
            og.Controller.set(self._open_node_attr, True)

        self._is_closed = self._gripper_node.get_attribute("outputs:Closed").get()
