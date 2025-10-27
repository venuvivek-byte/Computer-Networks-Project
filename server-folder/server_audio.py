import socket
import threading

# Global variables for audio functionality
audio_ports = {}  # client_socket: port
client_ips = {}  # client_socket: ip
username_audio_ports = {}  # port: username
AUDIO_PORT = 20001

# Global socket for UDP broadcasting
audio_sock = None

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

def handle_audio_broadcast():
    while True:
        try:
            data, addr = audio_sock.recvfrom(65536)
            sender_ip, sender_port = addr
            username = username_audio_ports.get(sender_port)
            if username:
                for client_socket, aport in audio_ports.items():
                    if aport != sender_port:
                        ip = client_ips[client_socket]
                        audio_sock.sendto(data, (ip, aport))
        except Exception as e:
            print(f"[AUDIO BROADCAST ERROR] {e}")

def start_audio_server():
    """
    Starts the audio UDP server.
    """
    global audio_sock
    audio_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    audio_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    audio_sock.bind(('0.0.0.0', AUDIO_PORT))
    audio_thread = threading.Thread(target=handle_audio_broadcast, daemon=True)
    audio_thread.start()

def assign_audio_port(client_socket, username):
    """
    Assigns an audio port to a client.
    """
    audio_port = get_next_udp_port()
    audio_ports[client_socket] = audio_port
    username_audio_ports[audio_port] = username
    return audio_port

def remove_audio_client(client_socket):
    """
    Removes a client from audio functionality.
    """
    if client_socket in audio_ports:
        aport = audio_ports[client_socket]
        del audio_ports[client_socket]
        if aport in username_audio_ports:
            del username_audio_ports[aport]

def handle_audio_request(message, client_socket, username):
    """
    Handles audio-related requests.
    """
    from server_chat import broadcast

    if message.startswith("REQ_AUDIO_START"):
        broadcast(f"AUDIO_START:{username}", client_socket)

    elif message.startswith("REQ_AUDIO_STOP"):
        broadcast(f"AUDIO_STOP:{username}", client_socket)