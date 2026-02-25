# Stellar Bridge for Isaac Sim

**Stellar Bridge** is a lightweight extension for NVIDIA Omniverse Isaac Sim that functions as a network gateway. It establishes a ZeroMQ (ZMQ) server within the simulation environment, enabling external applications to control Articulations and retrieve sensor data over TCP/IP.

While originally developed as the simulation interface for **Stellar X** (Sodero's motion controller), this extension is architecture-neutral. It provides a raw binary interface that allows developers to decouple control logic from the simulation loop, facilitating remote hardware-in-the-loop (HIL) testing and multi-agent control without the overhead of heavy middleware.

## Core Architecture

Stellar Bridge operates as a "Moderator" between the Isaac Sim physics engine and external networks.

* **Internal Binding:** It wraps Isaac Sim's USD APIs (Articulation, Camera, LiDAR, IMU) to handle physics stepping and data extraction.
* **External Interface:** It manages two ZeroMQ sockets (Publisher/Subscriber) to exchange binary packets with external clients.

This design allows the control algorithm to run on a separate process or machine, sending target commands to the bridge, which then actuates the robot in the simulation.

## Use Cases

### 1. General Purpose Remote Control
For general developers and researchers, Stellar Bridge serves as a generic TCP/IP interface for Isaac Sim.
* **Language Agnostic:** Robots can be controlled using Python, C++, MATLAB, or any environment supporting ZeroMQ.
* **Networked Simulation:** Computationally intensive tasks (e.g., Reinforcement Learning, Motion Planning) can be offloaded to a separate server while Isaac Sim handles rendering and physics.
* **Simple Implementation:** The protocol uses a fixed binary structure, offering a lower barrier to entry compared to full ROS/ROS2 bridges for basic kinematic control.

### 2. Integration with Stellar X
For users of the **Stellar X** controller, this extension acts as the designated Simulation Endpoint.
* **Simulation Mode:** When switched to Simulation Mode, Stellar X redirects its output from the physical EtherCAT bus to the Stellar Bridge network address.
* **Ideal Joint Abstraction:** The Stellar X controller processes hardware-specific parameters (gear ratios, encoder resolutions, link inertia) internally. It then transmits the calculated **ideal joint positions** to Isaac Sim. This allows users to validate motion profiles and kinematics in simulation using the exact same controller logic intended for the physical robot.

## Network Configuration

The extension initializes two ZMQ sockets by default. Port numbers can be modified in `scripts/config.py`.

| Component | Default Port | Protocol | Description |
| :--- | :--- | :--- | :--- |
| **Command Server** | `53333` | SUB | Receives target control commands (Position, Velocity, Torque). |
| **Status Server** | `53334` | PUB | Broadcasts robot status and sensor data (Joint States, RGB, Depth, LiDAR). |

## Protocol Specification

The bridge communicates using raw binary packets to ensure low latency. All data is Little Endian.

### Command Packet (Client to Bridge)
**Topic:** `TM/<RobotName>`
**Identifier:** `target_bundle`

| Data | Type | Count | Description |
| :--- | :--- | :--- | :--- |
| Target Positions | Float | 7 | Target joint angles (rad) |
| Target Velocities | Float | 7 | Target joint velocities (rad/s) |
| Target Torques | Float | 7 | Target joint efforts (Nm) |
| Mode | Byte | 1 | 0: Position, 1: Velocity, 2: Torque |
| Servo State | Byte | 1 | 1: On, 0: Off |
| Timestamp | Double | 1 | Client-side timestamp |

### Status Packet (Bridge to Client)
**Topic:** `TM/<RobotName>`
**Identifier:** `joint_status`

| Data | Type | Count | Description |
| :--- | :--- | :--- | :--- |
| Sim Time | Double | 1 | Current simulation time |
| Actual Positions | Double | N | Current joint angles (rad) |
| Actual Velocities | Double | N | Current joint velocities (rad/s) |
| Actual Torques | Double | N | Measured joint efforts (Nm) |

*Note: N is the number of degrees of freedom (DOF) of the target robot.*
