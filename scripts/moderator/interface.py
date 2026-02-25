from __future__ import annotations

import threading
from typing import TYPE_CHECKING
import logging
import zmq

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import List, Tuple


class MessageHandler:
    def __init__(
        self,
        *,
        host: str,
        subscribe_port: int,
        publish_port: int,
    ):
        self.logger = logging.getLogger('stellar_bridge')

        self._host = host
        self._subscribe_port = subscribe_port
        self._publish_port = publish_port

        self._server_thread: threading.Thread | None = None
        self._flag_stop = False
        self._is_server_running = False

        self._callback_map = {}

        self._subscribe_context = None
        self._subscribe_socket = None
        self._publish_socket = None
        self._lock = threading.Lock()

    @property
    def is_server_running(self):
        return self._is_server_running

    def _receive(self) -> None:
        poller = zmq.Poller()
        if self._subscribe_socket:
            poller.register(self._subscribe_socket, zmq.POLLIN)

        while not self._flag_stop:
            try:
                socks = dict(poller.poll(50))
                if self._subscribe_socket in socks and socks[self._subscribe_socket] == zmq.POLLIN:
                    data = self._subscribe_socket.recv_multipart()

                    with self._lock:
                        callbacks = list(self._callback_map.values())

                    for callback in callbacks:
                        try:
                            callback(data)
                        except Exception as e:
                            self.logger.error(f"Callback execution failed: {e}")

            except zmq.ZMQError as e:
                if not self._flag_stop:
                    self.logger.error(f"ZMQ Receive Loop Error: {e}")
            except Exception as e:
                if not self._flag_stop:
                    self.logger.error(f"Unexpected error in receive loop: {e}")

    def add_receive_callback(self, name: str, callback: Callable[[bytes], None]):
        with self._lock:
            self._callback_map[name] = callback

    def remove_receive_callback(self, name: str) -> None:
        with self._lock:
            if name in self._callback_map:
                del self._callback_map[name]

    def clear_receive_callback(self) -> None:
        with self._lock:
            self._callback_map.clear()

    def send(self, name: str, data_list: List[Tuple[str, bytes]]) -> None:
        if not self._is_server_running or not self._publish_socket:
            return

        topic = b'TM/'
        divider = b'||'

        if data_list:
            for data_type, data in data_list:
                try:
                    if data is not None:
                        frame = topic + name.encode() + b'/' + data_type.encode() + divider + data
                        self._publish_socket.send(frame, flags=zmq.NOBLOCK)
                except zmq.Again:
                    pass
                except Exception as e:
                    self.logger.warning(f'Send failed for {name}: {e}')

    def start_server(self) -> bool:
        if self._is_server_running:
            self.logger.warning("Server is already running.")
            return True

        self.logger.info("Starting Moderator Network Interface...")
        self._flag_stop = False
        try:
            self._subscribe_context = zmq.Context()

            self._subscribe_socket = self._subscribe_context.socket(zmq.SUB)
            self._subscribe_socket.setsockopt(zmq.RCVHWM, 500)
            self._subscribe_socket.bind(f"tcp://{self._host}:{self._subscribe_port}")
            self._subscribe_socket.setsockopt_string(zmq.SUBSCRIBE, 'TM/')

            self._publish_socket = self._subscribe_context.socket(zmq.PUB)
            self._publish_socket.setsockopt(zmq.SNDHWM, 50)
            self._publish_socket.bind(f"tcp://{self._host}:{self._publish_port}")

            self._server_thread = threading.Thread(target=self._receive, daemon=True, name="StellarBridgeZMQ")
            self._server_thread.start()

            self._is_server_running = True
            self.logger.info(f"Stellar Bridge Online | SUB: {self._subscribe_port} | PUB: {self._publish_port}")
            return True
        except Exception as e:
            self.logger.critical(f"Failed to start network server: {e}")
            self.stop_server()
            return False

    def stop_server(self) -> bool:
        self.logger.info("Stopping Moderator Network Interface...")
        self._flag_stop = True
        self._is_server_running = False

        if self._server_thread and self._server_thread.is_alive():
            self._server_thread.join(timeout=1.0)

        try:
            if self._subscribe_socket:
                self._subscribe_socket.close(linger=0)
            if self._publish_socket:
                self._publish_socket.close(linger=0)
            if self._subscribe_context:
                self._subscribe_context.term()
        except Exception as e:
            self.logger.warning(f"Error during socket cleanup: {e}")

        self._subscribe_socket = None
        self._publish_socket = None
        self._subscribe_context = None

        self.logger.info("Network Interface Stopped")
        return True
