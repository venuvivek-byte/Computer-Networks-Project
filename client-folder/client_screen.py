from PIL import ImageGrab
import cv2
import numpy as np
from PyQt6.QtWidgets import QVBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import pyqtSignal, QObject, Qt
from PyQt6.QtGui import QPixmap, QImage
import socket
import threading
import time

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

class ClientScreen(QObject):
    send_message_signal = pyqtSignal(str)
    screen_start_received = pyqtSignal(str)
    screen_stop_received = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.screen_handler = None
        self.screen_label = None
        self.start_screen_btn = None
        self.stop_screen_btn = None

    def setup_screen_ui(self, parent_widget):
        """Set up the screen sharing UI components"""
        layout = QVBoxLayout()
        self.screen_label = QLabel("Screen Share")
        self.screen_label.setFixedSize(800, 600)
        layout.addWidget(self.screen_label)

        btn_layout = QVBoxLayout()  # Changed to V layout for better organization
        self.start_screen_btn = QPushButton("Start Screen Share")
        self.stop_screen_btn = QPushButton("Stop Screen Share")
        self.start_screen_btn.clicked.connect(self.start_screen)
        self.stop_screen_btn.clicked.connect(self.stop_screen)
        btn_layout.addWidget(self.start_screen_btn)
        btn_layout.addWidget(self.stop_screen_btn)
        layout.addLayout(btn_layout)

        parent_widget.setLayout(layout)

    def set_screen_port(self, port, server_host):
        """Set the screen port and initialize handler"""
        self.screen_handler = ScreenHandler(server_host, port, 20002)
        self.screen_handler.new_image.connect(self.update_screen)

    def start_screen(self):
        """Start screen sharing"""
        self.send_message_signal.emit("REQ_SCREEN_START")
        if self.screen_handler:
            self.screen_handler.start_capture()

    def stop_screen(self):
        """Stop screen sharing"""
        self.send_message_signal.emit("REQ_SCREEN_STOP")
        if self.screen_handler:
            self.screen_handler.stop_capture()

    def on_screen_start(self, username):
        """Handle screen start notification"""
        if self.screen_handler:
            self.screen_handler.start_receiving()

    def on_screen_stop(self, username):
        """Handle screen stop notification"""
        if self.screen_handler:
            self.screen_handler.stop_receiving()

    def update_screen(self, img):
        """Update screen display with new image"""
        if self.screen_label:
            height, width, channel = img.shape
            bytesPerLine = 3 * width
            qImg = QImage(img.data, width, height, bytesPerLine, QImage.Format.Format_RGB888).rgbSwapped()
            pixmap = QPixmap.fromImage(qImg)
            self.screen_label.setPixmap(pixmap.scaled(self.screen_label.size(), Qt.AspectRatioMode.KeepAspectRatio))

    def enable_screen(self, enabled=True):
        """Enable or disable screen controls"""
        if self.start_screen_btn:
            self.start_screen_btn.setEnabled(enabled)
        if self.stop_screen_btn:
            self.stop_screen_btn.setEnabled(enabled)