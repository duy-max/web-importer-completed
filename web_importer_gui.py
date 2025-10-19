import sys
import subprocess
import os
import multiprocessing
from datetime import datetime
import queue
import shutil
from pathlib import Path
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QRadioButton, QCheckBox, QButtonGroup,
    QTextEdit, QFileDialog, QMessageBox, QGroupBox, QLineEdit
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QDesktopServices, QPalette, QColor, QCursor
import re


print("=" * 60)
print("PYTHON INTERPRETER DEBUG")
print("=" * 60)
print(f"Python executable: {sys.executable}")
print(f"Python version: {sys.version}")
print(f"Python path: {sys.path[:3]}")
print("=" * 60)

def get_resource_path(relative_path=""):
    """Get the absolute path to a resource, works for both development and PyInstaller"""
    if getattr(sys, 'frozen', False):
        base_path = Path(sys.executable).parent
    else:
        base_path = Path(__file__).parent
    
    if relative_path:
        return base_path / relative_path
    return base_path

def get_bundled_path(relative_path=""):
    """Get path to bundled resources inside .exe (for Python code/tests)"""
    if getattr(sys, 'frozen', False):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).parent
    
    if relative_path:
        return base_path / relative_path
    return base_path

def get_k6_path():
    """Get the path to k6 executable"""
    bundled_k6 = get_resource_path("resources/k6.exe")
    if bundled_k6.exists():
        return str(bundled_k6)
    
    try:
        result = subprocess.run(["where", "k6"], capture_output=True, text=True, check=False)
        if result.returncode == 0:
            k6_path = result.stdout.strip().split('\n')[0]
            print(f"✅ Using system k6: {k6_path}")
            return "k6"
    except:
        pass
    print(f"❌ k6 not found in bundled resources or system PATH")

    return None

def setup_environment():
    """Setup environment variables"""
    browsers_path = get_resource_path("resources/browsers")
    if browsers_path.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_path)
        print(f"Using bundled browsers: {browsers_path}")
    else:
        print(f"❌ Bundled browsers not found at: {browsers_path}")
        print(f"➡️ Playwright will use system browsers from default location")

setup_environment()

def run_pytest_in_process(cmd, working_dir, output_queue):
    """Run pytest in a separate process with output capture"""
    import pytest
    import sys as sys_module
    
    original_dir = os.getcwd()
    os.chdir(str(working_dir))
    
    class QueueWriter:
        """Custom writer to redirect output to queue"""
        def __init__(self, queue):
            self.queue = queue
            self.buffer = ""
        
        def write(self, text):
            if not text:
                return
                
            self.buffer += text
            
            # Only process when we have a complete line (ends with \n or \r)
            if '\n' in self.buffer or '\r' in self.buffer:
                # Split by newlines but keep processing incomplete last line
                lines = self.buffer.replace('\r\n', '\n').replace('\r', '\n').split('\n')
                
                # Process all complete lines (all except last)
                for line in lines[:-1]:
                    if line.strip():
                        # Remove ANSI escape codes (color codes)
                        clean_line = re.sub(r'\x1b\[[0-9;]*m', '', line)
                        
                        # Remove "<- filepath" suffix
                        if "<-" in clean_line:
                            clean_line = clean_line.split("<-")[0].strip()
                        
                        # Only send non-empty lines
                        if clean_line.strip():
                            self.queue.put(('output', clean_line + '\n'))
                
                # Keep the last incomplete line in buffer
                self.buffer = lines[-1]
        
        def flush(self):
            if self.buffer and self.buffer.strip():
                # Process remaining buffer
                clean_line = re.sub(r'\x1b\[[0-9;]*m', '', self.buffer.strip())
                if "<-" in clean_line:
                    clean_line = clean_line.split("<-")[0].strip()
                if clean_line:
                    self.queue.put(('output', clean_line + '\n'))
                self.buffer = ""
        
        def isatty(self):
            return False
        
        def fileno(self):
            return -1
        
        def readable(self):
            return False
        
        def writable(self):
            return True
        
        def seekable(self):
            return False
    
    old_stdout = sys_module.stdout
    old_stderr = sys_module.stderr
    
    try:
        qwriter = QueueWriter(output_queue)
        sys_module.stdout = qwriter
        sys_module.stderr = qwriter
        
        exit_code = pytest.main(cmd)
        
        qwriter.flush()
        output_queue.put(('complete', f"\nTests completed (exit code: {exit_code})\n"))
    except Exception as e:
        output_queue.put(('error', f"\nError running tests: {str(e)}\n"))
    finally:
        sys_module.stdout = old_stdout
        sys_module.stderr = old_stderr
        os.chdir(original_dir)
        output_queue.put(('finished', None))
class DisabledComboBox(QComboBox):
    """Custom ComboBox with forbidden cursor when disabled"""
    def __init__(self, parent=None):
        super().__init__(parent)
    
    def enterEvent(self, event):
        """Override to show forbidden cursor when disabled"""
        if not self.isEnabled():
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.ForbiddenCursor))
        super().enterEvent(event)
    
    def leaveEvent(self, event):
        """Reset cursor when leaving combobox"""
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        super().leaveEvent(event)

class TestExecutorThread(QThread):
    """Thread for executing tests without blocking UI"""
    output_signal = pyqtSignal(str, str)
    finished_signal = pyqtSignal()
    
    def __init__(self, test_type, cmd, working_dir, output_queue):
        super().__init__()
        self.test_type = test_type
        self.cmd = cmd
        self.working_dir = working_dir
        self.output_queue = output_queue
        self.process = None
        self._is_running = False
        self._stop_requested = False
    
    def run(self):
        """Execute the test command"""
        self._is_running = True
        self._stop_requested = False
        if self.test_type == "ui":
            self.run_pytest_tests()
        else:
            self.run_k6_tests()
        self._is_running = False
    
    # def run_pytest_tests(self):
    #     """Run pytest tests directly using pytest.main()"""
    #     import pytest
    #     import sys as sys_module
        
    #     is_frozen = getattr(sys, 'frozen', False)
    #     if is_frozen:
    #         os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    #     else:
    #         os.environ.pop("PYTEST_DISABLE_PLUGIN_AUTOLOAD", None)
        
    #     try:
    #         args = self.cmd
            
    #         self.output_signal.emit('output', f"Running pytest with args: {args}\n")
    #         self.output_signal.emit('output', f"Plugin mode: {'-p (frozen)' if is_frozen else 'autoload'}\n")
    #         self.output_signal.emit('output', f"Working directory: {self.working_dir}\n")
    #         self.output_signal.emit('output', "=" * 60 + "\n")
            
    #         original_dir = os.getcwd()
    #         os.chdir(str(self.working_dir))
            
    #         old_stdout, old_stderr = sys_module.stdout, sys_module.stderr
            
    #         class QueueWriter:
    #             """Custom writer to redirect output to queue"""
    #             def __init__(self, signal):
    #                 self.signal = signal
    #                 self.buffer = ""
                
    #             def write(self, text):
    #                 if text:
    #                     self.buffer += text
    #                     if '\n' in text:
    #                         lines = self.buffer.split('\n')
    #                         for line in lines[:-1]:
    #                             self.signal.emit('output', line + '\n')
    #                         self.buffer = lines[-1]
                
    #             def flush(self):
    #                 if self.buffer:
    #                     self.signal.emit('output', self.buffer)
    #                     self.buffer = ""
                
    #             def isatty(self): return False
    #             def fileno(self): return -1
    #             def readable(self): return False
    #             def writable(self): return True
    #             def seekable(self): return False
            
    #         qwriter = QueueWriter(self.output_signal)
    #         sys_module.stdout = qwriter
    #         sys_module.stderr = qwriter
            
    #         exit_code = pytest.main(args)
            
    #         qwriter.flush()
    #         sys_module.stdout = old_stdout
    #         sys_module.stderr = old_stderr
    #         os.chdir(original_dir)
            
    #         if exit_code == 0:
    #             self.output_signal.emit('complete', f"\nTests completed successfully (exit code: {exit_code})\n")
    #         else:
    #             self.output_signal.emit('complete', f"\nTests failed (exit code: {exit_code})\n")
        
    #     except Exception as e:
    #         self.output_signal.emit('error', f"\nError running tests: {str(e)}\n")
    #         import traceback
    #         self.output_signal.emit('error', traceback.format_exc())
    #     finally:
    #         self.finished_signal.emit()
    def run_pytest_tests(self):
        """Run pytest tests using multiprocessing"""
        try:
            manager = multiprocessing.Manager()
            output_queue = manager.Queue()
            
            self.output_signal.emit('output', f"Running pytest with args: {self.cmd}\n")
            self.output_signal.emit('output', f"Working directory: {self.working_dir}\n")
            self.output_signal.emit('output', "=" * 60 + "\n")
            
            self.process = multiprocessing.Process(
                target=run_pytest_in_process,
                args=(self.cmd, self.working_dir, output_queue)
            )
            self.process.start()
            
            while True:
                if self._stop_requested:
                    self.output_signal.emit('output', "\nStopping tests...\n")
                    self.process.terminate()
                    self.process.join(timeout=5)
                    if self.process.is_alive():
                        self.process.kill()
                        self.process.join()
                    self.output_signal.emit('complete', "\nTests stopped by user\n")
                    break
                
                try:
                    msg_type, msg_content = output_queue.get(timeout=0.1)
                    if msg_type == 'finished':
                        break
                    elif msg_type == 'output':
                        self.output_signal.emit('output', msg_content)
                    elif msg_type in ['complete', 'error']:
                        self.output_signal.emit(msg_type, msg_content)
                except queue.Empty:
                    if not self.process.is_alive():
                        self.output_signal.emit('complete', "\nProcess terminated\n")
                        break
                    continue
            
            if self.process.is_alive():
                self.process.join()
        
        except Exception as e:
            self.output_signal.emit('error', f"\nError running tests: {str(e)}\n")
            import traceback
            self.output_signal.emit('error', traceback.format_exc())
        finally:
            self.finished_signal.emit()
    def run_k6_tests(self):
        """Run k6 performance tests"""
        try:
            self.output_signal.emit('output', f"Running command: {' '.join(self.cmd)}\n")
            self.output_signal.emit('output', f"Working directory: {self.working_dir}\n")
            self.output_signal.emit('output', "=" * 60 + "\n")
            
            startupinfo = None
            creationflags = 0
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                creationflags = subprocess.CREATE_NO_WINDOW

            
            self.process = subprocess.Popen(
                self.cmd,
                cwd=self.working_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                encoding="utf8",
                errors="replace",
                bufsize=1,
                startupinfo=startupinfo,
                creationflags=creationflags
            )
            
            for line in iter(self.process.stdout.readline, ''):
                if line and not self._stop_requested:
                    self.output_signal.emit('output', line)
            
            self.process.wait()
            
            if self._stop_requested:
                self.output_signal.emit('complete', "\nTests stopped by user\n")
            elif self.process.returncode == 0:
                self.output_signal.emit('complete', f"\nk6 tests completed successfully (exit code: {self.process.returncode})\n")
            else:
                self.output_signal.emit('complete', f"\nk6 tests failed (exit code: {self.process.returncode})\n")
        
        except Exception as e:
            self.output_signal.emit('error', f"\nError running k6 tests: {str(e)}\n")
            import traceback
            self.output_signal.emit('error', traceback.format_exc())
        finally:
            self.finished_signal.emit()
    
    def stop(self):
        """Stop the running process"""
        self._stop_requested = True
        if self.process:
            try:
                if self.test_type == "ui":
                    if self.process.is_alive():
                        self.process.terminate()
                        self.process.join(timeout=3)
                        if self.process.is_alive():
                            self.process.kill()
                            self.process.join()
                else:
                    if self.process.poll() is None:
                        if sys.platform == "win32":
                            import subprocess
                            subprocess.run(
                                ["taskkill", "/F", "/T", "/PID", str(self.process.pid)],
                                capture_output=True,
                                check=False
                            )
                        else:
                            self.process.terminate()
                        self.process.wait(timeout=3)
            except Exception as e:
                self.output_signal.emit('error', f"\nError stopping tests: {str(e)}\n")
    
    def is_running(self):
        """Check if thread is running"""
        return self._is_running

class StopButton(QPushButton):
    """Custom Stop button with forbidden cursor when disabled"""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
    
    def enterEvent(self, event):
        """Override to show forbidden cursor when disabled"""
        if not self.isEnabled():
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.ForbiddenCursor))
        super().enterEvent(event)
    
    def leaveEvent(self, event):
        """Reset cursor when leaving button"""
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        super().leaveEvent(event)

class TestRunnerGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Web Importer Test Runner")
        self.setGeometry(100, 100, 900, 800)
        
        self.base_dir = get_resource_path()
        self.bundled_dir = get_bundled_path()
        
        print(f"Base dir: {self.base_dir}")
        print(f"Bundled dir: {self.bundled_dir}")
        
        self.test_thread = None
        self.output_queue = queue.Queue()
        self.ui_modules = self.load_ui_modules()
        self.perf_modules = self.load_performance_modules()
        
        self.setup_ui()
        self.apply_light_theme()
    
    def apply_light_theme(self):
        """Apply light theme to the application"""
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Base, QColor(248, 249, 250))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Text, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Button, QColor(240, 240, 240))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Link, QColor(0, 123, 255))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 123, 255))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(108, 117, 125))  # ✅ Thêm màu cho placeholder

        
        QApplication.setPalette(palette)
        
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #dee2e6;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QComboBox {
                border: 1px solid #ced4da;
                border-radius: 4px;
                padding: 5px;
                background-color: white;
            }
            QComboBox:hover {
                border-color: #80bdff;
            }
            QComboBox:focus {
                border-color: #80bdff;
                outline: none;
            }
            QComboBox::drop-down {
                border: none;
            }
            QLineEdit {
                border: 1px solid #ced4da;
                border-radius: 4px;
                padding: 8px;
                background-color: white;
                color: #212529;
                font-family: Arial;
                font-size: 10pt;
            }
            QLineEdit:hover {
                border-color: #80bdff;
            }
            QLineEdit:focus {
                border-color: #80bdff;
                outline: none;
            }
            QRadioButton {
                spacing: 5px;
            }
            QRadioButton::indicator {
                width: 18px;
                height: 18px;
                border-radius: 9px;
                border: 2px solid #6c757d;
            }
            QRadioButton::indicator:checked {
                background-color: #007bff;
                border: 2px solid #007bff;
            }
            QRadioButton::indicator:hover {
                border-color: #007bff;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 3px;
                border: 2px solid #6c757d;
            }
            QCheckBox::indicator:checked {
                background-color: #007bff;
                border: 2px solid #007bff;
            }
            QCheckBox::indicator:hover {
                border-color: #007bff;
            }
            
        """)
    
    def load_ui_modules(self):
        """Load UI test modules and their functions"""
        modules = {}
        ui_tests_dir = self.bundled_dir / "tests" / "ui"
        
        print(f"\n=== LOADING UI MODULES ===")
        print(f"UI tests dir: {ui_tests_dir}")
        print(f"UI tests dir exists: {ui_tests_dir.exists()}")
        
        if not ui_tests_dir.exists():
            return modules
        
        for item in ui_tests_dir.iterdir():
            if item.is_dir() and not item.name.startswith('__'):
                display_name = self.format_module_name(item.name)
                functions = []
                for test_file in item.glob("test_*.py"):
                    filename = test_file.name
                    func_name = filename[5:-3]
                    display_func_name = self.format_function_name(func_name)
                    rel_path = test_file.relative_to(self.bundled_dir)
                    functions.append({'display_name': display_func_name, 'file_path': str(rel_path)})
                if functions:
                    modules[display_name] = {'dir_name': item.name, 'functions': sorted(functions, key=lambda x: x['display_name'])}
        
        print(f"Total UI modules loaded: {len(modules)}")
        return modules

    def load_performance_modules(self):
        """Load performance test modules and their functions from JavaScript files"""
        modules = {}
        perf_tests_dir = self.bundled_dir / "tests" / "performance"
        
        print(f"\n=== LOADING PERFORMANCE MODULES ===")
        print(f"Bundled dir: {self.bundled_dir}")
        print(f"Performance tests dir: {perf_tests_dir}")
        print(f"Performance tests dir exists: {perf_tests_dir.exists()}")
        
        if not perf_tests_dir.exists():
            print("Performance tests directory not found!")
            return modules
        
        try:
            items = list(perf_tests_dir.iterdir())
            print(f"Items in performance tests dir ({len(items)}):")
            for item in items:
                print(f"  - {item.name} ({'dir' if item.is_dir() else 'file'})")
        except Exception as e:
            print(f"Error listing performance tests dir: {e}")
            return modules
        
        for item in perf_tests_dir.iterdir():
            if item.is_dir() and not item.name.startswith('__') and not item.name.startswith('.') and item.name != 'lib':
                display_name = self.format_module_name(item.name)
                print(f"\nProcessing performance module: {item.name} -> {display_name}")
                
                functions = []
                
                index_file = item / "index.js"
                if index_file.exists():
                    print(f"Found index.js in {item.name}")
                    exported_functions = self.parse_js_exports(index_file)
                    print(f"Exported functions from index.js: {exported_functions}")
                    
                    for func_name in exported_functions:
                        display_func_name = self.format_function_name(func_name)
                        functions.append({
                            'display_name': display_func_name,
                            'function_name': func_name,
                            'file_path': f"tests/performance/{item.name}/index.js"
                        })
                
                test_js_files = list(item.glob("*.test.js"))
                print(f"Found .test.js files in {item.name}: {[f.name for f in test_js_files]}")
                
                for test_file in test_js_files:
                    if test_file.is_file():
                        filename = test_file.name
                        func_name = filename[:-8]
                        display_func_name = self.format_function_name(func_name)
                        
                        functions.append({
                            'display_name': display_func_name,
                            'function_name': func_name.replace('-', '_'),
                            'file_path': f"tests/performance/{item.name}/{filename}"
                        })
                
                if functions:
                    modules[display_name] = {
                        'dir_name': item.name,
                        'functions': sorted(functions, key=lambda x: x['display_name'])
                    }
                    print(f"Added performance module {display_name} with {len(functions)} functions")
        
        print(f"\n=== SUMMARY ===")
        print(f"Total performance modules loaded: {len(modules)}")
        for module_name, module_info in modules.items():
            print(f"  - {module_name}: {len(module_info['functions'])} functions")
        
        return modules

    def parse_js_exports(self, file_path):
        """Parse JavaScript file to find exported function names"""
        exported_functions = []
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
                import re
                
                pattern1 = r'export\s+function\s+(\w+)\s*\('
                matches1 = re.findall(pattern1, content)
                exported_functions.extend(matches1)
                
                pattern2 = r'export\s*\{\s*([^}]+)\s*\}'
                matches2 = re.findall(pattern2, content)
                for match in matches2:
                    funcs = [f.strip() for f in match.split(',')]
                    exported_functions.extend(funcs)
                
                pattern3 = r'export\s+const\s+\w+\s*=\s*\{\s*([^}]+)\s*\}'
                matches3 = re.findall(pattern3, content)
                for match in matches3:
                    func_pattern = r'(\w+)\s*:'
                    funcs = re.findall(func_pattern, match)
                    exported_functions.extend(funcs)
                    
        except Exception as e:
            print(f"Error parsing {file_path}: {e}")
        
        return list(set(exported_functions))

    def format_module_name(self, dir_name):
        """Convert directory name to display name"""
        return ' '.join(word.capitalize() for word in dir_name.split('_'))
    
    def format_function_name(self, func_name):
        """Convert function name to display name"""
        return ' '.join(word.capitalize() for word in func_name.split('_'))
    def setup_ui(self):
        """Setup the user interface"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        # setup padding
        main_layout.setContentsMargins(40, 40, 40, 40)
        main_layout.setSpacing(15)

        title_label = QLabel("Web Importer Automation Test Runner")
        title_label.setFont(QFont('Arial', 16, QFont.Weight.Bold))
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title_label)
        
        # ========== Test Type ==========
        self.test_type_group_box = QGroupBox("Test Type")
        font = QFont("Arial", 10)
        self.test_type_group_box.setFont(font)
        test_type_layout = QHBoxLayout()
        self.test_type_group = QButtonGroup()
        ui_radio = QRadioButton("UI & API Tests")
        perf_radio = QRadioButton("Performance Tests")
        ui_radio.setFont(font)
        perf_radio.setFont(font)
        ui_radio.setChecked(True)
        self.test_type_group.addButton(ui_radio, 0)
        self.test_type_group.addButton(perf_radio, 1)
        test_type_layout.addWidget(ui_radio)
        test_type_layout.addWidget(perf_radio)
        test_type_layout.addStretch()
        self.test_type_group_box.setLayout(test_type_layout)
        main_layout.addWidget(self.test_type_group_box)

        # ========== UI Options ==========
        self.ui_options_group = QGroupBox("UI Test Options")
        self.ui_options_group.setFont(font)
        ui_options_layout = QVBoxLayout()
        browser_layout = QHBoxLayout()
        browser_label = QLabel("Browser:")
        browser_label.setMinimumWidth(80)
        self.browser_combo = QComboBox()
        self.browser_combo.setFont(font)
        self.browser_combo.view().setFont(font) 
        # Display name -> internal value mapping
        browser_options = [
            ("Chrome", "chrome"),
            ("Edge", "edge"),
            ("Firefox", "firefox"),
            ("WebKit (Safari)", "webkit")
        ]
        
        for display_name, value in browser_options:
            self.browser_combo.addItem(display_name, value)
        # self.browser_combo.addItems(["Chrome", "Edge", "Firefox"])
        self.browser_combo.setMinimumWidth(200)
        browser_layout.addWidget(browser_label)
        browser_layout.addWidget(self.browser_combo, 1)  # ✅ thêm (1) để giữ width đều
        browser_layout.addStretch()
        ui_options_layout.addLayout(browser_layout)
        self.headless_check = QCheckBox("Headless (no browser window)")
        ui_options_layout.addWidget(self.headless_check)
        self.ui_options_group.setLayout(ui_options_layout)
        main_layout.addWidget(self.ui_options_group)

        # ========== Test Selection ==========
        self.test_selection_group_box = QGroupBox("Test Selection")
        self.test_selection_group_box.setFont(font)
        test_selection_layout = QVBoxLayout()
        self.test_selection_group = QButtonGroup()
        all_tests_radio = QRadioButton("All Tests")
        all_tests_radio.setFont(font)
        module_tests_radio = QRadioButton("By Module/Function")
        module_tests_radio.setFont(font)
        all_tests_radio.setChecked(True)
        self.test_selection_group.addButton(all_tests_radio, 0)
        self.test_selection_group.addButton(module_tests_radio, 1)
        test_selection_layout.addWidget(all_tests_radio)
        test_selection_layout.addWidget(module_tests_radio)
        
        module_func_layout = QHBoxLayout()
        module_label = QLabel("Module:")
        module_label.setFont(font)
        module_label.setMinimumWidth(80)
        # self.module_combo = QComboBox()
        self.module_combo = DisabledComboBox()
        self.module_combo.setMinimumWidth(200)
        function_label = QLabel("Function:")

        function_label.setFont(font)
        function_label.setMinimumWidth(80)
        self.function_combo = DisabledComboBox()
        # self.function_combo = QComboBox()
        self.function_combo.setMinimumWidth(200)
        # ✅ Tạo path cho SVG icon (works for both dev & frozen)
        icon_path = get_bundled_path("chevron-down.svg")
        self.set_combobox_arrow_icon(self.browser_combo, icon_path)
        self.set_combobox_arrow_icon(self.module_combo, icon_path)
        self.set_combobox_arrow_icon(self.function_combo, icon_path)

        module_func_layout.addWidget(module_label)
        module_func_layout.addWidget(self.module_combo, 1)
        module_func_layout.addSpacing(20)
        module_func_layout.addWidget(function_label)
        module_func_layout.addWidget(self.function_combo, 1)
        test_selection_layout.addLayout(module_func_layout)
        
        self.test_selection_group_box.setLayout(test_selection_layout)
        main_layout.addWidget(self.test_selection_group_box)
        
        # ========== k6 Arguments ==========
        self.k6_group = QGroupBox("k6 Arguments")
        self.k6_group.setFont(font)
        k6_layout = QVBoxLayout()
        k6_input_layout = QHBoxLayout()
        k6_label = QLabel("Arguments:")
        k6_label.setFont(font)
        k6_label.setMinimumWidth(80)
        self.k6_args_entry = QLineEdit()
        self.k6_args_entry.setPlaceholderText("--vus 10 --duration 30s")
        k6_input_layout.addWidget(k6_label)
        k6_input_layout.addWidget(self.k6_args_entry)
        k6_layout.addLayout(k6_input_layout)
        self.k6_group.setLayout(k6_layout)
        main_layout.addWidget(self.k6_group)

        # ========== Buttons ==========
        button_container = QWidget()
        button_layout = QHBoxLayout(button_container)
        button_layout.setContentsMargins(0, 0, 0, 0)
        self.run_button = QPushButton("Run Tests")
        self.stop_button = StopButton("Stop Tests")  # Use custom StopButton class
        # self.stop_button = QPushButton("Stop Tests")
        clear_button = QPushButton("Clear Output")
        reports_button = QPushButton("Open Reports")
        export_button = QPushButton("Export Results")

        self.run_button.setStyleSheet("""
            background-color: #28a745; 
            color: white; 
            font-weight: bold; 
            padding: 10px 20px; 
            border-radius: 4px;
            font-family: Arial;
            font-size: 10pt;
        """)
        # ✅ Bỏ dòng cursor: forbidden (Qt không hiểu), chỉ set bằng code
        self.stop_button.setStyleSheet("""
            QPushButton {
                background-color: #dc3545; 
                color: white; 
                font-weight: bold; 
                padding: 10px 20px; 
                border-radius: 4px;
                font-family: Arial;
                font-size: 10pt;
            }
            QPushButton:disabled {
                background-color: #e9ecef;
                color: #6c757d;
                font-family: Arial;
                font-size: 10pt;
            }
        """)
        clear_button.setStyleSheet("""
            background-color: #6c757d; 
            color: white; 
            font-weight: bold; 
            padding: 10px 20px; 
            border-radius: 4px;
            font-family: Arial;
            font-size: 10pt;              
            """)
        reports_button.setStyleSheet("""
            background-color: #ffc107; 
            color: black; 
            font-weight: bold; 
            padding: 10px 20px; 
            border-radius: 4px;
            font-family: Arial;
            font-size: 10pt;
            
            """)
        export_button.setStyleSheet("""
            background-color: #007bff; 
            color: white; 
            font-weight: bold; 
            padding: 10px 20px; 
            border-radius: 4px;
            font-family: Arial;
            font-size: 10pt;
            
            """)
        
        self.stop_button.setEnabled(False)

        button_layout.addStretch()
        button_layout.addWidget(self.run_button)
        button_layout.addWidget(self.stop_button)
        button_layout.addWidget(clear_button)
        button_layout.addWidget(reports_button)
        button_layout.addWidget(export_button)
        button_layout.addStretch()
        main_layout.addWidget(button_container)
        
        # ========== Output ==========
        output_label = QLabel("Output:")
        output_label.setFont(QFont('Arial', 10, QFont.Weight.Bold))
        self.output_text = QTextEdit()
        self.output_text.setReadOnly(True)
        self.output_text.setFont(QFont('Arial', 9))
        self.output_text.setStyleSheet("""
            background-color: #212529; 
            color: white;
            border: 2px solid #dee2e6; 
            border-radius: 4px; 
            padding: 5px;
        """)
        main_layout.addWidget(output_label)
        main_layout.addWidget(self.output_text, 1)
        
        # ========== Signal connections ==========
        self.test_type_group.buttonClicked.connect(self.on_test_type_change)
        self.test_selection_group.buttonClicked.connect(self.on_test_selection_change)
        self.module_combo.currentTextChanged.connect(self.on_module_change)
        self.run_button.clicked.connect(self.run_tests)
        self.stop_button.clicked.connect(self.stop_tests)
        clear_button.clicked.connect(self.clear_output)
        reports_button.clicked.connect(self.open_reports)
        export_button.clicked.connect(self.export_results)
        
        self.on_test_type_change()
        self.on_test_selection_change()
    def set_combobox_arrow_icon(self, combobox, icon_path):
        """Set custom arrow icon for QComboBox dropdown button"""
        try:
            # ✅ Convert Path object to string và normalize slashes for CSS
            icon_path_str = str(icon_path).replace('\\', '/')
            
            # ✅ Check if file exists
            if not Path(icon_path).exists():
                print(f"⚠️  Icon file not found: {icon_path}")
                return
            combo_style_with_icon = f"""
                QComboBox {{
                    border: 1px solid #ced4da;
                    border-radius: 4px;
                    padding: 8px 35px 8px 12px;
                    background-color: white;
                    min-width: 200px;
                    min-height: 32px;
                    font-family: Arial;
                    font-size: 10pt;
                }}
                QComboBox:hover {{
                    border: 1px solid #80bdff;
                }}
                QComboBox:focus {{
                    border: 2px solid #007bff;
                    outline: none;
                }}
                QComboBox:disabled {{
                background-color: #e9ecef;
                color: #6c757d;
                border: 1px solid #dee2e6;
            }}
                
                QComboBox::drop-down {{
                    subcontrol-origin: padding;
                    subcontrol-position: top right;
                    width: 50px;
                    border: none;
                    border-left: 1px solid #ced4da;
                    background-color: #f8f9fa;
                    background-image: url('{icon_path_str}');
                    background-repeat: no-repeat;
                    background-position: center;
                    margin: 0px;
                    padding: 0px;
                    border-top-right-radius: 4px;
                    border-bottom-right-radius: 4px;
                }}
                QComboBox::drop-down:hover {{
                    background-color: #e9ecef;
                }}
                
                QComboBox QAbstractItemView {{
                    border: 1px solid #ced4da;
                    background-color: white;
                    selection-background-color: #007bff;
                    selection-color: white;
                    outline: none;
                    font-family: Arial;
                    font-size: 10pt;
                }}
                QComboBox QAbstractItemView::item {{
                    padding: 8px 10px;
                    min-height: 28px;
                }}
                QComboBox QAbstractItemView::item:hover {{
                    background-color: #007bff;
                }}
            """
            
            combobox.setStyleSheet(combo_style_with_icon)
            print(f"Icon set for combobox: {icon_path_str}")
            
        except Exception as e:
            print(f"Error setting icon: {e}")
        

    def get_current_modules(self):
        """Get modules based on current test type"""
        return self.ui_modules if self.test_type_group.checkedId() == 0 else self.perf_modules
    
    def on_module_change(self):
        """Update function dropdown when module changes"""
        selected_module = self.module_combo.currentText()
        current_modules = self.get_current_modules()
        self.function_combo.clear()
        if selected_module in current_modules:
            functions = current_modules[selected_module]['functions']
            function_names = ["All Functions"] + [func['display_name'] for func in functions]
            self.function_combo.addItems(function_names)
    
    def on_test_type_change(self):
        """Update UI based on test type selection"""
        is_ui_test = self.test_type_group.checkedId() == 0
        self.ui_options_group.setVisible(is_ui_test)
        self.k6_group.setVisible(not is_ui_test)
        
        current_modules = self.get_current_modules()
        self.module_combo.clear()
        if current_modules:
            self.module_combo.addItems(sorted(list(current_modules.keys())))
        self.on_module_change()
    
    def on_test_selection_change(self):
        """Update UI based on test selection type"""
        is_module_selection = self.test_selection_group.checkedId() == 1
        self.module_combo.setEnabled(is_module_selection)
        self.function_combo.setEnabled(is_module_selection)

    def build_pytest_command(self):
        """Build pytest command for UI tests"""
        is_frozen = getattr(sys, 'frozen', False)
        
        args = ["-v", "-s"]
        
        
        if is_frozen:
            args.extend(["-p", "no:faulthandler"])
            # args.extend([
            #     "-p", "pytest_html.plugin",
            #     "-p", "pytest_metadata.plugin",
            #     "-p", "pytest_playwright.pytest_playwright",
            # ])
        
        if self.test_selection_group.checkedId() == 1:
            selected_file = self.get_selected_test_file()
            if selected_file:
                args.append(str(self.bundled_dir / selected_file))
            else:
                args.append(str(self.bundled_dir / "tests" / "ui"))
        else:
            args.append(str(self.bundled_dir / "tests" / "ui"))
        
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        report_dir = self.base_dir / f"reports/pytest-report_{timestamp}"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_file = report_dir / "report.html"
        args.extend([f"--html={str(report_file)}", "--self-contained-html"])
        
        video_dir = self.base_dir / f"videos/video_{timestamp}"
        video_dir.mkdir(parents=True, exist_ok=True)
        os.environ["PYTEST_VIDEO_DIR"] = str(video_dir)
        
        browser_type = self.browser_combo.currentData()
        if browser_type in ["chrome", "edge"]:
            args.extend(["--browser", "chromium"])
        else:
            args.extend(["--browser", browser_type])
        args.extend(["--browser-type", browser_type])
        
        if self.headless_check.isChecked():
            args.append("--headless")
        
        return args

    def build_k6_command(self):
        """Build k6 command for performance tests"""
        k6_executable = get_k6_path()
        if not k6_executable:
            QMessageBox.critical(self, "Error", 
                "k6 not found. Please install k6 or ensure k6.exe is in resources/ folder.")
            return None
        
        cmd = [k6_executable, "run"]
        
        k6_args = self.k6_args_entry.text().strip()
        if k6_args:
            cmd.extend(k6_args.split())
        
        if self.test_selection_group.checkedId() == 1:
            test_selection = self.get_selected_test_file()
            if test_selection:
                if isinstance(test_selection, str):
                    cmd.extend(["-e", f"MODULE={test_selection}"])
                elif isinstance(test_selection, dict):
                    cmd.extend(["-e", f"MODULE={test_selection['module']}"])
                    cmd.extend(["-e", f"FUNC={test_selection['function']}"])
        
        cmd.append("main.js")
        return cmd

    def get_selected_test_file(self):
        """Get the selected test file path"""
        if self.test_selection_group.checkedId() != 1:
            return None
        
        selected_module = self.module_combo.currentText()
        selected_function = self.function_combo.currentText()
        
        if not selected_module or not selected_function:
            return None
        
        current_modules = self.get_current_modules()
        module_info = current_modules.get(selected_module)
        if not module_info:
            return None
        
        if self.test_type_group.checkedId() == 1:
            if selected_function == "All Functions":
                return module_info['dir_name']
            else:
                for func in module_info['functions']:
                    if func['display_name'] == selected_function:
                        return {
                            'module': module_info['dir_name'],
                            'function': func['function_name']
                        }
        else:
            if selected_function == "All Functions":
                return f"tests/ui/{module_info['dir_name']}"
            else:
                for func in module_info['functions']:
                    if func['display_name'] == selected_function:
                        return func['file_path']
        
        return None

    def validate_selections(self):
        """Validate user selections before running tests"""
        if self.test_selection_group.checkedId() == 1:
            if not self.module_combo.currentText():
                QMessageBox.warning(self, "Warning", "Please select a module or choose 'All Tests'")
                return False
            if not self.function_combo.currentText():
                QMessageBox.warning(self, "Warning", "Please select a function or choose 'All Tests'")
                return False
        
        if self.test_type_group.checkedId() == 1:
            if not get_k6_path():
                QMessageBox.critical(self, "Error", 
                    "k6 not found. Please install k6 or ensure k6.exe is in resources/ folder.")
                return False
            
            main_js_path = self.bundled_dir / "tests" / "performance" / "main.js"
            if not main_js_path.exists():
                QMessageBox.critical(self, "Error", f"main.js not found in bundled resources")
                return False
        
        return True

    def run_tests(self):
        """Run the tests in a separate thread"""
        if not self.validate_selections():
            return
        
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.output_text.clear()
        
        test_type = "ui" if self.test_type_group.checkedId() == 0 else "performance"
        
        if test_type == "ui":
            command = self.build_pytest_command()
            working_dir = str(self.bundled_dir)
        else:
            command = self.build_k6_command()
            if not command:
                self.on_test_finished()
                return
            working_dir = str(self.bundled_dir / "tests" / "performance")
        
        self.log_message(f"Working Directory: {working_dir}\n")
        self.log_message(f"Test Type: {test_type}\n")
        self.log_message("=" * 60 + "\n")
        
        self.test_thread = TestExecutorThread(test_type, command, working_dir, self.output_queue)
        self.test_thread.output_signal.connect(self.on_test_output)
        self.test_thread.finished_signal.connect(self.on_test_finished)
        self.test_thread.start()
    
    def stop_tests(self):
        """Stop the running tests"""
        if self.test_thread and self.test_thread.is_running():
            self.log_message("\nStopping tests...\n")
            self.test_thread.stop()
            self.stop_button.setEnabled(False)

    
    def on_test_output(self, msg_type, msg):
        """Handle test output messages"""
        self.log_message(msg)
    
    def on_test_finished(self):
        """Handle test completion"""
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        QMessageBox.information(self, "Test Run Finished", "The test execution has completed.")
    
    def log_message(self, message):
        """Add message to output text area"""
        self.output_text.insertPlainText(message)
        self.output_text.verticalScrollBar().setValue(self.output_text.verticalScrollBar().maximum())

    def clear_output(self):
        """Clear the output text area"""
        self.output_text.clear()

    def open_reports(self):
        """Open the reports folder"""
        reports_dir = self.base_dir / "reports"
        if not reports_dir.exists():
            QMessageBox.information(self, "Info", f"Reports folder not found: {reports_dir}")
            return
        QDesktopServices.openUrl(reports_dir.as_uri())

    def export_results(self):
        """Export test results to selected directory"""
        export_dir_str = QFileDialog.getExistingDirectory(self, "Select Export Directory")
        if not export_dir_str:
            return
        
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            export_path = Path(export_dir_str) / f"test_results_{timestamp}"
            export_path.mkdir(parents=True, exist_ok=True)
            
            for folder in ["reports", "videos", "downloads"]:
                src_dir = self.base_dir / folder
                if src_dir.exists():
                    shutil.copytree(src_dir, export_path / folder, dirs_exist_ok=True)
            
            output_content = self.output_text.toPlainText()
            with open(export_path / "test_output.log", "w", encoding="utf-8") as f:
                f.write(output_content)
                
            QMessageBox.information(self, "Success", f"Results exported to: {export_path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to export results: {str(e)}")


if __name__ == '__main__':
    multiprocessing.freeze_support() 
    app = QApplication(sys.argv)
    window = TestRunnerGUI()
    window.show()
    sys.exit(app.exec())