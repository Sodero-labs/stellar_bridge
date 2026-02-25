# Changelog
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.0.0] - 2026-02-04
### Added
- **Core Architecture**
    - Initial release of Stellar Bridge extension.
    - Implemented high-performance ZeroMQ (ZMQ) Server for bi-directional communication.
    - Added `Moderator` class to synchronize physics stepping with network packets.
- **Device Support**
    - Added `Articulation` control (Position/Velocity/Torque modes).
    - Added `Camera` streaming support (RGB compressed, Depth raw).
    - Added `LiDAR` sensor support (Binary protocol compatibility with ZMQLidarDriver).
    - Added `IMU` sensor support (Linear Acceleration, Angular Velocity, Orientation).
    - Added `Gripper` state monitoring (OmniGraph integration).
- **User Interface**
    - Added **Device Manager** panel for runtime activation/deactivation of devices.
    - Added manual parameter configuration (PID Gains, Camera Resolution) via GUI.
- **Documentation**
    - Added basic protocol overview in README.
    - Included Python client examples (`testcode/`) for Articulation, Camera, LiDAR, and IMU.