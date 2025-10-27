import socket
import threading
import sys
import os
import cv2
import numpy as np
import pyaudio
from PIL import ImageGrab
import time
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                              QTextEdit, QLineEdit, QPushButton, QLabel, QSplitter,
                              QListWidget, QFileDialog, QMessageBox, QProgressDialog, QTabWidget)
from PyQt6.QtCore import pyqtSignal, QObject, Qt, QThread
from PyQt6.QtGui import QPixmap, QImage

# --- NEW: Create local folder for downloads ---
CLIENT_FILES_DIR = "CLIENT_SHARED_FILES"
if not os.path.exists(CLIENT_FILES_DIR):
    os.makedirs(CLIENT_FILES_DIR)

# --- Worker object for file transfers ---
class FileTransferWorker(QObject):
    finished = pyqtSignal(str)
    progress = pyqtSignal(int)
    
    def __init__(self, host, port, mode, filepath, filesize=0):
        super().__init__()
        self.host = host
        self.port = port
        self.mode = mode
        self.filepath = filepath
        self.filesize = filesize
        self.running = True

    def run(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as data_socket:
                data_socket.connect((self.host, self.port))
                
                if self.mode == "UPLOAD":
                    self.run_upload(data_socket)
                elif self.mode == "DOWNLOAD":
                    self.run_download(data_socket)
                    
        except Exception as e:
            self.finished.emit(f"Error: {e}")

    def run_upload(self, data_socket):
        try:
            self.filesize = os.path.getsize(self.filepath)
            sent_bytes = 0
            
            # --- FIX: Handle zero-byte file ---
            if self.filesize == 0:
                self.progress.emit(100)
                if self.running:
                    self.finished.emit("Upload successful! (0 bytes)")
                return

            with open(self.filepath, 'rb') as f:
                while self.running:
                    chunk = f.read(4096)
                    if not chunk:
                        break
                    
                    data_socket.sendall(chunk)
                    sent_bytes += len(chunk)
                    self.progress.emit(int(100 * sent_bytes / self.filesize))
            
            if self.running:
                self.finished.emit("Upload successful!")
        except Exception as e:
            self.finished.emit(f"Upload Error: {e}")

    def run_download(self, data_socket):
        try:
            received_bytes = 0
            
            # --- FIX: Handle zero-byte file ---
            if self.filesize == 0:
                with open(self.filepath, 'wb') as f:
                    pass # Just create the empty file
                self.progress.emit(100)
                if self.running:
                    self.finished.emit(f"Download successful! (0 bytes)\nSaved to\n{self.filepath}")
                return

            with open(self.filepath, 'wb') as f:
                while self.running and (received_bytes < self.filesize):
                    bytes_to_read = min(4096, self.filesize - received_bytes)
                    chunk = data_socket.recv(bytes_to_read)
                    if not chunk:
                        break
                    
                    f.write(chunk)
                    received_bytes += len(chunk)
                    self.progress.emit(int(100 * received_bytes / self.filesize))
            
            if self.running:
                self.finished.emit(f"Download successful! Saved to\n{self.filepath}")
        except Exception as e:
            self.finished.emit(f"Download Error: {e}")

    def stop(self):
        self.running = False


# --- Video Handler ---
class VideoHandler(QObject):
    new_frame = pyqtSignal(str, object)

    def __init__(self, server_host, port, server_video_port):
        super().__init__()
        self.server_host = server_host
        self.port = port
        self.server_video_port = server_video_port
        self.running = False
        self.receive_running = False
        self.cap = None
        self.sock_send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_send.bind(('0.0.0.0', self.port))
        self.sock_recv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_recv.bind(('0.0.0.0', self.port))

    def start_capture(self, username):
        if self.running:
            return
        self.running = True
        self.username = username
        self.cap = cv2.VideoCapture(0)
        self.capture_thread = threading.Thread(target=self.capture_loop, daemon=True)
        self.capture_thread.start()

    def stop_capture(self):
        self.running = False
        if self.cap:
            self.cap.release()

    def capture_loop(self):
        while self.running:
            ret, frame = self.cap.read()
            if ret:
                encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 80]
                result, encimg = cv2.imencode('.jpg', frame, encode_param)
                if result:
                    data = self.username.encode() + b':' + encimg.tobytes()
                    self.sock_send.sendto(data, (self.server_host, self.server_video_port))
            time.sleep(0.1)

    def start_receiving(self):
        if not self.receive_running:
            self.receive_running = True
            self.receive_thread = threading.Thread(target=self.receive_loop, daemon=True)
            self.receive_thread.start()

    def stop_receiving(self):
        self.receive_running = False

    def receive_loop(self):
        while self.receive_running:
            try:
                data, addr = self.sock_recv.recvfrom(65536)
                parts = data.split(b':', 1)
                if len(parts) == 2:
                    username, frame_data = parts
                    username = username.decode()
                    nparr = np.frombuffer(frame_data, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    self.new_frame.emit(username, frame)
            except Exception as e:
                print(f"Video receive error: {e}")


# --- Audio Handler ---
class AudioHandler(QObject):
    def __init__(self, server_host, port, server_audio_port):
        super().__init__()
        self.server_host = server_host
        self.port = port
        self.server_audio_port = server_audio_port
        self.running = False
        self.receive_running = False
        self.p = pyaudio.PyAudio()
        self.stream_in = None
        self.stream_out = None
        self.sock_send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_send.bind(('0.0.0.0', self.port))
        self.sock_recv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_recv.bind(('0.0.0.0', self.port))

    def start_capture(self, username):
        if self.running:
            return
        self.running = True
        self.username = username
        self.stream_in = self.p.open(format=pyaudio.paInt16, channels=1, rate=44100, input=True, frames_per_buffer=1024)
        self.capture_thread = threading.Thread(target=self.capture_loop, daemon=True)
        self.capture_thread.start()

    def stop_capture(self):
        self.running = False
        if self.stream_in:
            self.stream_in.stop_stream()
            self.stream_in.close()

    def capture_loop(self):
        while self.running:
            try:
                data = self.stream_in.read(1024)
                packet = self.username.encode() + b':' + data
                self.sock_send.sendto(packet, (self.server_host, self.server_audio_port))
            except Exception as e:
                print(f"Audio capture error: {e}")

    def start_receiving(self):
        if not self.receive_running:
            self.receive_running = True
            self.stream_out = self.p.open(format=pyaudio.paInt16, channels=1, rate=44100, output=True, frames_per_buffer=1024)
            self.receive_thread = threading.Thread(target=self.receive_loop, daemon=True)
            self.receive_thread.start()

    def stop_receiving(self):
        self.receive_running = False
        if self.stream_out:
            self.stream_out.stop_stream()
            self.stream_out.close()

    def receive_loop(self):
        while self.receive_running:
            try:
                data, addr = self.sock_recv.recvfrom(65536)
                parts = data.split(b':', 1)
                if len(parts) == 2:
                    username, audio_data = parts
                    self.stream_out.write(audio_data)
            except Exception as e:
                print(f"Audio receive error: {e}")


# --- Screen Handler ---
class ScreenHandler(QObject):
    new_image = pyqtSignal(object)

    def __init__(self, server_host, port, server_screen_port):
        super().__init__()
        self.server_host = server_host
        self.port = port
        self.server_screen_port = server_screen_port
        self.running = False
        self.receive_running = False
        self.sock_send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_send.bind(('0.0.0.0', self.port))
        self.sock_recv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_recv.bind(('0.0.0.0', self.port))

    def start_capture(self):
        if self.running:
            return
        self.running = True
        self.capture_thread = threading.Thread(target=self.capture_loop, daemon=True)
        self.capture_thread.start()

    def stop_capture(self):
        self.running = False

    def capture_loop(self):
        while self.running:
            img = ImageGrab.grab()
            img_np = np.array(img)
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 80]
            result, encimg = cv2.imencode('.jpg', cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR), encode_param)
            if result:
                data = encimg.tobytes()
                self.sock_send.sendto(data, (self.server_host, self.server_screen_port))
            time.sleep(0.1)

    def start_receiving(self):
        if not self.receive_running:
            self.receive_running = True
            self.receive_thread = threading.Thread(target=self.receive_loop, daemon=True)
            self.receive_thread.start()

    def stop_receiving(self):
        self.receive_running = False

    def receive_loop(self):
        while self.receive_running:
            try:
                data, addr = self.sock_recv.recvfrom(65536)
                nparr = np.frombuffer(data, np.uint8)
                img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                self.new_image.emit(img)
            except Exception as e:
                print(f"Screen receive error: {e}")


# --- Main Communicator for Chat/Commands ---
class ClientCommunicator(QObject):
    message_received = pyqtSignal(str)
    connection_failed = pyqtSignal(str)
    connection_success = pyqtSignal()
    file_list_received = pyqtSignal(str)
    new_file_received = pyqtSignal(str)
    upload_permission_granted = pyqtSignal(str, int)
    download_permission_granted = pyqtSignal(str, int, int)
    video_port_received = pyqtSignal(int)
    audio_port_received = pyqtSignal(int)
    screen_port_received = pyqtSignal(int)
    video_start_received = pyqtSignal(str)
    video_stop_received = pyqtSignal(str)
    audio_start_received = pyqtSignal(str)
    audio_stop_received = pyqtSignal(str)
    screen_start_received = pyqtSignal(str)
    screen_stop_received = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self.sock = None
        self.running = False
        self.send_lock = threading.Lock()

    def connect_to_server(self, host, port, username):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((host, port))
            self.sock.sendall(username.encode('utf-8') + b'\n')
            self.running = True
            
            self.thread = threading.Thread(target=self.receive_messages, daemon=True)
            self.thread.start()
            
            self.connection_success.emit()
            
        except Exception as e:
            self.connection_failed.emit(str(e))

    def receive_messages(self):
        buffer = b""
        while self.running:
            try:
                data = self.sock.recv(1024)
                if not data:
                    if self.running:
                        self.message_received.emit("SYS:Connection lost.")
                    self.running = False
                    break
                
                buffer += data
                
                while b'\n' in buffer:
                    message_raw, buffer = buffer.split(b'\n', 1)
                    message = message_raw.decode('utf-8').strip()

                    if not message:
                        continue
                    
                    if message.startswith("USR:") or message.startswith("SYS:"):
                        self.message_received.emit(message)
                    elif message.startswith("FILE_LIST:"):
                        self.file_list_received.emit(message[10:])
                    elif message.startswith("NEW_FILE:"):
                        self.new_file_received.emit(message[9:])
                    elif message.startswith("OK_UPLOAD:"):
                        _, filename, port = message.split(':')
                        self.upload_permission_granted.emit(filename, int(port))
                    elif message.startswith("OK_DOWNLOAD:"):
                        _, filename, filesize, port = message.split(':')
                        self.download_permission_granted.emit(filename, int(filesize), int(port))
                    elif message.startswith("VIDEO_PORT:"):
                        port = int(message[11:])
                        self.video_port_received.emit(port)
                    elif message.startswith("AUDIO_PORT:"):
                        port = int(message[11:])
                        self.audio_port_received.emit(port)
                    elif message.startswith("SCREEN_PORT:"):
                        port = int(message[12:])
                        self.screen_port_received.emit(port)
                    elif message.startswith("VIDEO_START:"):
                        username = message[12:]
                        self.video_start_received.emit(username)
                    elif message.startswith("VIDEO_STOP:"):
                        username = message[11:]
                        self.video_stop_received.emit(username)
                    elif message.startswith("AUDIO_START:"):
                        username = message[12:]
                        self.audio_start_received.emit(username)
                    elif message.startswith("AUDIO_STOP:"):
                        username = message[11:]
                        self.audio_stop_received.emit(username)
                    elif message.startswith("SCREEN_START:"):
                        username = message[13:]
                        self.screen_start_received.emit(username)
                    elif message.startswith("SCREEN_STOP:"):
                        username = message[12:]
                        self.screen_stop_received.emit(username)
                    elif message.startswith("ERR:"):
                        self.message_received.emit(f"SYS:Server Error: {message[4:]}")
            
            except UnicodeDecodeError:
                print("[WARN] Decoding error, clearing buffer.")
                buffer = b""
            except Exception as e:
                if self.running:
                    self.message_received.emit(f"SYS:Error: {e}")
                self.running = False
                break
        
        if self.sock:
            self.sock.close()

    def send_message(self, message):
        if self.running and self.sock:
            try:
                with self.send_lock:
                    self.sock.sendall((message + '\n').encode('utf-8'))
            except Exception as e:
                self.message_received.emit(f"SYS:Failed to send message: {e}")
            
    def stop(self):
        self.running = False
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
                self.sock.close()
            except:
                pass


# --- FIX: Modified Progress Dialog ---
class TransferProgressDialog(QProgressDialog):
    """
    A self-managing progress dialog.
    FIX: Now emits a 'transfer_complete' signal instead of showing a message box.
    """
    # --- FIX: New signal ---
    transfer_complete = pyqtSignal(str) 

    def __init__(self, title, parent=None):
        super().__init__(title, "Cancel", 0, 100, parent)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setAutoClose(False) # We will close it manually
        self.setAutoReset(False)
        self.worker = None
        self.thread = None
        self._final_message = None
        # Create an OK button (hidden until transfer completes)
        from PyQt6.QtWidgets import QPushButton
        self.ok_button = QPushButton("OK", self)
        self.ok_button.setVisible(False)
        self.ok_button.clicked.connect(self._on_ok_clicked)

        # Connect cancellation
        self.canceled.connect(self.on_cancel)

    def start(self, host, port, mode, filepath, filesize=0):
        self.thread = QThread()
        self.worker = FileTransferWorker(host, port, mode, filepath, filesize)
        self.worker.moveToThread(self.thread)
        
        self.worker.progress.connect(self.setValue)
        self.worker.finished.connect(self.on_finished)
        self.thread.started.connect(self.worker.run)
        
        self.thread.start()

    def on_cancel(self):
        if self.worker:
            self.worker.stop()
        if self.thread:
            self.thread.quit()
            self.thread.wait()
        # Close dialog and emit immediate cancellation message
        self._final_message = "Error: File transfer was cancelled."
        self.done(0)
        self.transfer_complete.emit(self._final_message)

    # --- Updated: defer emission until user acknowledges with OK ---
    def on_finished(self, message):
        """
        Called when the worker thread is finished. Store final message, mark complete
        and swap the Cancel button to an OK button. Emit `transfer_complete` only
        when the user clicks OK so they can read the summary.
        """
        # Store the final message for later emission
        self._final_message = message
        self.setValue(100)
        self.setLabelText("Complete!")

        # Hide the built-in Cancel button and show our OK button
        try:
            # Remove the default Cancel button so users can't cancel after completion
            self.setCancelButton(None)
            # Show our OK button (it will be parented to the dialog)
            self.ok_button.setVisible(True)
        except Exception:
            # If anything goes wrong, fall back to immediate emission
            self.transfer_complete.emit(self._final_message)

        # Stop and clean the worker thread if present
        if self.thread:
            self.thread.quit()
            self.thread.wait()

    def _on_ok_clicked(self):
        # User acknowledged the transfer; emit the stored final message
        try:
            self.done(0)
        except Exception:
            pass
        if self._final_message:
            self.transfer_complete.emit(self._final_message)


# --- Main GUI Window ---
class ChatWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        
        self.communicator = ClientCommunicator()
        self.server_host = ""
        self.pending_upload_path = None
        self.video_port = None
        self.audio_port = None
        self.screen_port = None
        self.video_handler = None
        self.audio_handler = None
        self.screen_handler = None
        self.video_labels = {}
        self.audio_started = False
        
        # Connect signals
        self.communicator.message_received.connect(self.append_message)
        self.communicator.connection_failed.connect(self.on_connection_failed)
        self.communicator.connection_success.connect(self.on_connection_success)
        self.communicator.file_list_received.connect(self.populate_file_list)
        # Connect communicator signals to modules
        self.communicator.message_received.connect(self.chat_module.append_message)
        self.communicator.file_list_received.connect(self.fileshare_module.populate_file_list)
        self.communicator.new_file_received.connect(self.fileshare_module.add_file_to_list)
        self.communicator.upload_permission_granted.connect(self.on_upload_permission)
        self.communicator.download_permission_granted.connect(self.on_download_permission)
        self.communicator.video_port_received.connect(self.set_video_port)
        self.communicator.audio_port_received.connect(self.set_audio_port)
        self.communicator.screen_port_received.connect(self.set_screen_port)
        self.communicator.video_start_received.connect(self.video_module.on_video_start)
        self.communicator.video_stop_received.connect(self.video_module.on_video_stop)
        self.communicator.audio_start_received.connect(self.audio_module.on_audio_start)
        self.communicator.audio_stop_received.connect(self.audio_module.on_audio_stop)
        self.communicator.screen_start_received.connect(self.screen_module.on_screen_start)
        self.communicator.screen_stop_received.connect(self.screen_module.on_screen_stop)

    def init_ui(self):
        self.setWindowTitle("LAN Collaboration Tool")
        self.setGeometry(100, 100, 800, 600)
        
        self.main_layout = QVBoxLayout()
        
        self.connect_layout = QHBoxLayout()
        self.ip_label = QLabel("Server IP:")
        self.ip_input = QLineEdit("127.0.0.1")
        self.user_label = QLabel("Username:")
        self.user_input = QLineEdit("Guest")
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.toggle_connection)
        
        self.connect_layout.addWidget(self.ip_label)
        self.connect_layout.addWidget(self.ip_input)
        self.connect_layout.addWidget(self.user_label)
        self.connect_layout.addWidget(self.user_input)
        self.connect_layout.addWidget(self.connect_btn)
        self.main_layout.addLayout(self.connect_layout)

        # Define common widgets
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText("Type your message...")
        self.message_input.returnPressed.connect(self.send_chat_message)
        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self.send_chat_message)

        self.file_list_widget = QListWidget()
        self.share_btn = QPushButton("Share File")
        self.download_btn = QPushButton("Download Selected")
        self.share_btn.clicked.connect(self.share_file)
        self.download_btn.clicked.connect(self.download_file)
        self.file_btn_layout = QHBoxLayout()
        self.file_btn_layout.addWidget(self.share_btn)
        self.file_btn_layout.addWidget(self.download_btn)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_chat_widget(), "Chat")
        self.tabs.addTab(self.create_file_widget(), "Files")
        self.tabs.addTab(self.create_video_widget(), "Video")
        self.tabs.addTab(self.create_audio_widget(), "Audio")
        self.tabs.addTab(self.create_screen_widget(), "Screen")
        self.main_layout.addWidget(self.tabs, 1)
        self.setLayout(self.main_layout)

        self.message_input.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.share_btn.setEnabled(False)
        self.download_btn.setEnabled(False)

    def create_chat_widget(self):
        widget = QWidget()
        self.chat_module.setup_chat_ui(widget)
        return widget

    def create_file_widget(self):
        widget = QWidget()
        self.fileshare_module.setup_fileshare_ui(widget)
        return widget

    def create_video_widget(self):
        widget = QWidget()
        self.video_module.setup_video_ui(widget)
        return widget

    def create_audio_widget(self):
        widget = QWidget()
        self.audio_module.setup_audio_ui(widget)
        return widget

    def create_screen_widget(self):
        widget = QWidget()
        self.screen_module.setup_screen_ui(widget)
        return widget

    def toggle_connection(self):
        if not self.communicator.running:
            self.server_host = self.ip_input.text()
            username = self.user_input.text()
            if not self.server_host or not username:
                self.append_message("SYS:Please enter both IP and Username.")
                return
            
            self.append_message(f"SYS:Connecting to {self.server_host} as {username}...")
            threading.Thread(target=self.communicator.connect_to_server, 
                             args=(self.server_host, 5000, username), daemon=True).start()
        else:
            self.communicator.stop()
            self.on_connection_failed("Disconnected.")
            
    def send_chat_message(self):
        # This method is now handled by the chat module
        pass

    def share_file(self):
        # This method is now handled by the fileshare module
        pass

    def download_file(self):
        # This method is now handled by the fileshare module
        pass

    def on_upload_permission(self, filename, port):
        if not self.fileshare_module.pending_upload_path or os.path.basename(self.fileshare_module.pending_upload_path) != filename:
            self.chat_module.append_message(f"SYS:Received upload permission for {filename}, but no matching file was pending.")
            return

        self.chat_module.append_message(f"SYS:Permission granted. Starting upload of {filename} on port {port}...")

        dialog = TransferProgressDialog(f"Uploading {filename}", self)
        dialog.transfer_complete.connect(self.on_transfer_complete)
        dialog.start(self.server_host, port, "UPLOAD", self.fileshare_module.pending_upload_path)

        self.fileshare_module.pending_upload_path = None

    def on_download_permission(self, filename, filesize, port):
        self.chat_module.append_message(f"SYS:Permission granted. Starting download of {filename} on port {port}...")

        # Use the local shared files directory
        save_path = os.path.join(client_fileshare.CLIENT_FILES_DIR, filename)

        dialog = TransferProgressDialog(f"Downloading {filename}", self)
        dialog.transfer_complete.connect(self.on_transfer_complete)
        dialog.start(self.server_host, port, "DOWNLOAD", save_path, filesize)

    # --- FIX: New slot to handle the message box ---
    def on_transfer_complete(self, message):
        """
        Called *after* the progress dialog closes. Shows the final status.
        """
        if "Error" in message:
            QMessageBox.warning(self, "Transfer Failed", message)
        else:
            QMessageBox.information(self, "Transfer Complete", message)
        
        # Also log the first line of the message to the chat
        log_message = message.splitlines()[0]
        self.append_message(f"SYS:{log_message}")

    def set_video_port(self, port):
        self.video_module.set_video_port(port, self.server_host)

    def set_audio_port(self, port):
        self.audio_module.set_audio_port(port, self.server_host)

    def set_screen_port(self, port):
        self.screen_module.set_screen_port(port, self.server_host)

    # Video, audio, and screen event handlers are now in their respective modules

    # Video, audio, and screen control methods are now in their respective modules

    # Video and screen update methods are now in their respective modules

    # Message and file list methods are now in their respective modules

    def on_connection_success(self):
        self.chat_module.append_message("SYS:Connected successfully!")
        self.connect_btn.setText("Disconnect")
        self.ip_input.setEnabled(False)
        self.user_input.setEnabled(False)
        self.chat_module.enable_chat(True)
        self.fileshare_module.enable_fileshare(True)
        self.video_module.enable_video(True)
        self.audio_module.enable_audio(True)
        self.screen_module.enable_screen(True)

    def on_connection_failed(self, error_msg):
        self.chat_module.append_message(f"SYS:Connection failed or lost: {error_msg}")
        self.connect_btn.setText("Connect")
        self.ip_input.setEnabled(True)
        self.user_input.setEnabled(True)
        self.chat_module.enable_chat(False)
        self.fileshare_module.enable_fileshare(False)
        self.video_module.enable_video(False)
        self.audio_module.enable_audio(False)
        self.screen_module.enable_screen(False)
        self.fileshare_module.clear_file_list()
        self.communicator.stop()

    def closeEvent(self, event):
        self.communicator.stop()
        # Modules handle their own cleanup
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    app.setStyleSheet("""
        QWidget {
            background-color: #2e2e2e;
            color: #eeeeee;
        }
        QLineEdit, QTextEdit, QListWidget {
            background-color: #383838;
            border: 1px solid #555555;
            padding: 5px;
            border-radius: 3px;
        }
        QPushButton {
            background-color: #0078d4;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 3px;
        }
        QPushButton:hover {
            background-color: #005a9e;
        }
        QPushButton:pressed {
            background-color: #003d6a;
        }
        QLabel {
            font-size: 14px;
        }
        QSplitter::handle {
            background-color: #555555;
        }
        QListWidget::item:hover {
            background-color: #0078d4;
        }
        QListWidget::item:selected {
            background-color: #005a9e;
        }
        QProgressDialog {
            background-color: #2e2e2e;
            color: #eeeeee;
        }
        QProgressDialog QLabel {
            color: #eeeeee;
        }
        QProgressBar {
            text-align: center;
        }
        QProgressBar::chunk {
            background-color: #0078d4;
        }
    """)
    
    window = ChatWindow()
    window.show()
    sys.exit(app.exec())