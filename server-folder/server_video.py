import socket
import threading

# Global variables for video functionality
video_ports = {}  # client_socket: port
client_ips = {}  # client_socket: ip
username_video_ports = {}  # port: username
VIDEO_PORT = 20000

# Global socket for UDP broadcasting
video_sock = None

def get_next_udp_port():
    """
    Finds and returns the next available UDP port.
    """
    global next_file_port
    from server_fileshare import port_lock, FILE_PORT_START
    with port_lock:
        for _ in range(100):
            port = next_file_port
            next_file_port += 1
            if next_file_port > 9200:
                next_file_port = FILE_PORT_START

            try:
                test_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                test_socket.bind(('0.0.0.0', port))
                test_socket.close()
                return port
            except:
                continue
        raise RuntimeError("No available UDP ports found")

def handle_video_broadcast():
    while True:
        try:
            data, addr = video_sock.recvfrom(65536)
            sender_ip, sender_port = addr
            username = username_video_ports.get(sender_port)
            if username:
                for client_socket, vport in video_ports.items():
                    if vport != sender_port:
                        ip = client_ips[client_socket]
                        video_sock.sendto(data, (ip, vport))
        except Exception as e:
            print(f"[VIDEO BROADCAST ERROR] {e}")

def start_video_server():
    """
    Starts the video UDP server.
    """
    global video_sock
    video_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    video_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    video_sock.bind(('0.0.0.0', VIDEO_PORT))
    video_thread = threading.Thread(target=handle_video_broadcast, daemon=True)
    video_thread.start()

def assign_video_port(client_socket, username):
    """
    Assigns a video port to a client.
    """
    video_port = get_next_udp_port()
    video_ports[client_socket] = video_port
    username_video_ports[video_port] = username
    return video_port

def remove_video_client(client_socket):
    """
    Removes a client from video functionality.
    """
    if client_socket in video_ports:
        vport = video_ports[client_socket]
        del video_ports[client_socket]
        if vport in username_video_ports:
            del username_video_ports[vport]

def handle_video_request(message, client_socket, username):
    """
    Handles video-related requests.
    """
    from server_chat import broadcast

    if message.startswith("REQ_VIDEO_START"):
        broadcast(f"VIDEO_START:{username}", client_socket)

    elif message.startswith("REQ_VIDEO_STOP"):
        broadcast(f"VIDEO_STOP:{username}", client_socket)