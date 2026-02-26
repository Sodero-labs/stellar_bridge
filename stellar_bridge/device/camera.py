from __future__ import annotations

import struct
from typing import TYPE_CHECKING

import cv2

from isaacsim.sensors.camera import Camera

from .device import WrappedDevice

if TYPE_CHECKING:
    from typing import Dict, List, Tuple
    from numpy import ndarray
    from isaacsim.core.api import SimulationContext
    from pxr.Usd import Prim


class WrappedCamera(WrappedDevice):
    def __new__(cls, sim_context: SimulationContext, path: str, name: str):
        instance = super().__new__(cls)
        resolution = [960, 600]
        device_instance = Camera(prim_path=path, name=name, resolution=resolution)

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
        self._device_instance: Camera

        self._frame = None
        self._device_instance.initialize()
        self._device_instance.attach_annotator(annotator_name="distance_to_image_plane")
        self._time_stamp = 0
        self._current_resolution = [960, 600]

    def destroy(self) -> None:
        self._device_instance.__del__()

    @classmethod
    def is_camera(cls, prim: Prim) -> bool:
        default_cameras = ['/OmniverseKit_Persp', '/OmniverseKit_Front', '/OmniverseKit_Top', '/OmniverseKit_Right']
        if 'focusDistance' in prim.GetPropertyNames() and prim.GetPath() not in default_cameras:
            return True
        return False

    def get_resolution(self) -> Dict[str, int]:
        res = self._device_instance.get_resolution()
        return {"width": res[0], "height": res[1]}

    def set_resolution(self, width: int, height: int) -> None:
        if width > 0 and height > 0:
            self._device_instance.set_resolution((width, height))
            self._current_resolution = [width, height]

    def _compress_image(self, rgb_image: ndarray, quality: int = 90) -> bytes:
        bgr_image = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2BGR)
        success, jpeg_bytes = cv2.imencode(".jpg", bgr_image, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not success:
            raise RuntimeError("Failed to compress image")
        return jpeg_bytes.tobytes()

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
            rgba = self._device_instance.get_rgba()
            depth = self._device_instance.get_depth()

            if len(rgba) > 0:
                rgb = rgba[..., :3]
                time_stamp_data = struct.pack('<d', self._time_stamp)

                rgb_data = self._compress_image(rgb)
                depth_data = depth.tobytes()

                data = time_stamp_data + rgb_data + b'||' + depth_data
                self._frame = data
