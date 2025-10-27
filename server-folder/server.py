import socket
import threading
import os

# Server configuration
HOST = '0.0.0.0'
PORT = 5001

# Import all server modules
import server_chat
import server_fileshare
import server_video
import server_audio
import server_screen

# Share global variables across modules
server_chat.clients = server_chat.clients
server_chat.lock = server_chat.lock
server_fileshare.lock = server_chat.lock
server_fileshare.uploaded_files = server_fileshare.uploaded_files
server_video.video_ports = server_video.video_ports
server_video.client_ips = server_video.client_ips
server_video.username_video_ports = server_video.username_video_ports
server_audio.audio_ports = server_audio.audio_ports
server_audio.client_ips = server_video.client_ips  # Shared
server_audio.username_audio_ports = server_audio.username_audio_ports
server_screen.screen_ports = server_screen.screen_ports
server_screen.client_ips = server_video.client_ips  # Shared
server_screen.username_screen_ports = server_screen.username_screen_ports

def handle_client(client_socket, addr):
    """
    Main handler for text-based commands from a client.
    """
    print(f"[NEW CONNECTION] {addr} connected.")

    try:
        username_raw = client_socket.recv(1024)
        if b'\n' in username_raw:
            username = username_raw.split(b'\n', 1)[0].decode('utf-8').strip()
        else:
            raise ConnectionError("Invalid username format")

        if not username:
            raise ConnectionError("No username received")

        # Add client to chat system
        server_chat.add_client(client_socket, username)

        # Set client IP for media modules
        server_video.client_ips[client_socket] = addr[0]
        server_audio.client_ips[client_socket] = addr[0]
        server_screen.client_ips[client_socket] = addr[0]

        # Assign ports for all media types
        video_port = server_video.assign_video_port(client_socket, username)
        audio_port = server_audio.assign_audio_port(client_socket, username)
        screen_port = server_screen.assign_screen_port(client_socket, username)

        print(f"[USERNAME] {addr} is now known as {username} (video:{video_port}, audio:{audio_port}, screen:{screen_port})")
        server_chat.notify_join(username, client_socket)

        server_fileshare.send_file_list(client_socket)
        client_socket.sendall(f"VIDEO_PORT:{video_port}\nAUDIO_PORT:{audio_port}\nSCREEN_PORT:{screen_port}\n".encode('utf-8'))

    except Exception as e:
        print(f"[ERROR] Failed to get username from {addr}: {e}")
        client_socket.close()
        return

    buffer = b""
    try:
        while True:
            data = client_socket.recv(1024)
            if not data:
                break

            buffer += data

            while b'\n' in buffer:
                message_raw, buffer = buffer.split(b'\n', 1)
                message = message_raw.decode('utf-8').strip()

                if not message:
                    continue

                # Handle chat messages
                if message.startswith("CHAT:"):
                    server_chat.handle_chat_message(message, username, client_socket)

                # Handle file requests
                elif message.startswith("REQ_UPLOAD:") or message.startswith("REQ_DOWNLOAD:"):
                    server_fileshare.handle_file_request(message, client_socket, username)

                # Handle video requests
                elif message.startswith("REQ_VIDEO_START") or message.startswith("REQ_VIDEO_STOP"):
                    server_video.handle_video_request(message, client_socket, username)

                # Handle audio requests
                elif message.startswith("REQ_AUDIO_START") or message.startswith("REQ_AUDIO_STOP"):
                    server_audio.handle_audio_request(message, client_socket, username)

                # Handle screen requests
                elif message.startswith("REQ_SCREEN_START") or message.startswith("REQ_SCREEN_STOP"):
                    server_screen.handle_screen_request(message, client_socket, username)

                else:
                    print(f"[WARN] Unknown message format from {username}: {message}")

    except ConnectionResetError:
        print(f"[DISCONNECT] {username} disconnected (reset).")
    except Exception as e:
        print(f"[ERROR] Error with {username}: {e}")

    finally:
        # Clean up client from all modules
        server_chat.remove_client(client_socket)
        server_video.remove_video_client(client_socket)
        server_audio.remove_audio_client(client_socket)
        server_screen.remove_screen_client(client_socket)

        # Remove from shared client_ips
        if client_socket in server_video.client_ips:
            del server_video.client_ips[client_socket]

        client_socket.close()
        print(f"[CONNECTION CLOSED] {addr} ({username})")

def start_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        server.bind((HOST, PORT))
        server.listen(5)
        print(f"[LISTENING] Server is listening on {HOST}:{PORT}")
        print(f"[FILES] Storing files in: {os.path.abspath(server_fileshare.SERVER_FILES_DIR)}")

        # Start all UDP servers
        server_video.start_video_server()
        server_audio.start_audio_server()
        server_screen.start_screen_server()

        while True:
            try:
                client_socket, addr = server.accept()
                thread = threading.Thread(target=handle_client, args=(client_socket, addr))
                thread.daemon = True
                thread.start()
            except socket.error as e:
                print(f"[ERROR] Socket accept error: {e}")
                continue

    except KeyboardInterrupt:
        print("\n[SHUTTING DOWN] Server is shutting down...")
    except Exception as e:
        print(f"[CRITICAL ERROR] Server error: {e}")
    finally:
        # Clean up all client connections
        with server_chat.lock:
            for client_socket in list(server_chat.clients.keys()):
                try:
                    client_socket.close()
                except:
                    pass
            server_chat.clients.clear()

        try:
            server.shutdown(socket.SHUT_RDWR)
        except:
            pass
        finally:
            server.close()
        print("[SERVER] Server closed.")

if __name__ == "__main__":
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        print(f"--- Your LAN IP is: {s.getsockname()[0]} ---")
        s.close()
    except Exception:
        print("--- Could not detect LAN IP. Use 'ipconfig' or 'ifconfig' ---")

    start_server()