"""
Stellar Bridge Client Example for SCARA Robot (IS_03_400_BT)

This script demonstrates how to control a robot in Isaac Sim using the Stellar Bridge extension.
It implements the ZeroMQ protocol for real-time control, including:
 - Servo activation/deactivation sequences
 - Trajectory generation (Linear Interpolation)
 - Status feedback parsing
 - Real-time socket options (Low latency configuration)

Target Robot: IS_03_400_BT (4-Axis SCARA)
"""

import zmq
import struct
import time
import numpy as np
import sys

# ------------------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------------------
# Network Configuration
REMOTE_IP = "127.0.0.1"
PUB_PORT = 53333  # Command Port (Client -> Robot)
SUB_PORT = 53334  # Status Port (Robot -> Client)

# Robot & Protocol Configuration
ROBOT_NAME = "IS_03_400_BT"
TOPIC_PREFIX = "TM/"
CMD_IDENTIFIER = b"target_bundle"
STATUS_KEYWORD = b"joint_status"
SEPARATOR = b"||"

# Control Parameters
CONTROL_RATE = 60.0       # Hz
DT = 1.0 / CONTROL_RATE   # Cycle time (approx 0.016s)

# Robot Specifics (SCARA)
MAX_AXES = 7
NUM_JOINTS = 4 

def create_control_packet(target_q, mode=0, servo_on=True):
    """
    Constructs the binary control packet required by Stellar Bridge.
    
    Structure (94 bytes):
      - 21 floats: q[7], qdot[7], tau[7]
      - 1 byte: mode
      - 1 byte: servo_on
      - 8 bytes: timestamp (double)
    """
    q_data = [0.0] * MAX_AXES
    qdot_data = [0.0] * MAX_AXES
    tau_data = [0.0] * MAX_AXES
    
    # Map target positions to the fixed 7-axis array
    for i, val in enumerate(target_q):
        if i < MAX_AXES:
            q_data[i] = float(val)

    payload_values = q_data + qdot_data + tau_data
    timestamp = time.time()
    
    # Pack data: Little Endian (<), 21 floats, 2 uchars, 1 double
    return struct.pack('<21fBBd', *payload_values, mode, int(servo_on), timestamp)

def parse_status_packet(payload):
    """
    Parses the binary status packet received from the robot.
    Format: Double Array [Time(1) + Pos(N) + Vel(N) + Effort(N)]
    """
    expected_count = 1 + (3 * NUM_JOINTS)
    expected_size = expected_count * 8 
    
    if len(payload) != expected_size:
        return None
        
    fmt = f"<{expected_count}d"
    data = struct.unpack(fmt, payload)
    
    return {
        "time": data[0],
        "q": data[1 : 1+NUM_JOINTS]
    }

def print_status(status):
    """Prints the robot status to stdout in a single line."""
    if not status:
        return
    q = status['q']
    # SCARA: J3 is formatted as meters, others as radians
    sys.stdout.write(f"\r[STATUS] Time:{status['time']:.2f} | "
                     f"J1:{q[0]:.3f} J2:{q[1]:.3f} J3:{q[2]:.3f}m J4:{q[3]:.3f}   ")
    sys.stdout.flush()

def main():
    print(f"[INFO] Initializing Client for {ROBOT_NAME}...")

    # --------------------------------------------------------------------------
    # 1. ZMQ Socket Setup
    # --------------------------------------------------------------------------
    context = zmq.Context()

    # [PUB] Command Socket
    # SNDHWM=5: Prevent command buffering during latency (Real-time safety)
    # LINGER=0: Close socket immediately on exit
    pub_socket = context.socket(zmq.PUB)
    pub_socket.setsockopt(zmq.SNDHWM, 5)
    pub_socket.setsockopt(zmq.LINGER, 0)
    pub_socket.connect(f"tcp://{REMOTE_IP}:{PUB_PORT}")

    # [SUB] Status Socket
    # CONFLATE=1: Keep only the latest message (Discard old status)
    # RCVTIMEO=0: Non-blocking receive
    sub_socket = context.socket(zmq.SUB)
    sub_socket.setsockopt(zmq.CONFLATE, 1)
    sub_socket.setsockopt(zmq.RCVTIMEO, 0)
    sub_socket.connect(f"tcp://{REMOTE_IP}:{SUB_PORT}")
    
    # Subscribe to the specific robot topic
    topic_filter = f"{TOPIC_PREFIX}{ROBOT_NAME}"
    sub_socket.setsockopt_string(zmq.SUBSCRIBE, topic_filter)

    print(f"[INFO] Connected to {REMOTE_IP}. Listening for '{topic_filter}'...")

    try:
        # ----------------------------------------------------------------------
        # 2. Servo Activation
        # ----------------------------------------------------------------------
        print("[INFO] Activating Servo...")
        home_pos = [0.0, 0.0, 0.0, 0.0]
        
        # Send Servo-ON signal for a few cycles to ensure state transition
        for _ in range(10):
            payload = create_control_packet(home_pos, servo_on=True)
            pub_socket.send_multipart([
                TOPIC_PREFIX.encode(),
                ROBOT_NAME.encode(),
                CMD_IDENTIFIER,
                payload
            ])
            time.sleep(DT)

        print("[INFO] Servo Active. Executing Trajectory.")

        # ----------------------------------------------------------------------
        # 3. Motion Control Loop (Linear Interpolation)
        # ----------------------------------------------------------------------
        start_pos = np.array(home_pos)
        target_pos = np.array([0.5, -0.5, -0.15, 1.57]) # Target: J3 is -0.15m
        
        duration = 4.0
        total_steps = int(duration * CONTROL_RATE)

        for step in range(total_steps):
            loop_start = time.time()

            # Calculate intermediate target
            alpha = step / total_steps
            current_ref = (1 - alpha) * start_pos + alpha * target_pos
            
            # Send Command
            cmd_payload = create_control_packet(current_ref, servo_on=True)
            pub_socket.send_multipart([
                TOPIC_PREFIX.encode(),
                ROBOT_NAME.encode(),
                CMD_IDENTIFIER,
                cmd_payload
            ])

            # Receive Status
            try:
                msg = sub_socket.recv(flags=zmq.NOBLOCK)
                parts = msg.split(SEPARATOR, 1)
                # Verify header and parse payload
                if len(parts) == 2 and STATUS_KEYWORD in parts[0]:
                    status = parse_status_packet(parts[1])
                    print_status(status)
            except zmq.Again:
                pass 

            # Maintain Loop Timing
            elapsed = time.time() - loop_start
            sleep_time = DT - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

        # ----------------------------------------------------------------------
        # 4. Settling Phase
        # ----------------------------------------------------------------------
        # Hold position for 1.0s to receive the final status feedback
        hold_steps = int(1.0 * CONTROL_RATE)
        
        for _ in range(hold_steps):
            loop_start = time.time()
            
            # Continue sending target position
            cmd_payload = create_control_packet(target_pos, servo_on=True)
            pub_socket.send_multipart([
                TOPIC_PREFIX.encode(),
                ROBOT_NAME.encode(),
                CMD_IDENTIFIER,
                cmd_payload
            ])
            
            try:
                msg = sub_socket.recv(flags=zmq.NOBLOCK)
                parts = msg.split(SEPARATOR, 1)
                if len(parts) == 2 and STATUS_KEYWORD in parts[0]:
                    status = parse_status_packet(parts[1])
                    print_status(status)
            except zmq.Again:
                pass
                
            elapsed = time.time() - loop_start
            sleep_time = DT - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

        print("\n\n[INFO] Motion Complete. Target Reached.")

    except KeyboardInterrupt:
        print("\n[INFO] Operation Interrupted by User.")
        
    finally:
        # ----------------------------------------------------------------------
        # 5. Shutdown Sequence
        # ----------------------------------------------------------------------
        print("[INFO] Deactivating Servo and Closing Connection...")
        
        # Send Servo-OFF signal
        final_payload = create_control_packet(target_pos, servo_on=False)
        for _ in range(5):
            pub_socket.send_multipart([
                TOPIC_PREFIX.encode(),
                ROBOT_NAME.encode(),
                CMD_IDENTIFIER,
                final_payload
            ])
            time.sleep(0.01)

        # Release resources
        pub_socket.close()
        sub_socket.close()
        context.term()
        print("[INFO] Client Terminated.")
        sys.exit(0)

if __name__ == "__main__":
    main()