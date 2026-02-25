from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import omni.usd

from ..device.device import WrappedDevice
from ..device.articulation import WrappedArticulation
from ..device.camera import WrappedCamera
from ..device.gripper import WrappedGripper
from ..device.lidar import WrappedLidar
from ..device.imu import WrappedIMU
from .interface import MessageHandler

if TYPE_CHECKING:
    from typing import Dict, List, Union, TypeAlias
    from isaacsim.core.api import SimulationContext
    from pxr.Usd import Stage

    ConfigValue: TypeAlias = Dict


class Moderator:
    def __init__(self, sim_context: SimulationContext, host: str, subscribe_port: int, publish_port: int):
        self._logger = logging.getLogger('stellar_bridge')
        self._flag_running = False

        self._simulation_context = sim_context

        self._message_handler = MessageHandler(
            host=host,
            subscribe_port=subscribe_port,
            publish_port=publish_port
        )
        self._message_handler.add_receive_callback('moderator', self._process_data)

        self._device_map: Dict[str, Dict[str, Dict[str, Union[str, bool]]]] = {}
        self._instance_map: Dict[str, WrappedDevice] = {}
        self._deactivate_device_list = []

        self._class_map = {
            'Articulation': WrappedArticulation,
            'Camera': WrappedCamera,
            'Gripper': WrappedGripper,
            'Lidar': WrappedLidar,
            'IMU': WrappedIMU
        }

        self._init_device_map()

    def start(self) -> None:
        self.create_device_instance()
        if not self._message_handler.is_server_running:
            self._message_handler.start_server()
        self._flag_running = True

    def stop(self) -> None:
        self._message_handler.stop_server()
        self._reset_instance_map()
        self._flag_running = False

    def update_device_map(self) -> Dict[str, Dict[str, Dict[str, Union[str, bool]]]]:
        self._init_device_map()
        stage: Stage = omni.usd.get_context().get_stage()

        if not stage:
            return self._device_map

        for prim in stage.Traverse():
            name = str(prim.GetName())
            path = str(prim.GetPath())

            device_type = None
            if WrappedArticulation.is_articulation(prim):
                device_type = 'Articulation'
            elif WrappedCamera.is_camera(prim):
                device_type = 'Camera'
            elif WrappedGripper.is_gripper(prim):
                device_type = 'Gripper'
            elif WrappedLidar.is_lidar(prim):
                device_type = 'Lidar'
            elif WrappedIMU.is_imu(prim):
                device_type = 'IMU'

            if device_type:
                self._logger.info(f"Found {device_type} Instance : {name} at {path}")
                self._device_map[device_type][name] = {
                    'path': path,
                    'enable': name not in self._deactivate_device_list
                }

        return self._device_map

    def create_device_instance(self) -> None:
        for category, item_map in self._device_map.items():
            for name, data in item_map.items():
                if not data.get('enable'):
                    if name in self._instance_map:
                        del self._instance_map[name]
                    continue

                if name in self._instance_map:
                    continue

                path = data.get('path')
                self._logger.info(f'Initializing {category}: {name}')

                instance_class = self._class_map.get(category)
                if instance_class:
                    try:
                        instance = instance_class(sim_context=self._simulation_context, path=path, name=name)
                        if instance:
                            self._instance_map[name] = instance
                        else:
                            self._logger.warning(f"Failed to instantiate {category} at {path}")
                    except Exception as e:
                        self._logger.error(f"Error creating {category} instance {name}: {e}")

    def update_device_enable_status(self, deactivate_device_list: List[str]) -> None:
        self._deactivate_device_list = deactivate_device_list
        for item_map in self._device_map.values():
            for name, data in item_map.items():
                data['enable'] = name not in deactivate_device_list
        self.create_device_instance()

    def get_device_attribute(self, name: str, attr: str) -> Union[ConfigValue, None]:
        if name in self._instance_map:
            instance = self._instance_map[name]
            if attr == 'gains' and isinstance(instance, WrappedArticulation):
                return instance.get_gain_attr()
            elif attr == 'resolution' and isinstance(instance, WrappedCamera):
                return instance.get_resolution()
        return None

    def set_device_attribute(self, name: str, attr: str, value: ConfigValue) -> None:
        if name in self._instance_map:
            instance = self._instance_map[name]
            if attr == 'gain' and isinstance(instance, WrappedArticulation):
                instance.set_gain(value['mode'], value['joint'], value['type'], value['val'])
            elif attr == 'resolution' and isinstance(instance, WrappedCamera):
                instance.set_resolution(value['width'], value['height'])

    def synchronize(self, dt: float) -> None:
        if not self._flag_running:
            return

        for instance in self._instance_map.values():
            try:
                instance.synchronize()
            except Exception as e:
                self._logger.debug(f'Sync error in {instance}: {e}')

        for name, instance in self._instance_map.items():
            try:
                actual_data_list = instance.get_actual()
                if actual_data_list:
                    self._message_handler.send(name, actual_data_list)
            except Exception as e:
                self._logger.error(f"Publish error for {name}: {e}")

    def _process_data(self, data: List[bytes]) -> None:
        try:
            if len(data) < 4:
                return

            name = data[1].decode()
            data_type = data[2].decode()
            payload = data[3]

            device_instance = self._instance_map.get(name)
            if device_instance:
                device_instance.update_target(data_type, payload)
        except Exception as e:
            self._logger.error(f"Data processing error: {e}")

    def _init_device_map(self) -> None:
        self._device_map = {
            'Articulation': {},
            'Camera': {},
            'Gripper': {},
            'Lidar': {},
            'IMU': {}
        }

    def _reset_instance_map(self) -> None:
        for instance in self._instance_map.values():
            instance.destroy()
        self._instance_map = {}
