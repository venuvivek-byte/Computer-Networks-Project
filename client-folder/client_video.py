import cv2
import numpy as np
from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import pyqtSignal, QObject, QThread, Qt
from PyQt6.QtGui import QPixmap, QImage
import time
import socket
import threading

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

class ClientVideo(QObject):
    send_message_signal = pyqtSignal(str)
    video_start_received = pyqtSignal(str)
    video_stop_received = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.video_handler = None
        self.video_labels = {}
        self.video_layout = None
        self.start_video_btn = None
        self.stop_video_btn = None

    def setup_video_ui(self, parent_widget):
        """Set up the video UI components"""
        self.video_layout = QVBoxLayout()
        btn_layout = QHBoxLayout()
        self.start_video_btn = QPushButton("Start Video")
        self.stop_video_btn = QPushButton("Stop Video")
        self.start_video_btn.clicked.connect(self.start_video)
        self.stop_video_btn.clicked.connect(self.stop_video)
        btn_layout.addWidget(self.start_video_btn)
        btn_layout.addWidget(self.stop_video_btn)

        layout = QVBoxLayout()
        layout.addLayout(self.video_layout)
        layout.addLayout(btn_layout)
        parent_widget.setLayout(layout)

    def set_video_port(self, port, server_host):
        """Set the video port and initialize handler"""
        self.video_handler = VideoHandler(server_host, port, 20000)
        self.video_handler.new_frame.connect(self.update_video)

    def start_video(self):
        """Start video capture and broadcasting"""
        if self.video_handler:
            self.send_message_signal.emit("REQ_VIDEO_START")
            self.video_handler.start_capture("You")  # Use "You" as username for local display

    def stop_video(self):
        """Stop video capture and broadcasting"""
        if self.video_handler:
            self.send_message_signal.emit("REQ_VIDEO_STOP")
            self.video_handler.stop_capture()

    def on_video_start(self, username):
        """Handle video start notification"""
        if self.video_handler:
            self.video_handler.start_receiving()

    def on_video_stop(self, username):
        """Handle video stop notification"""
        if username in self.video_labels:
            self.video_labels[username].setVisible(False)

    def update_video(self, username, frame):
        """Update video display with new frame"""
        if username not in self.video_labels:
            label = QLabel(f"{username}")
            self.video_layout.addWidget(label)
            self.video_labels[username] = label
        height, width, channel = frame.shape
        bytesPerLine = 3 * width
        qImg = QImage(frame.data, width, height, bytesPerLine, QImage.Format.Format_RGB888).rgbSwapped()
        pixmap = QPixmap.fromImage(qImg)
        self.video_labels[username].setPixmap(pixmap.scaled(200, 150, Qt.AspectRatioMode.KeepAspectRatio))

    def enable_video(self, enabled=True):
        """Enable or disable video controls"""
        if self.start_video_btn:
            self.start_video_btn.setEnabled(enabled)
        if self.stop_video_btn:
            self.stop_video_btn.setEnabled(enabled)