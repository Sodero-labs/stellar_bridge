"""
Stellar Bridge Client Example for RGB Camera (Binary Protocol)

This script implements the exact protocol used in ZMQCameraDriver.
It handles Single-Frame messages with '||' delimiters and manual queue draining.

Protocol Structure:
 [Topic string] || [Timestamp(8B)] [RGB Data...] [Depth Data(Float32...)]
"""

import zmq
import numpy as np
import cv2
import struct
import sys

# ------------------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------------------
REMOTE_IP = "127.0.0.1"
SUB_PORT = 53334
CAMERA_NAME = "realsense_camera"
TOPIC_FILTER = f"TM/{CAMERA_NAME}/frame"

# Image Settings (Must match Server)
IMG_WIDTH = 960
IMG_HEIGHT = 600

def parse_camera_msg(msg, width, height):
    """
    Parses the binary payload identical to ZMQCameraDriver.
    Structure: Topic || Timestamp(double) + RGB_Bytes + Depth_Floats
    """
    topic_delimiter = b'||'
    header_idx = msg.find(topic_delimiter)
    if header_idx == -1:
        return None, None

    # Extract Payload
    payload = msg[header_idx + len(topic_delimiter):]
    
    # Calculate Sizes
    # Payload = Timestamp(8) + RGB(?) + Depth(W*H*4)
    depth_len = width * height * 4
    min_size = 8 + depth_len
    
    if len(payload) <= min_size:
        return None, None

    # Parse Timestamp
    ts = struct.unpack('<d', payload[:8])[0]

    # Split RGB and Depth
    # RGB is in the middle: [8 : -depth_len]
    depth_data = payload[-depth_len:]
    rgb_chunk = payload[8 : -depth_len]

    # Special handling for trailing delimiter (from user's logic)
    if rgb_chunk.endswith(b'||'):
        rgb_chunk = rgb_chunk[:-2]

    # Decode RGB
    np_arr = np.frombuffer(rgb_chunk, np.uint8)
    frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    
    # Optional: Parse Depth if needed
    # depth_buf = np.frombuffer(depth_data, dtype=np.float32)
    # depth_img = depth_buf.reshape((height, width))

    return frame, ts

def main():
    print(f"[INFO] Initializing Camera Client for {TOPIC_FILTER}...")

    context = zmq.Context()
    sub_socket = context.socket(zmq.SUB)
    sub_socket.connect(f"tcp://{REMOTE_IP}:{SUB_PORT}")
    sub_socket.setsockopt_string(zmq.SUBSCRIBE, TOPIC_FILTER)

    print(f"[INFO] Connected. Press 'q' to exit.")

    try:
        while True:
            # ------------------------------------------------------------------
            # Manual Drain Queue Logic (zmq.NOBLOCK)
            # ------------------------------------------------------------------
            # Fetches the absolute latest message, discarding older ones.
            last_msg = None
            while True:
                try:
                    last_msg = sub_socket.recv(flags=zmq.NOBLOCK)
                except zmq.Again:
                    break
            
            # Process only if we have a new message
            if last_msg is not None:
                frame, ts = parse_camera_msg(last_msg, IMG_WIDTH, IMG_HEIGHT)
                
                if frame is not None:
                    # Visualization
                    info_text = f"TS: {ts:.3f}"
                    cv2.putText(frame, info_text, (10, 30), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                    cv2.imshow(f"Camera: {CAMERA_NAME}", frame)
                else:
                    sys.stdout.write("\r[WARN] Failed to decode frame.")
                    sys.stdout.flush()

            # Exit condition
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except KeyboardInterrupt:
        print("\n[INFO] Interrupted.")
    finally:
        sub_socket.close()
        context.term()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()