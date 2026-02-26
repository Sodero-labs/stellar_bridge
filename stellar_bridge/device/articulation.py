from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from isaacsim.core.prims import Articulation
from isaacsim.core.utils.types import ArticulationActions

from .device import WrappedDevice

if TYPE_CHECKING:
    from typing import Dict, List, Tuple, TypeAlias
    from numpy import ndarray
    from isaacsim.core.api import SimulationContext
    from pxr.Usd import Prim

    ConfigValue: TypeAlias = Dict


class WrappedArticulation(WrappedDevice):
    def __new__(cls, sim_context: SimulationContext, path: str, name: str):
        instance = super().__new__(cls)
        device_instance = Articulation(path, name=name)

        if device_instance:
            instance._simulation_context = sim_context
            instance._name = name
            instance._device_instance = device_instance
            instance._number_of_joints = device_instance.num_dof
            instance._joint_names = device_instance.dof_names
            return instance
        else:
            return None

    def __init__(self, *args, **kwargs):
        self._simulation_context: SimulationContext
        self._name: str
        self._device_instance: Articulation
        self._number_of_joints: int
        self._joint_names: List[str]

        self._target_q = None
        self._target_qdot = None
        self._target_t = None
        self._mode_of_operation = None
        self._servo_on_state = False

        self._actual_q = None
        self._actual_qdot = None
        self._actual_t = None
        self._time_stamp = 0

        self._gain_settings = self._create_gain_settings(self._number_of_joints)

        self._last_gain_mode = None
        self._last_kps = None
        self._last_kds = None
        self._prev_time = 0.0
        self._prev_q = None

    def destroy(self) -> None:
        self._device_instance.__del__()

    @classmethod
    def is_articulation(cls, prim: Prim) -> bool:
        if prim.HasAttribute('physxArticulation:articulationEnabled'):
            return True
        return False

    @staticmethod
    def _create_gain_settings(num_joints: int) -> Dict[str, List[float]]:
        return {
            "position": ([10000000.0] * num_joints, [1000000.0] * num_joints),
            "velocity": ([0.0] * num_joints, [10000.0] * num_joints),
            "torque": ([0.0] * num_joints, [5000.0] * num_joints),
        }

    def get_gain_attr(self) -> Dict[str, ConfigValue]:
        return {"settings": self._gain_settings, "joints": self._joint_names}

    def get_joint_names(self) -> List[str]:
        return self._joint_names

    def get_gains(self) -> Dict[str, List[float]]:
        return self._gain_settings

    def set_gain(self, mode: str, joint_idx: int, type_: str, value: float) -> None:
        if mode in self._gain_settings:
            kps, kds = self._gain_settings[mode]
            if 0 <= joint_idx < self._number_of_joints:
                if type_ == 'kp':
                    kps[joint_idx] = value
                elif type_ == 'kd':
                    kds[joint_idx] = value
                self._last_kps = None

    def update_target(self, data_type: str, data: bytes) -> None:
        if data_type == 'target_q':
            self._target_q = np.frombuffer(data, dtype=np.float32)
        elif data_type == 'target_qdot':
            self._target_qdot = np.frombuffer(data, dtype=np.float32)
        elif data_type == 'target_t':
            self._target_t = np.frombuffer(data, dtype=np.float32)
        elif data_type == 'mode_of_operation':
            self._mode_of_operation = data.decode('utf-8')
        elif data_type == 'servo_on_state':
            self._servo_on_state = bool(data[0])

        elif data_type == 'target_bundle':
            MAX_AXES = 7
            NUM_FLOATS = MAX_AXES * 3

            float_part = np.frombuffer(data, dtype=np.float32, count=NUM_FLOATS)
            if float_part.size != NUM_FLOATS:
                return

            float_part = float_part.reshape(3, MAX_AXES)
            q_all = float_part[0]
            qdot_all = float_part[1]
            tau_all = float_part[2]

            float_bytes = NUM_FLOATS * 4
            expected_min_len = float_bytes + 10
            if len(data) < expected_min_len:
                return

            mode_code = data[float_bytes]
            servo_on = data[float_bytes + 1]

            n = min(self._number_of_joints, MAX_AXES)

            self._target_q = q_all[:n].copy()
            self._target_qdot = qdot_all[:n].copy()
            self._target_t = tau_all[:n].copy()

            if mode_code == 0:
                self._mode_of_operation = "position"
            elif mode_code == 1:
                self._mode_of_operation = "velocity"
            elif mode_code == 2:
                self._mode_of_operation = "torque"
            else:
                self._mode_of_operation = "unknown"

            self._servo_on_state = bool(servo_on)

    def get_actual(self) -> List[Tuple[str, bytes]]:
        buffer = []
        if self._actual_q is not None and self._actual_qdot is not None:
            positions = list(self._actual_q)
            velocities = list(self._actual_qdot)
            efforts = list(self._actual_t)

            data = np.array([self._time_stamp] + positions + velocities + efforts)
            buffer.append(('joint_status', data.tobytes()))
        return buffer

    def _compute_velocity(self, current_q: ndarray, prev_q: ndarray, dt: float, threshold: float = 1e-6) -> List[float]:
        if dt < threshold or prev_q is None:
            return [0.0] * len(current_q)

        current_arr = np.array(current_q)
        prev_arr = np.array(prev_q)

        diff = current_arr - prev_arr
        diff = (diff + np.pi) % (2 * np.pi) - np.pi

        return (diff / dt).tolist()

    def synchronize(self) -> None:
        device_instance: Articulation = self._device_instance

        if self._mode_of_operation is not None:
            if self._servo_on_state:
                mode = self._mode_of_operation

                if mode in self._gain_settings:
                    kps, kds = self._gain_settings[mode]
                    need_update = False

                    if self._last_gain_mode != mode:
                        need_update = True
                    elif self._last_kps is None or self._last_kds is None:
                        need_update = True
                    else:
                        if (not np.array_equal(self._last_kps, kps) or 
                            not np.array_equal(self._last_kds, kds)):
                            need_update = True

                    if need_update:
                        device_instance.set_gains(kps, kds)
                        self._last_gain_mode = mode
                        self._last_kps = np.array(kps, copy=True)
                        self._last_kds = np.array(kds, copy=True)

                if (self._target_q is not None and
                    self._target_qdot is not None and
                    self._target_t is not None):

                    device_instance.apply_action(
                        ArticulationActions(
                            joint_positions=self._target_q,
                            joint_velocities=self._target_qdot,
                            joint_efforts=self._target_t
                        )
                    )
            else:
                device_instance.apply_action(
                    ArticulationActions(
                        joint_positions=self._target_q,
                        joint_velocities=self._target_qdot,
                        joint_efforts=[0.0] * self._number_of_joints
                    )
                )

        self._time_stamp = self._simulation_context.current_time
        current_time = self._time_stamp
        current_q = device_instance.get_joint_positions()[0]

        dt = current_time - self._prev_time
        computed_velocity = self._compute_velocity(current_q, self._prev_q, dt)

        self._prev_q = current_q
        self._prev_time = current_time

        self._actual_q = current_q
        self._actual_qdot = computed_velocity
        self._actual_t = device_instance.get_measured_joint_efforts()[0]

