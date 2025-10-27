import threading

# Global variables for chat functionality
clients = {}  # {client_socket: username}
lock = threading.Lock()

def broadcast(message, sender_socket=None):
    """
    Broadcasts a message to all clients except the sender.
    """
    with lock:
        for client_socket in list(clients.keys()):
            if client_socket != sender_socket:
                try:
                    client_socket.sendall(message.encode('utf-8') + b'\n')
                except:
                    print(f"[BROADCAST ERROR] Client {clients[client_socket]} disconnected.")
                    client_socket.close()
                    if client_socket in clients:
                        del clients[client_socket]

def handle_chat_message(message, username, client_socket):
    """
    Handles incoming chat messages.
    """
    if message.startswith("CHAT:"):
        chat_content = message[5:]
        full_message = f"USR:{username}:{chat_content}"
        print(f"[CHAT] {username}: {chat_content}")
        broadcast(full_message, client_socket)

def add_client(client_socket, username):
    """
    Adds a client to the chat system.
    """
    with lock:
        clients[client_socket] = username

def remove_client(client_socket):
    """
    Removes a client from the chat system.
    """
    with lock:
        if client_socket in clients:
            username = clients[client_socket]
            del clients[client_socket]
            broadcast(f"SYS:{username} has left the chat!")

def notify_join(username, client_socket):
    """
    Notifies all clients that a user has joined.
    """
    broadcast(f"SYS:{username} has joined the chat!", client_socket)