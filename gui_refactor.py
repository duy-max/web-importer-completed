import sys
import subprocess
import os
import multiprocessing
from datetime import datetime
import queue
import shutil
import re
from pathlib import Path
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QRadioButton, QCheckBox, QButtonGroup,
    QTextEdit, QFileDialog, QMessageBox, QGroupBox, QLineEdit
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QDesktopServices, QPalette, QColor, QCursor


def get_resource_path(relative_path=""):
    """
    Get absolute path to resource for both development and PyInstaller.
    Args:
        relative_path: Path relative to executable or script directory
    Returns:
        Path object to the resource
    """
    base_path = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
    return base_path / relative_path if relative_path else base_path


def get_bundled_path(relative_path=""):
    """
    Get path to bundled resources inside .exe temp directory.
    Args:
        relative_path: Path relative to bundle root
    Returns:
        Path object to bundled resource
    """
    base_path = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).parent
    return base_path / relative_path if relative_path else base_path


def get_k6_path():
    """
    Locate k6 executable in bundled resources or system PATH.
    Returns:
        String path to k6 executable or None if not found
    """
    bundled_k6 = get_resource_path("resources/k6.exe")
    if bundled_k6.exists():
        return str(bundled_k6)
    
    try:
        result = subprocess.run(["where", "k6"], capture_output=True, text=True, check=False)
        if result.returncode == 0:
            return "k6"
    except Exception:
        pass
    
    print("k6 not found in bundled resources or system PATH")
    return None


def setup_environment():
    """Setup environment variables for Playwright browsers."""
    browsers_path = get_resource_path("resources/browsers")
    if browsers_path.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_path)
        print(f"Using bundled browsers: {browsers_path}")
    else:
        print("Playwright will use system browsers from default location")


def run_pytest_in_process(cmd, working_dir, output_queue):
    """
    Run pytest in separate process with output capture.
    Args:
        cmd: List of pytest command arguments
        working_dir: Working directory for test execution
        output_queue: Queue for output communication
    """
    import pytest
    import sys as sys_module
    
    original_dir = os.getcwd()
    os.chdir(str(working_dir))
    
    class QueueWriter:
        """Custom writer to redirect stdout/stderr to queue."""
        def __init__(self, queue):
            self.queue = queue
            self.buffer = ""
        
        def write(self, text):
            if not text:
                return
            
            self.buffer += text
            
            if '\n' in self.buffer or '\r' in self.buffer:
                lines = self.buffer.replace('\r\n', '\n').replace('\r', '\n').split('\n')
                
                for line in lines[:-1]:
                    if line.strip():
                        clean_line = re.sub(r'\x1b\[[0-9;]*m', '', line)
                        if "<-" in clean_line:
                            clean_line = clean_line.split("<-")[0].strip()
                        if clean_line.strip():
                            self.queue.put(('output', clean_line + '\n'))
                
                self.buffer = lines[-1]
        
        def flush(self):
            if self.buffer and self.buffer.strip():
                clean_line = re.sub(r'\x1b\[[0-9;]*m', '', self.buffer.strip())
                if "<-" in clean_line:
                    clean_line = clean_line.split("<-")[0].strip()
                if clean_line:
                    self.queue.put(('output', clean_line + '\n'))
                self.buffer = ""
        
        def isatty(self): return False
        def fileno(self): return -1
        def readable(self): return False
        def writable(self): return True
        def seekable(self): return False
    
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
    """Custom ComboBox with forbidden cursor when disabled."""
    
    def enterEvent(self, event):
        if not self.isEnabled():
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.ForbiddenCursor))
        super().enterEvent(event)
    
    def leaveEvent(self, event):
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        super().leaveEvent(event)


class StopButton(QPushButton):
    """Custom Stop button with forbidden cursor when disabled."""
    
    def enterEvent(self, event):
        if not self.isEnabled():
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.ForbiddenCursor))
        super().enterEvent(event)
    
    def leaveEvent(self, event):
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        super().leaveEvent(event)


class TestExecutorThread(QThread):
    """Thread for executing tests without blocking UI."""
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
        """Execute the test command."""
        self._is_running = True
        self._stop_requested = False
        
        if self.test_type == "ui":
            self.run_pytest_tests()
        else:
            self.run_k6_tests()
        
        self._is_running = False
    
    def run_pytest_tests(self):
        """Run pytest tests using multiprocessing."""
        try:
            manager = multiprocessing.Manager()
            output_queue = manager.Queue()
            
            self._emit_test_start_info()
            
            self.process = multiprocessing.Process(
                target=run_pytest_in_process,
                args=(self.cmd, self.working_dir, output_queue)
            )
            self.process.start()
            
            self._process_output_queue(output_queue)
            
            if self.process.is_alive():
                self.process.join()
        
        except Exception as e:
            self._emit_error(e)
        finally:
            self.finished_signal.emit()
    
    def run_k6_tests(self):
        """Run k6 performance tests."""
        try:
            self._emit_test_start_info()
            
            startupinfo, creationflags = self._get_subprocess_config()
            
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
            self._emit_completion_status()
        
        except Exception as e:
            self._emit_error(e)
        finally:
            self.finished_signal.emit()
    
    def stop(self):
        """Stop the running process."""
        self._stop_requested = True
        if not self.process:
            return
        
        try:
            if self.test_type == "ui":
                self._terminate_multiprocessing()
            else:
                self._terminate_subprocess()
        except Exception as e:
            self.output_signal.emit('error', f"\nError stopping tests: {str(e)}\n")
    
    def is_running(self):
        """Check if thread is running."""
        return self._is_running
    
    def _emit_test_start_info(self):
        """Emit test execution start information."""
        self.output_signal.emit('output', f"Running pytest with args: {self.cmd}\n")
        self.output_signal.emit('output', f"Working directory: {self.working_dir}\n")
        self.output_signal.emit('output', "=" * 60 + "\n")
    
    def _emit_error(self, error):
        """Emit error message."""
        self.output_signal.emit('error', f"\nError running tests: {str(error)}\n")
        import traceback
        self.output_signal.emit('error', traceback.format_exc())
    
    def _emit_completion_status(self):
        """Emit test completion status."""
        if self._stop_requested:
            self.output_signal.emit('complete', "\nTests stopped by user\n")
        elif self.process.returncode == 0:
            self.output_signal.emit('complete', f"\nTests completed successfully (exit code: {self.process.returncode})\n")
        else:
            self.output_signal.emit('complete', f"\nTests failed (exit code: {self.process.returncode})\n")
    
    def _get_subprocess_config(self):
        """Get subprocess configuration for hiding CMD window."""
        startupinfo = None
        creationflags = 0
        
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            creationflags = subprocess.CREATE_NO_WINDOW
        
        return startupinfo, creationflags
    
    def _process_output_queue(self, output_queue):
        """Process output from multiprocessing queue."""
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
    
    def _terminate_multiprocessing(self):
        """Terminate multiprocessing process."""
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(timeout=3)
            if self.process.is_alive():
                self.process.kill()
                self.process.join()
    
    def _terminate_subprocess(self):
        """Terminate subprocess process."""
        if self.process.poll() is None:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(self.process.pid)],
                    capture_output=True,
                    check=False
                )
            else:
                self.process.terminate()
            self.process.wait(timeout=3)


class TestRunnerGUI(QMainWindow):
    """Main GUI window for test runner application."""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Web Importer Test Runner")
        self.setGeometry(100, 100, 900, 800)
        
        self.base_dir = get_resource_path()
        self.bundled_dir = get_bundled_path()
        
        self.test_thread = None
        self.output_queue = queue.Queue()
        self.ui_modules = self.load_modules("tests/ui")
        self.perf_modules = self.load_modules("tests/performance", is_performance=True)
        
        self.setup_ui()
        self.apply_light_theme()
    
    def load_modules(self, tests_path, is_performance=False):
        """
        Load test modules and their functions.
        Args:
            tests_path: Relative path to tests directory
            is_performance: Boolean flag for performance tests
        Returns:
            Dictionary of modules with their functions
        """
        modules = {}
        tests_dir = self.bundled_dir / tests_path
        
        if not tests_dir.exists():
            return modules
        
        for item in tests_dir.iterdir():
            if not item.is_dir() or item.name.startswith(('__', '.')) or item.name == 'lib':
                continue
            
            display_name = self._format_display_name(item.name)
            functions = self._load_module_functions(item, is_performance)
            
            if functions:
                modules[display_name] = {
                    'dir_name': item.name,
                    'functions': sorted(functions, key=lambda x: x['display_name'])
                }
        
        return modules
    
    def _load_module_functions(self, module_dir, is_performance):
        """
        Load functions from a module directory.
        Args:
            module_dir: Path to module directory
            is_performance: Boolean flag for performance tests
        Returns:
            List of function dictionaries
        """
        functions = []
        
        if is_performance:
            functions.extend(self._load_performance_functions(module_dir))
        else:
            functions.extend(self._load_ui_functions(module_dir))
        
        return functions
    
    def _load_performance_functions(self, module_dir):
        """Load performance test functions from JavaScript files."""
        functions = []
        
        index_file = module_dir / "index.js"
        if index_file.exists():
            exported_functions = self._parse_js_exports(index_file)
            for func_name in exported_functions:
                functions.append({
                    'display_name': self._format_display_name(func_name),
                    'function_name': func_name,
                    'file_path': f"tests/performance/{module_dir.name}/index.js"
                })
        
        for test_file in module_dir.glob("*.test.js"):
            func_name = test_file.name[:-8]
            functions.append({
                'display_name': self._format_display_name(func_name),
                'function_name': func_name.replace('-', '_'),
                'file_path': f"tests/performance/{module_dir.name}/{test_file.name}"
            })
        
        return functions
    
    def _load_ui_functions(self, module_dir):
        """Load UI test functions from Python files."""
        functions = []
        
        for test_file in module_dir.glob("test_*.py"):
            func_name = test_file.name[5:-3]
            rel_path = test_file.relative_to(self.bundled_dir)
            functions.append({
                'display_name': self._format_display_name(func_name),
                'file_path': str(rel_path)
            })
        
        return functions
    
    def _parse_js_exports(self, file_path):
        """
        Parse JavaScript file to find exported function names.
        Args:
            file_path: Path to JavaScript file
        Returns:
            List of exported function names
        """
        exported_functions = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            patterns = [
                r'export\s+function\s+(\w+)\s*\(',
                r'export\s*\{\s*([^}]+)\s*\}',
                r'export\s+const\s+\w+\s*=\s*\{\s*([^}]+)\s*\}'
            ]
            
            for pattern in patterns:
                matches = re.findall(pattern, content)
                if pattern == patterns[1] or pattern == patterns[2]:
                    for match in matches:
                        funcs = [f.strip() for f in match.split(',')]
                        if pattern == patterns[2]:
                            funcs = re.findall(r'(\w+)\s*:', match)
                        exported_functions.extend(funcs)
                else:
                    exported_functions.extend(matches)
        
        except Exception as e:
            print(f"Error parsing {file_path}: {e}")
        
        return list(set(exported_functions))
    
    def _format_display_name(self, name):
        """Convert snake_case or kebab-case to Title Case."""
        return ' '.join(word.capitalize() for word in name.replace('-', '_').split('_'))
    
    def apply_light_theme(self):
        """Apply light theme styling to application."""
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Base, QColor(248, 249, 250))
        palette.setColor(QPalette.ColorRole.Text, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Button, QColor(240, 240, 240))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 123, 255))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(108, 117, 125))
        
        QApplication.setPalette(palette)
        self.setStyleSheet(self._get_stylesheet())
    
    def _get_stylesheet(self):
        """Get application stylesheet."""
        return """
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
            QLineEdit {
                border: 1px solid #ced4da;
                border-radius: 4px;
                padding: 8px;
                background-color: white;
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
                outline: none;
            }
            QRadioButton:focus {
                outline: none;
            }
            QRadioButton::indicator {
                width: 18px;
                height: 18px;
                border-radius: 9px;
                border: 2px solid #6c757d;
                outline: none;
            }
            QRadioButton::indicator:focus {
                outline: none;
            }
            QRadioButton::indicator:checked {
                background-color: #007bff;
                border: 2px solid #007bff;
                outline: none;
            }
            QRadioButton::indicator:hover {
                border-color: #007bff;
            }
            QCheckBox {
                outline: none;
            }
            QCheckBox:focus {
                outline: none;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 3px;
                border: 2px solid #6c757d;
                outline: none;
            }
            QCheckBox::indicator:focus {
                outline: none;
            }
            QCheckBox::indicator:checked {
                background-color: #007bff;
                border: 2px solid #007bff;
                outline: none;
            }
            QCheckBox::indicator:hover {
                border-color: #007bff;
            }
        """
    
    def setup_ui(self):
        """Setup main user interface."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(40, 40, 40, 40)
        main_layout.setSpacing(15)
        
        self._add_title(main_layout)
        self._add_test_type_section(main_layout)
        self._add_ui_options_section(main_layout)
        self._add_test_selection_section(main_layout)
        self._add_k6_arguments_section(main_layout)
        self._add_buttons(main_layout)
        self._add_output_section(main_layout)
        
        self._connect_signals()
        self.on_test_type_change()
        self.on_test_selection_change()
    
    def _add_title(self, layout):
        """Add title label to layout."""
        title_label = QLabel("Web Importer Automation Test Runner")
        title_label.setFont(QFont('Arial', 16, QFont.Weight.Bold))
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
    
    def _add_test_type_section(self, layout):
        """Add test type selection section."""
        font = QFont("Arial", 10)
        
        self.test_type_group_box = QGroupBox("Test Type")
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
        layout.addWidget(self.test_type_group_box)
    
    def _add_ui_options_section(self, layout):
        """Add UI test options section."""
        font = QFont("Arial", 10)
        
        self.ui_options_group = QGroupBox("UI Test Options")
        self.ui_options_group.setFont(font)
        
        ui_options_layout = QVBoxLayout()
        
        browser_layout = QHBoxLayout()
        browser_label = QLabel("Browser:")
        browser_label.setMinimumWidth(80)
        
        self.browser_combo = QComboBox()
        self.browser_combo.setFont(font)
        self.browser_combo.view().setFont(font)
        
        browser_options = [
            ("Chrome", "chrome"),
            ("Edge", "edge"),
            ("Firefox", "firefox"),
            ("WebKit (Safari)", "webkit")
        ]
        for display_name, value in browser_options:
            self.browser_combo.addItem(display_name, value)
        
        self.browser_combo.setMinimumWidth(200)
        
        browser_layout.addWidget(browser_label)
        browser_layout.addWidget(self.browser_combo, 1)
        browser_layout.addStretch()
        
        ui_options_layout.addLayout(browser_layout)
        
        self.headless_check = QCheckBox("Headless (no browser window)")
        ui_options_layout.addWidget(self.headless_check)
        
        self.ui_options_group.setLayout(ui_options_layout)
        layout.addWidget(self.ui_options_group)
    
    def _add_test_selection_section(self, layout):
        """Add test selection section."""
        font = QFont("Arial", 10)
        
        self.test_selection_group_box = QGroupBox("Test Selection")
        self.test_selection_group_box.setFont(font)
        
        test_selection_layout = QVBoxLayout()
        self.test_selection_group = QButtonGroup()
        
        all_tests_radio = QRadioButton("All Tests")
        module_tests_radio = QRadioButton("By Module/Function")
        all_tests_radio.setFont(font)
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
        
        self.module_combo = DisabledComboBox()
        self.module_combo.setMinimumWidth(200)
        
        function_label = QLabel("Function:")
        function_label.setFont(font)
        function_label.setMinimumWidth(80)
        
        self.function_combo = DisabledComboBox()
        self.function_combo.setMinimumWidth(200)
        
        icon_path = get_bundled_path("chevron-down.svg")
        for combo in [self.browser_combo, self.module_combo, self.function_combo]:
            self._set_combobox_arrow_icon(combo, icon_path)
        
        module_func_layout.addWidget(module_label)
        module_func_layout.addWidget(self.module_combo, 1)
        module_func_layout.addSpacing(20)
        module_func_layout.addWidget(function_label)
        module_func_layout.addWidget(self.function_combo, 1)
        
        test_selection_layout.addLayout(module_func_layout)
        self.test_selection_group_box.setLayout(test_selection_layout)
        layout.addWidget(self.test_selection_group_box)
    
    def _add_k6_arguments_section(self, layout):
        """Add k6 arguments section."""
        font = QFont("Arial", 10)
        
        self.k6_group = QGroupBox("k6 Arguments")
        self.k6_group.setFont(font)
        
        k6_layout = QVBoxLayout()
        k6_input_layout = QHBoxLayout()
        
        k6_label = QLabel("Arguments:")
        k6_label.setFont(font)
        k6_label.setMinimumWidth(80)
        
        self.k6_args_entry = QLineEdit()
        self.k6_args_entry.setPlaceholderText("-e VUS=10 -e ITERATIONS=50")
        
        k6_input_layout.addWidget(k6_label)
        k6_input_layout.addWidget(self.k6_args_entry)
        
        k6_layout.addLayout(k6_input_layout)
        k6_help_label = QLabel("Default values: VUS=10, ITERATIONS=10 (if not specified)")
        k6_help_label.setFont(QFont("Arial", 8))
        k6_help_label.setStyleSheet("""
            color: #6c757d;
            margin-top: 5px;
            margin-left: 80px;
            padding: 2px 0px;
        """)
        k6_layout.addWidget(k6_help_label)
        
        self.k6_group.setLayout(k6_layout)
        layout.addWidget(self.k6_group)
        # self.k6_group.setLayout(k6_layout)
        # layout.addWidget(self.k6_group)
    
    def _add_buttons(self, layout):
        """Add action buttons."""
        button_container = QWidget()
        button_layout = QHBoxLayout(button_container)
        button_layout.setContentsMargins(0, 0, 0, 0)
        
        self.run_button = QPushButton("Run Tests")
        self.stop_button = StopButton("Stop Tests")
        clear_button = QPushButton("Clear Output")
        reports_button = QPushButton("Open Reports")
        export_button = QPushButton("Export Results")
        
        button_styles = {
            self.run_button: "#28a745",
            self.stop_button: "#dc3545",
            clear_button: "#6c757d",
            reports_button: "#ffc107",
            export_button: "#007bff"
        }
        
        for button, color in button_styles.items():
            self._apply_button_style(button, color)
        
        self.stop_button.setEnabled(False)
        
        button_layout.addStretch()
        for button in [self.run_button, self.stop_button, clear_button, reports_button, export_button]:
            button_layout.addWidget(button)
        button_layout.addStretch()
        
        layout.addWidget(button_container)
    
    def _apply_button_style(self, button, bg_color):
        """Apply style to button."""
        text_color = "black" if bg_color == "#ffc107" else "white"
        button.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg_color};
                color: {text_color};
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 4px;
                font-family: Arial;
                font-size: 10pt;
            }}
            QPushButton:disabled {{
                background-color: #e9ecef;
                color: #6c757d;
            }}
        """)
    
    def _add_output_section(self, layout):
        """Add output text section."""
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
        
        layout.addWidget(output_label)
        layout.addWidget(self.output_text, 1)
    
    def _connect_signals(self):
        """Connect UI signals to slots."""
        self.test_type_group.buttonClicked.connect(self.on_test_type_change)
        self.test_selection_group.buttonClicked.connect(self.on_test_selection_change)
        self.module_combo.currentTextChanged.connect(self.on_module_change)
        self.run_button.clicked.connect(self.run_tests)
        self.stop_button.clicked.connect(self.stop_tests)
        self.findChild(QPushButton, None, Qt.FindChildOption.FindDirectChildrenOnly)
        
        for button in self.findChildren(QPushButton):
            if button.text() == "Clear Output":
                button.clicked.connect(self.clear_output)
            elif button.text() == "Open Reports":
                button.clicked.connect(self.open_reports)
            elif button.text() == "Export Results":
                button.clicked.connect(self.export_results)
    
    def _set_combobox_arrow_icon(self, combobox, icon_path):
        """Set custom arrow icon for QComboBox dropdown button."""
        try:
            icon_path_str = str(icon_path).replace('\\', '/')
            
            if not Path(icon_path).exists():
                print(f"Icon file not found: {icon_path}")
                return
            
            combo_style = f"""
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
                QComboBox::drop-down:disabled {{
                    background-color: #e9ecef;
                    border-left: 1px solid #dee2e6;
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
            
            combobox.setStyleSheet(combo_style)
            
        except Exception as e:
            print(f"Error setting icon: {e}")
    
    def get_current_modules(self):
        """Get modules based on current test type."""
        return self.ui_modules if self.test_type_group.checkedId() == 0 else self.perf_modules
    
    def on_module_change(self):
        """Update function dropdown when module changes."""
        selected_module = self.module_combo.currentText()
        current_modules = self.get_current_modules()
        
        self.function_combo.clear()
        
        if selected_module in current_modules:
            functions = current_modules[selected_module]['functions']
            function_names = ["All Functions"] + [func['display_name'] for func in functions]
            self.function_combo.addItems(function_names)
    
    def on_test_type_change(self):
        """Update UI based on test type selection."""
        is_ui_test = self.test_type_group.checkedId() == 0
        
        self.ui_options_group.setVisible(is_ui_test)
        self.k6_group.setVisible(not is_ui_test)
        
        current_modules = self.get_current_modules()
        self.module_combo.clear()
        
        if current_modules:
            self.module_combo.addItems(sorted(list(current_modules.keys())))
        
        self.on_module_change()
    
    def on_test_selection_change(self):
        """Update UI based on test selection type."""
        is_module_selection = self.test_selection_group.checkedId() == 1
        
        self.module_combo.setEnabled(is_module_selection)
        self.function_combo.setEnabled(is_module_selection)
    
    def build_pytest_command(self):
        """Build pytest command for UI tests."""
        is_frozen = getattr(sys, 'frozen', False)
        
        args = ["-v", "-s"]
        
        if is_frozen:
            args.extend(["-p", "no:faulthandler"])
        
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
        """Build k6 command for performance tests."""
        k6_executable = get_k6_path()
        if not k6_executable:
            QMessageBox.critical(self, "Error",
                "k6 not found. Please install k6 or ensure k6.exe is in resources folder.")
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
        """Get the selected test file path."""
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
        """Validate user selections before running tests."""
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
                    "k6 not found. Please install k6 or ensure k6.exe is in resources folder.")
                return False
            
            main_js_path = self.bundled_dir / "tests" / "performance" / "main.js"
            if not main_js_path.exists():
                QMessageBox.critical(self, "Error", "main.js not found in bundled resources")
                return False
        
        return True
    
    def run_tests(self):
        """Run the tests in a separate thread."""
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
        """Stop the running tests."""
        if self.test_thread and self.test_thread.is_running():
            self.log_message("\nStopping tests...\n")
            self.test_thread.stop()
            self.stop_button.setEnabled(False)
    
    def on_test_output(self, msg_type, msg):
        """Handle test output messages."""
        self.log_message(msg)
    
    def on_test_finished(self):
        """Handle test completion."""
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        QMessageBox.information(self, "Test Run Finished", "The test execution has completed.")
    
    def log_message(self, message):
        """Add message to output text area."""
        self.output_text.insertPlainText(message)
        self.output_text.verticalScrollBar().setValue(self.output_text.verticalScrollBar().maximum())
    
    def clear_output(self):
        """Clear the output text area."""
        self.output_text.clear()
    
    def open_reports(self):
        """Open the reports folder."""
        reports_dir = self.base_dir / "reports"
        if not reports_dir.exists():
            QMessageBox.information(self, "Info", f"Reports folder not found: {reports_dir}")
            return
        QDesktopServices.openUrl(reports_dir.as_uri())
    
    def export_results(self):
        """Export test results to selected directory."""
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


def main():
    """Main entry point for the application."""
    setup_environment()
    multiprocessing.freeze_support()
    
    app = QApplication(sys.argv)
    window = TestRunnerGUI()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()