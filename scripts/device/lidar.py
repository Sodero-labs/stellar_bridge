from __future__ import annotations

import struct
from typing import TYPE_CHECKING
import math

from isaacsim.sensors.rtx import LidarRtx

from .device import WrappedDevice

if TYPE_CHECKING:
    from typing import Dict, List, Tuple
    from numpy import ndarray
    from isaacsim.core.api import SimulationContext
    from pxr.Usd import Prim

ANNOTATOR_NAME = "IsaacComputeRTXLidarFlatScan"


class WrappedLidar(WrappedDevice):
    def __new__(cls, sim_context: SimulationContext, path: str, name: str):
        instance = super().__new__(cls)
        device_instance = LidarRtx(prim_path=path,
                                   name=name,
                                   translation=(0.0, 0.0, 0.0))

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
        self._device_instance: LidarRtx

        self._frame = None
        self._device_instance.initialize()
        self._device_instance.attach_annotator(ANNOTATOR_NAME)
        self._time_stamp = 0

    def destroy(self) -> None:
        self._device_instance.__del__()

    @classmethod
    def is_lidar(cls, prim: Prim) -> bool:
        if prim.GetTypeName() == 'OmniLidar':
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

            full_frame = self._device_instance.get_current_frame()
            if ANNOTATOR_NAME not in full_frame:
                return

            data: Dict[str, ndarray] = full_frame[ANNOTATOR_NAME]

            if 'linearDepthData' in data and len(data['linearDepthData']) > 0:

                azi_min = float(data['azimuthRange'][0])
                azi_max = float(data['azimuthRange'][1])
                depth_min = float(data['depthRange'][0])
                depth_max = float(data['depthRange'][1])
                resolution = float(data['horizontalResolution'])
                rate = float(data['rotationRate'])
                num_points = len(data['linearDepthData'])

                depth_bytes = data['linearDepthData'].tobytes()
                intensity_bytes = data['intensitiesData'].tobytes()

                header = struct.pack('<dffffffI',
                                     self._time_stamp,
                                     math.radians(azi_min),
                                     math.radians(azi_max),
                                     depth_min,
                                     depth_max,
                                     math.radians(resolution),
                                     rate,
                                     num_points)

                self._frame = header + depth_bytes + intensity_bytes
