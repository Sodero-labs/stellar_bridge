from __future__ import annotations

import struct
from typing import TYPE_CHECKING

from isaacsim.sensors.physics import IMUSensor

from .device import WrappedDevice

if TYPE_CHECKING:
    from typing import Dict, List, Tuple
    from numpy import ndarray
    from isaacsim.core.api import SimulationContext
    from pxr.Usd import Prim


class WrappedIMU(WrappedDevice):
    def __new__(cls, sim_context: SimulationContext, path: str, name: str):
        instance = super().__new__(cls)
        device_instance = IMUSensor(prim_path=path, name=name)

        if device_instance:
            instance._simulation_context = sim_context
            instance._name = name
            instance._device_instance = device_instance
            return instance
        else:
            return None

    def __init__(self, *_, **__):
        self._simulation_context: SimulationContext
        self._name: str
        self._device_instance: IMUSensor

        self._frame = None
        self._device_instance: IMUSensor
        self._device_instance.initialize()
        self._time_stamp = 0

    def destroy(self) -> None:
        pass

    @classmethod
    def is_imu(cls, prim: Prim) -> bool:
        if prim.GetTypeName() == 'IsaacImuSensor':
            return True
        return False

    def update_target(self, data_type: str, data: bytes) -> None:
        pass

    def get_actual(self) -> List[Tuple[str, bytes]]:
        if self._frame is not None:
            buffer = []
            buffer.append(('frame', self._frame))
            self._frame = None
            return buffer

    def synchronize(self) -> None:
        if self._device_instance is not None:
            self._time_stamp = self._simulation_context.current_time
            data: Dict[str, ndarray] = self._device_instance.get_current_frame()  # Using numpy as backend

            lin_acc = data['lin_acc']
            ang_vel = data['ang_vel']
            orientation = data['orientation']  # w, x, y, z

            header = struct.pack('<d', self._time_stamp)

            self._frame = header + lin_acc.tobytes() + ang_vel.tobytes() + orientation.tobytes()
