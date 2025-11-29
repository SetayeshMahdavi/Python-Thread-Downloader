
import sys
import os 
import logging
from PyQt5 import QtWidgets, uic
import requests
from PyQt5.QtCore import QThread, pyqtSignal
from pathlib import Path
import re
from urllib.parse import unquote

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)


class DownloaderWindow(QtWidgets .QMainWindow):
    def __init__(self):
        super().__init__()
        # uic.loadUi('downloader.ui', self)
        ui_path = resource_path("downloader.ui")
        uic.loadUi(ui_path, self)
        self.download_thread = None
        self.connect_signals()
        self.show()

    def connect_signals(self):
        self.download_button.clicked.connect(self.start_process)
        self.pause_button.clicked.connect(self.pause_process)
        self.resume_button.clicked.connect(self.resume_process)

        print("connecting was successfully.")


    def start_process(self):
            url = self.url_input.text()
            if not url:
                QtWidgets.QMessageBox.warning(self,"set the true URL please")
                return
            
            self.download_button.setEnabled(False)
            self.pause_button.setEnabled(True)
            self.resume_button.setEnabled(False)
            self.progress_bar.setValue(0)

            downloads_path = Path.home() / "Downloads"

            file_name = url.split('/')[-1] or 'downloaded_file'
            
            # --- ADD THIS LINE ---
            # Sanitize the initial filename to prevent IOErrors on the temp file
            file_name = re.sub(r'[<>:"/\\|?*]', '_', file_name)
            # ---------------------

            save_path = downloads_path / file_name

            downloads_path.mkdir(parents=True, exist_ok=True)
            # This save_path is now a safe *temporary* file path
            self.download_thread = DownloadThread(url, str(save_path)) 

            self.download_thread.progress.connect(self.update_progress)
            self.download_thread.finished.connect(self.on_download_finished)
            self.download_thread.start()
            self.statusbar.showMessage(f"download started..to -->{downloads_path}")

    def pause_process(self):
        if self.download_thread and self.download_thread.isRunning():
            self.download_thread.pause()
            self.statusbar.showMessage("download paused..")
            self.pause_button.setEnabled(False)
            self.resume_button.setEnabled(True)

    def resume_process(self):
        if self.download_thread and self.download_thread.isRunning():
            self.statusbar.showMessage("download resumed.")
            self.pause_button.setEnabled(True)
            self.resume_button.setEnabled(False)
            self.download_thread.resume()


    def update_progress(self, percentage):
        self.progress_bar.setValue(percentage)


    def on_download_finished(self, success, message):
        self.progress_bar.setValue(100)
        if success:
            QtWidgets.QMessageBox.information(self, "successfully", message)
        else:
            QtWidgets.QMessageBox.critical(self, "error", message)

        self.download_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(False)

    def closeEvent(self, event):
        if self.download_thread and self.download_thread.isRunning():
            self.download_thread.stop()
            self.download_thread.wait() 
        event.accept()

class DownloadThread(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(bool, str)



    def __init__(self,url,file_path):
        super().__init__()
        self.url=url
        self.file_path=file_path
        self.is_paused = False
        self.is_cancelled = False

    def run(self):
            self.is_paused = False
            self.is_cancelled = False

            temp_file_path = self.file_path  
            final_file_path = ""  
            try:
                headers = {}
                downloaded_size = 0
                if os.path.exists(temp_file_path):
                    downloaded_size = os.path.getsize(temp_file_path)
                    headers['Range'] = f'bytes={downloaded_size}-'

                response = requests.get(self.url, headers=headers, stream=True, timeout=15)
                response.raise_for_status()

                # --- ADD THIS SECTION BACK ---
                # Get total size for progress calculation
                total_size_str = response.headers.get('content-range')
                if total_size_str:
                    # Resuming download
                    total_size = int(total_size_str.split('/')[-1])
                else:
                    # New download
                    total_size = int(response.headers.get('content-length', 0)) + downloaded_size
                # -----------------------------

                real_file_name = ""
                content_disp = response.headers.get('content-disposition')
                if content_disp:
                    file_name_match = re.findall('filename="?(.+)"?', content_disp)
                    if file_name_match:
                        real_file_name = unquote(file_name_match[0])
            
                if not real_file_name:
                    real_file_name = os.path.basename(self.file_path)
                
                sanitized_file_name = re.sub(r'[<>:"/\\|?*]', '_', real_file_name)
                final_file_path = os.path.join(os.path.dirname(self.file_path), sanitized_file_name)

                with open(temp_file_path, "ab") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if self.is_cancelled:
                            break
                        while self.is_paused:
                            self.msleep(100)
                        if chunk:
                            downloaded_size += len(chunk)
                            f.write(chunk)
                            
                            # --- AND ADD THIS SECTION BACK ---
                            if total_size > 0:
                                percentage = int((downloaded_size / total_size) * 100)
                                self.progress.emit(percentage)
                            # ---------------------------------

                if not self.is_cancelled:
                            if temp_file_path != final_file_path:
                                if os.path.exists(final_file_path):
                                    os.remove(final_file_path)
                                
                                try:
                                    os.rename(temp_file_path, final_file_path)
                                except Exception as e:
                                    # Handle rename error specifically
                                    self.finished.emit(False, f"خطا در تغییر نام فایل: {e}")
                                    return # Exit before emitting success        
                            self.finished.emit(True, "دانلود با موفقیت تمام شد.")
                else:
                    if os.path.exists(temp_file_path):
                        os.remove(temp_file_path)
                    self.finished.emit(False, "دانلود توسط کاربر لغو شد.")

            except IOError as e:
                logging.exception("File I/O error")
                print(f"!!! DETAILED IOERROR !!!\n{e}")
                self.finished.emit(False, f"خطا در نوشتن فایل: {e}")
            except Exception as e:
                logging.exception("Unexpected error")
                print(f"!!! UNEXPECTED ERROR !!!\n{e}")
                self.finished.emit(False, "خطای غیرمنتظره‌ای رخ داد.")
                

    def pause(self):
        self.is_paused = True

    def resume(self):
        self.is_paused = False

    def stop(self):
        self.is_cancelled = True


if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    window = DownloaderWindow()
    sys.exit(app.exec_())
