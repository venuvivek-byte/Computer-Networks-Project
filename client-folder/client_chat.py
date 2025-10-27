from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QTextEdit, QLineEdit, QPushButton, QLabel
from PyQt6.QtCore import pyqtSignal, QObject

class ClientChat(QObject):
    message_received = pyqtSignal(str)
    connection_failed = pyqtSignal(str)
    connection_success = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.chat_display = None
        self.message_input = None
        self.send_btn = None

    def setup_chat_ui(self, parent_widget):
        """Set up the chat UI components"""
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText("Type your message...")
        self.send_btn = QPushButton("Send")

        # Connect signals
        self.message_input.returnPressed.connect(self.send_chat_message)
        self.send_btn.clicked.connect(self.send_chat_message)

        # Create layout
        layout = QVBoxLayout()
        layout.addWidget(QLabel("Group Chat"))
        layout.addWidget(self.chat_display)
        message_hbox = QHBoxLayout()
        message_hbox.addWidget(self.message_input, 1)
        message_hbox.addWidget(self.send_btn)
        layout.addLayout(message_hbox)

        parent_widget.setLayout(layout)

    def send_chat_message(self):
        """Send a chat message"""
        message = self.message_input.text()
        if message:
            # This will be connected to the main communicator
            self.send_message_signal.emit(f"CHAT:{message}")
            self.append_message(f"USR:You:{message}")
            self.message_input.clear()

    def append_message(self, message):
        """Append a message to the chat display"""
        if self.chat_display:
            if message.startswith("USR:"):
                _, user, content = message.split(":", 2)
                self.chat_display.append(f"<b>{user}:</b> {content}")
            elif message.startswith("SYS:"):
                _, content = message.split(":", 1)
                self.chat_display.append(f"<i>{content}</i>")
            else:
                self.chat_display.append(message)

    def enable_chat(self, enabled=True):
        """Enable or disable chat controls"""
        if self.message_input:
            self.message_input.setEnabled(enabled)
        if self.send_btn:
            self.send_btn.setEnabled(enabled)

    # Signal to communicate with main client
    send_message_signal = pyqtSignal(str)