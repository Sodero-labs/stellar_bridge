"""
Stellar Bridge Client Example for IMU (Binary Protocol)

This script implements the exact protocol used in ZMQImuDriver.
It handles Single-Frame messages with '||' delimiters and supports both
float32 (48 bytes) and float64 (88 bytes) payloads.

Protocol Structure:
 [Topic] || [Timestamp] [LinAcc(3)] [AngVel(3)] [Orientation(4)]
"""

import zmq
import numpy as np
import struct
import sys

# ------------------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------------------
REMOTE_IP = "127.0.0.1"
SUB_PORT = 53334
IMU_NAME = "Imu_Sensor"
TOPIC_FILTER = f"TM/{IMU_NAME}/frame"

def parse_imu_msg(msg):
    """
    Parses the binary IMU payload.
    Supports dynamic precision check (Double vs Float).
    """
    header_idx = msg.find(b'||')
    if header_idx == -1:
        return None

    payload = msg[header_idx + 2:]
    
    data = {
        'ts': 0.0,
        'lin_acc': np.zeros(3),
        'ang_vel': np.zeros(3),
        'orientation': np.array([0,0,0,1])
    }

    try:
        # Case 1: Float32 Packet (Total 48 bytes)
        # Struct: <d (8) + 3f (12) + 3f (12) + 4f (16) = 48
        if len(payload) == 48:
            unpacked = struct.unpack('<d3f3f4f', payload)
            data['ts'] = unpacked[0]
            data['lin_acc'] = np.array(unpacked[1:4])
            data['ang_vel'] = np.array(unpacked[4:7])
            data['orientation'] = np.array(unpacked[7:11])
            return data

        # Case 2: Float64 Packet (Total 88 bytes)
        # Struct: <d (8) + 3d (24) + 3d (24) + 4d (32) = 88
        elif len(payload) == 88:
            unpacked = struct.unpack('<d3d3d4d', payload)
            data['ts'] = unpacked[0]
            data['lin_acc'] = np.array(unpacked[1:4], dtype=np.float32)
            data['ang_vel'] = np.array(unpacked[4:7], dtype=np.float32)
            data['orientation'] = np.array(unpacked[7:11], dtype=np.float32)
            return data

    except Exception:
        pass
        
    return None

def main():
    print(f"[INFO] Initializing IMU Client for {TOPIC_FILTER}...")

    context = zmq.Context()
    sub_socket = context.socket(zmq.SUB)
    sub_socket.connect(f"tcp://{REMOTE_IP}:{SUB_PORT}")
    sub_socket.setsockopt_string(zmq.SUBSCRIBE, TOPIC_FILTER)

    print(f"[INFO] Connected. Listening for data...")

    try:
        while True:
            # ------------------------------------------------------------------
            # Manual Drain Queue Logic
            # ------------------------------------------------------------------
            last_msg = None
            while True:
                try:
                    last_msg = sub_socket.recv(flags=zmq.NOBLOCK)
                except zmq.Again:
                    break
            
            if last_msg is not None:
                data = parse_imu_msg(last_msg)
                
                if data:
                    acc = data['lin_acc']
                    gyro = data['ang_vel']
                    ts = data['ts']
                    
                    sys.stdout.write(f"\r[IMU] TS:{ts:.3f} | "
                                     f"Acc:({acc[0]:.2f}, {acc[1]:.2f}, {acc[2]:.2f}) | "
                                     f"Gyr:({gyro[0]:.2f}, {gyro[1]:.2f}, {gyro[2]:.2f})")
                    sys.stdout.flush()

    except KeyboardInterrupt:
        print("\n[INFO] Interrupted.")
    finally:
        sub_socket.close()
        context.term()

if __name__ == "__main__":
    main()