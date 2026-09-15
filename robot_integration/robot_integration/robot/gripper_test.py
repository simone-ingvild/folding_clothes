import socket
import time


ROBOT_IP = "192.168.1.101"
ROBOT_PORT = 30002


def send_urscript(script):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(5.0)

        print(f"Connecting to UR5e at {ROBOT_IP}:{ROBOT_PORT}...")
        sock.connect((ROBOT_IP, ROBOT_PORT))
        print("Connected.")

        sock.sendall(script.encode("utf-8"))
        sock.shutdown(socket.SHUT_WR)

        print("URScript sent.")
        time.sleep(3)


def main():

    script = """
sec communication_test():
    popup("Python script received")
    textmsg("Python script received")
end
"""

    send_urscript(script)


if __name__ == "__main__":
    main()