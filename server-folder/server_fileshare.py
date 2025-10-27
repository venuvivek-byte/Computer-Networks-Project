import socket
import threading
import os

# Configuration
SERVER_FILES_DIR = "SERVER_FILES"
FILE_PORT_START = 9091
port_lock = threading.Lock()
next_file_port = FILE_PORT_START

# Global variables for file sharing
uploaded_files = {}  # {filename: (filesize, uploader)}
lock = threading.Lock()

if not os.path.exists(SERVER_FILES_DIR):
    os.makedirs(SERVER_FILES_DIR)

def get_next_available_port():
    """
    Finds and returns the next available port for a file transfer.
    Attempts to verify the port is actually free.
    """
    global next_file_port
    with port_lock:
        for _ in range(100):  # Try up to 100 ports
            port = next_file_port
            next_file_port += 1
            if next_file_port > 9200:
                next_file_port = FILE_PORT_START

            # Test if port is actually available
            try:
                test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                test_socket.settimeout(0.1)
                result = test_socket.connect_ex(('0.0.0.0', port))
                test_socket.close()
                if result != 0:  # Port is available
                    return port
            except:
                continue
        raise RuntimeError("No available ports found")

def send_file_list(client_socket):
    """
    Sends the current list of available files to a single client.
    """
    with lock:
        if not uploaded_files:
            client_socket.sendall(b"FILE_LIST:EMPTY\n")
            return

        file_list_str = ",".join([
            f"{fname}:{meta[0]}:{meta[1]}" for fname, meta in uploaded_files.items()
        ])
    client_socket.sendall(f"FILE_LIST:{file_list_str}\n".encode('utf-8'))

def handle_file_receive(data_socket, filename, filesize, username):
    """
    Handles a file upload in a new thread.
    """
    try:
        filepath = os.path.join(SERVER_FILES_DIR, filename)

        # Check if file already exists and handle filename
        base_name, ext = os.path.splitext(filename)
        counter = 1
        while os.path.exists(filepath):
            new_filename = f"{base_name}_{counter}{ext}"
            filepath = os.path.join(SERVER_FILES_DIR, new_filename)
            filename = new_filename
            counter += 1

        received_bytes = 0
        with open(filepath, 'wb') as f:
            while received_bytes < filesize:
                bytes_to_read = min(4096, filesize - received_bytes)
                if filesize == 0:  # Handle zero-byte file
                    break
                chunk = data_socket.recv(bytes_to_read)
                if not chunk:
                    raise ConnectionError("Client disconnected during file transfer.")

                f.write(chunk)
                received_bytes += len(chunk)

        print(f"[FILE] Received {filename} from {username}")

        # Update file list and broadcast to all
        with lock:
            uploaded_files[filename] = (filesize, username)

        from server_chat import broadcast
        broadcast(f"NEW_FILE:{filename}:{filesize}:{username}")

    except Exception as e:
        print(f"[FILE UPLOAD ERROR] Failed to receive {filename}: {e}")
    finally:
        data_socket.close()
        print(f"[FILE] Upload session for {filename} closed.")

def start_upload_session(client_socket, filename, filesize, username):
    """
    Starts a new upload session by opening a temporary port.
    """
    try:
        upload_port = get_next_available_port()

        upload_server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        upload_server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        upload_server_socket.bind(('0.0.0.0', upload_port))
        upload_server_socket.listen(1)

        # Tell the client to connect to this new port
        client_socket.sendall(f"OK_UPLOAD:{filename}:{upload_port}\n".encode('utf-8'))

        upload_server_socket.settimeout(10.0)
        data_socket, addr = upload_server_socket.accept()
        print(f"[FILE] Client {username} connected for upload on port {upload_port}")

        threading.Thread(target=handle_file_receive,
                          args=(data_socket, filename, filesize, username),
                          daemon=True).start()

    except socket.timeout:
        print(f"[FILE UPLOAD ERROR] Client {username} did not connect for upload in time.")
    except Exception as e:
        print(f"[FILE UPLOAD ERROR] {e}")
    finally:
        upload_server_socket.close()

def handle_file_send(data_socket, filename, username):
    """
    Handles sending a file in a new thread.
    """
    try:
        filepath = os.path.join(SERVER_FILES_DIR, filename)

        if not os.path.exists(filepath):
            raise FileNotFoundError(f"{filename} not on server.")

        with open(filepath, 'rb') as f:
            while True:
                chunk = f.read(4096)
                if not chunk:
                    break  # End of file
                data_socket.sendall(chunk)

        print(f"[FILE SEND] Sent {filename} to {username}")

    except Exception as e:
        print(f"[FILE SEND ERROR] Failed to send {filename}: {e}")
    finally:
        data_socket.close()
        print(f"[FILE] Download session for {filename} closed.")

def start_download_session(client_socket, filename, username):
    """
    Starts a new download session by opening a temporary port.
    """
    if filename not in uploaded_files:
        client_socket.sendall(f"ERR:File not found: {filename}\n".encode('utf-8'))
        return

    try:
        filesize = uploaded_files[filename][0]

        download_port = get_next_available_port()

        download_server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        download_server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        download_server_socket.bind(('0.0.0.0', download_port))
        download_server_socket.listen(1)

        # Tell client to connect
        client_socket.sendall(f"OK_DOWNLOAD:{filename}:{filesize}:{download_port}\n".encode('utf-8'))

        download_server_socket.settimeout(10.0)
        data_socket, addr = download_server_socket.accept()
        print(f"[FILE] Client {username} connected for download on port {download_port}")

        threading.Thread(target=handle_file_send,
                          args=(data_socket, filename, username),
                          daemon=True).start()

    except socket.timeout:
        print(f"[FILE DOWNLOAD ERROR] Client {username} did not connect for download in time.")
    except Exception as e:
        print(f"[FILE DOWNLOAD ERROR] {e}")
    finally:
        download_server_socket.close()

def handle_file_request(message, client_socket, username):
    """
    Handles file-related requests from clients.
    """
    if message.startswith("REQ_UPLOAD:"):
        parts = message.split(':', 3)
        if len(parts) == 3:
            _, filename, filesize_str = parts
            print(f"[FILE] {username} wants to upload {filename} ({filesize_str} bytes)")
            start_upload_session(client_socket, filename, int(filesize_str), username)

    elif message.startswith("REQ_DOWNLOAD:"):
        filename = message[13:]
        print(f"[FILE] {username} wants to download {filename}")
        start_download_session(client_socket, filename, username)