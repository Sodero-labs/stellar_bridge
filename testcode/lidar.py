"""
Stellar Bridge Client Example for LiDAR (Binary Protocol)

This script implements the exact protocol used in ZMQLidarDriver.
It handles Single-Frame messages with '||' delimiters and specific struct headers.

Protocol Structure:
 [Topic] || [Header(36B)] [Ranges(Float32...)] [Intensities(UInt8...)]
 Header: TS(d), Azimuth(ff), Depth(ff), Res(f), Rate(f), Count(I)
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
LIDAR_NAME = "Example_Rotary_2D"
TOPIC_FILTER = f"TM/{LIDAR_NAME}/frame"

def parse_lidar_msg(msg):
    """
    Parses the binary LiDAR payload.
    Returns: (ranges, intensities, timestamp, metadata_dict)
    """
    header_idx = msg.find(b'||')
    if header_idx == -1:
        return None

    # Skip '||' (2 bytes)
    payload = msg[header_idx + 2:]
    HEADER_SIZE = 36
    
    if len(payload) < HEADER_SIZE:
        return None

    # Unpack Header
    # <dffffffI : double(1), float(6), uint(1) = 8 + 24 + 4 = 36 bytes
    unpacked = struct.unpack('<dffffffI', payload[:HEADER_SIZE])
    
    ts = unpacked[0]
    meta = {
        'azimuth_range': (unpacked[1], unpacked[2]),
        'depth_range': (unpacked[3], unpacked[4]),
        'resolution': unpacked[5],
        'rotation_rate': unpacked[6]
    }
    num_points = unpacked[7]

    # Calculate Data offsets
    depth_end = HEADER_SIZE + (num_points * 4) # 4 bytes per float
    intensity_end = depth_end + num_points     # 1 byte per uint8

    ranges = np.zeros(0, dtype=np.float32)
    intensities = np.zeros(0, dtype=np.uint8)

    if len(payload) >= intensity_end:
        ranges = np.frombuffer(payload[HEADER_SIZE:depth_end], dtype=np.float32)
        intensities = np.frombuffer(payload[depth_end:intensity_end], dtype=np.uint8)
    
    return ranges, intensities, ts, meta

def main():
    print(f"[INFO] Initializing LiDAR Client for {TOPIC_FILTER}...")

    context = zmq.Context()
    sub_socket = context.socket(zmq.SUB)
    sub_socket.connect(f"tcp://{REMOTE_IP}:{SUB_PORT}")
    sub_socket.setsockopt_string(zmq.SUBSCRIBE, TOPIC_FILTER)

    print(f"[INFO] Connected. Waiting for scans...")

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
                ranges, intens, ts, meta = parse_lidar_msg(last_msg)
                
                if ranges is not None and ranges.size > 0:
                     min_d = np.min(ranges)
                     max_d = np.max(ranges)
                     avg_d = np.mean(ranges)
                     count = ranges.size
                     
                     sys.stdout.write(f"\r[LiDAR] TS:{ts:.3f} | Pts:{count} | "
                                      f"Rng:{min_d:.2f}~{max_d:.2f}m")
                     sys.stdout.flush()

    except KeyboardInterrupt:
        print("\n[INFO] Interrupted.")
    finally:
        sub_socket.close()
        context.term()

if __name__ == "__main__":
    main()