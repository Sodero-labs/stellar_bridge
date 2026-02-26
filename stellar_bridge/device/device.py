from abc import ABC, abstractmethod
from typing import List, Tuple


class WrappedDevice(ABC):
    @abstractmethod
    def destroy(self) -> None:
        pass

    @abstractmethod
    def update_target(self, data_type: str, data: bytes) -> None:
        pass

    @abstractmethod
    def get_actual(self) -> List[Tuple[str, bytes]]:
        pass

    @abstractmethod
    def synchronize(self) -> None:
        pass
