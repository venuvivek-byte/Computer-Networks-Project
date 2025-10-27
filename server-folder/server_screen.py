import socket
import threading

# Global variables for screen sharing functionality
screen_ports = {}  # client_socket: port
client_ips = {}  # client_socket: ip
username_screen_ports = {}  # port: username
SCREEN_PORT = 20002
screen_presenter = None

# Global socket for UDP broadcasting
screen_sock = None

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

def handle_screen_broadcast():
    while True:
        try:
            data, addr = screen_sock.recvfrom(65536)
            # Send to all clients
            for client_socket, sport in screen_ports.items():
                ip = client_ips[client_socket]
                screen_sock.sendto(data, (ip, sport))
        except Exception as e:
            print(f"[SCREEN BROADCAST ERROR] {e}")

def start_screen_server():
    """
    Starts the screen UDP server.
    """
    global screen_sock
    screen_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    screen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    screen_sock.bind(('0.0.0.0', SCREEN_PORT))
    screen_thread = threading.Thread(target=handle_screen_broadcast, daemon=True)
    screen_thread.start()

def assign_screen_port(client_socket, username):
    """
    Assigns a screen port to a client.
    """
    screen_port = get_next_udp_port()
    screen_ports[client_socket] = screen_port
    username_screen_ports[screen_port] = username
    return screen_port

def remove_screen_client(client_socket):
    """
    Removes a client from screen functionality.
    """
    if client_socket in screen_ports:
        sport = screen_ports[client_socket]
        del screen_ports[client_socket]
        if sport in username_screen_ports:
            del username_screen_ports[sport]

def handle_screen_request(message, client_socket, username):
    """
    Handles screen-related requests.
    """
    global screen_presenter
    from server_chat import broadcast

    if message.startswith("REQ_SCREEN_START"):
        if screen_presenter is None:
            screen_presenter = username
            broadcast(f"SCREEN_START:{username}", client_socket)
        else:
            client_socket.sendall(f"SYS:Screen sharing already in progress by {screen_presenter}\n".encode('utf-8'))

    elif message.startswith("REQ_SCREEN_STOP"):
        if screen_presenter == username:
            screen_presenter = None
            broadcast(f"SCREEN_STOP:{username}", client_socket)