import pyaudio
from PyQt6.QtWidgets import QVBoxLayout, QPushButton
from PyQt6.QtCore import pyqtSignal, QObject
import socket
import threading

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

class ClientAudio(QObject):
    send_message_signal = pyqtSignal(str)
    audio_start_received = pyqtSignal(str)
    audio_stop_received = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.audio_handler = None
        self.start_audio_btn = None
        self.stop_audio_btn = None
        self.audio_started = False

    def setup_audio_ui(self, parent_widget):
        """Set up the audio UI components"""
        layout = QVBoxLayout()
        self.start_audio_btn = QPushButton("Start Audio")
        self.stop_audio_btn = QPushButton("Stop Audio")
        self.start_audio_btn.clicked.connect(self.start_audio)
        self.stop_audio_btn.clicked.connect(self.stop_audio)
        layout.addWidget(self.start_audio_btn)
        layout.addWidget(self.stop_audio_btn)
        parent_widget.setLayout(layout)

    def set_audio_port(self, port, server_host):
        """Set the audio port and initialize handler"""
        self.audio_handler = AudioHandler(server_host, port, 20001)

    def start_audio(self):
        """Start audio capture and broadcasting"""
        if self.audio_handler:
            self.send_message_signal.emit("REQ_AUDIO_START")
            self.audio_handler.start_capture("You")  # Use "You" as username for local

    def stop_audio(self):
        """Stop audio capture and broadcasting"""
        if self.audio_handler:
            self.send_message_signal.emit("REQ_AUDIO_STOP")
            self.audio_handler.stop_capture()

    def on_audio_start(self, username):
        """Handle audio start notification"""
        if self.audio_handler and not self.audio_started:
            self.audio_handler.start_receiving()
            self.audio_started = True

    def on_audio_stop(self, username):
        """Handle audio stop notification"""
        pass

    def enable_audio(self, enabled=True):
        """Enable or disable audio controls"""
        if self.start_audio_btn:
            self.start_audio_btn.setEnabled(enabled)
        if self.stop_audio_btn:
            self.stop_audio_btn.setEnabled(enabled)