import os
from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QListWidget, QPushButton, QLabel, QFileDialog, QMessageBox
from PyQt6.QtCore import pyqtSignal, QObject

# --- Create local folder for downloads ---
CLIENT_FILES_DIR = "CLIENT_SHARED_FILES"
if not os.path.exists(CLIENT_FILES_DIR):
    os.makedirs(CLIENT_FILES_DIR)

class ClientFileShare(QObject):
    send_message_signal = pyqtSignal(str)
    file_list_received = pyqtSignal(str)
    new_file_received = pyqtSignal(str)
    upload_permission_granted = pyqtSignal(str, int)
    download_permission_granted = pyqtSignal(str, int, int)
    transfer_complete = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.file_list_widget = None
        self.share_btn = None
        self.download_btn = None
        self.pending_upload_path = None

    def setup_fileshare_ui(self, parent_widget):
        """Set up the file sharing UI components"""
        self.file_list_widget = QListWidget()
        self.share_btn = QPushButton("Share File")
        self.download_btn = QPushButton("Download Selected")

        # Connect signals
        self.share_btn.clicked.connect(self.share_file)
        self.download_btn.clicked.connect(self.download_file)

        # Create layout
        layout = QVBoxLayout()
        layout.addWidget(QLabel("Shared Files"))
        layout.addWidget(self.file_list_widget)

        file_btn_layout = QHBoxLayout()
        file_btn_layout.addWidget(self.share_btn)
        file_btn_layout.addWidget(self.download_btn)
        layout.addLayout(file_btn_layout)

        parent_widget.setLayout(layout)

    def share_file(self):
        """Share a file with other clients"""
        filepath, _ = QFileDialog.getOpenFileName(None, "Select File to Share")
        if filepath:
            try:
                filename = os.path.basename(filepath)
                filesize = os.path.getsize(filepath)

                self.pending_upload_path = filepath
                self.send_message_signal.emit(f"REQ_UPLOAD:{filename}:{filesize}")
                self.transfer_complete.emit(f"SYS:Requesting to upload {filename}...")
            except Exception as e:
                self.transfer_complete.emit(f"SYS:Error preparing file: {e}")

    def download_file(self):
        """Download the selected file"""
        selected_item = self.file_list_widget.currentItem()
        if not selected_item:
            self.transfer_complete.emit("SYS:Please select a file to download.")
            return

        filename = selected_item.text().split(" (")[0]
        self.send_message_signal.emit(f"REQ_DOWNLOAD:{filename}")
        self.transfer_complete.emit(f"SYS:Requesting download for {filename}...")

    def populate_file_list(self, file_list_str):
        """Populate the file list widget"""
        if self.file_list_widget:
            self.file_list_widget.clear()
            if file_list_str == "EMPTY":
                return

            try:
                files = file_list_str.split(',')
                for f_info in files:
                    self.add_file_to_list(f_info)
            except Exception as e:
                print(f"Error populating file list: {e} (Data: {file_list_str})")

    def add_file_to_list(self, file_info_str):
        """Add a file to the list widget"""
        if self.file_list_widget:
            try:
                filename, filesize_str, uploader = file_info_str.split(':')
                filesize = int(filesize_str)

                if filesize < 1024:
                    size_str = f"{filesize} B"
                elif filesize < 1024 * 1024:
                    size_str = f"{filesize/1024:.1f} KB"
                else:
                    size_str = f"{filesize/(1024*1024):.1f} MB"

                item_text = f"{filename} ({size_str}) - {uploader}"
                self.file_list_widget.addItem(item_text)
            except Exception as e:
                print(f"Error adding file to list: {e} (Data: {file_info_str})")

    def enable_fileshare(self, enabled=True):
        """Enable or disable file sharing controls"""
        if self.share_btn:
            self.share_btn.setEnabled(enabled)
        if self.download_btn:
            self.download_btn.setEnabled(enabled)

    def clear_file_list(self):
        """Clear the file list"""
        if self.file_list_widget:
            self.file_list_widget.clear()