#!/usr/bin/env python3
import argparse
import subprocess
import os
import sys
from datetime import datetime
from pathlib import Path

def get_resource_path(relative_path=""):
    """Get the absolute path to a resource, works for both development and PyInstaller"""
    if getattr(sys, 'frozen', False):
        # Running as PyInstaller bundle - use executable's directory
        base_path = Path(sys.executable).parent
    else:
        # Running as Python script
        base_path = Path(__file__).parent
    
    return base_path / relative_path if relative_path else base_path

def get_bundled_path(relative_path=""):
    """Get path to bundled resources inside .exe (for Python code/tests)"""
    if getattr(sys, 'frozen', False):
        # Running as PyInstaller bundle - use temp extraction folder
        base_path = Path(sys._MEIPASS)
    else:
        # Running as Python script
        base_path = Path(__file__).parent
    
    return base_path / relative_path if relative_path else base_path

def setup_environment():
    """Setup environment variables for Playwright and other tools"""
    # Set Playwright browsers path - từ thư mục .exe
    browsers_path = get_resource_path("resources/browsers")
    if browsers_path.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_path)
        print(f"Using bundled browsers: {browsers_path}")
    else:
        print("No bundled browsers found, using system browsers")
    
    # Add resources to PATH for k6 and other tools
    resources_path = get_resource_path("resources")
    if resources_path.exists():
        current_path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{resources_path}{os.pathsep}{current_path}"

def get_k6_path():
    """Get the path to k6 executable"""
    bundled_k6 = get_resource_path("resources/k6.exe")
    if bundled_k6.exists():
        return str(bundled_k6)
    
    try:
        result = subprocess.run(["where", "k6"], capture_output=True, text=True)
        if result.returncode == 0:
            return "k6"
    except:
        pass
    
    common_paths = [
        "k6.exe",
        "C:/Program Files/k6/k6.exe",
        "C:/tools/k6/k6.exe"
    ]
    
    for path in common_paths:
        if Path(path).exists():
            return path
    
    return None

class RunPytest:
    def __init__(self, args):
        self.args = args
        # Use executable's directory for output
        self.base_dir = get_resource_path()
        # Use bundled path for tests
        self.bundled_dir = get_bundled_path()
        self.perf_dir = get_bundled_path("tests/performance")
        
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        
        # Output directories relative to .exe location
        self.output_dir = self.base_dir / f"reports/report_{timestamp}"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.report_file = str(self.output_dir / "report.html")
        
        self.video_dir = self.base_dir / f"videos/video_{timestamp}"
        self.video_dir.mkdir(parents=True, exist_ok=True)

    def build_pytest_args(self):
        """Build pytest arguments list"""
        args = ["-v"]
        
        if self.args.file:
            # Convert file paths to use bundled directory
            test_files = []
            for f in self.args.file:
                # If absolute path, use as is
                if Path(f).is_absolute():
                    test_files.append(f)
                else:
                    # Relative path - resolve from bundled directory
                    bundled_test = self.bundled_dir / f
                    if bundled_test.exists():
                        test_files.append(str(bundled_test))
                    else:
                        test_files.append(f)
            args.extend(test_files)

        if self.args.include:
            include_expr = " or ".join(self.args.include)
            args.extend(["-m", include_expr])

        if self.args.exclude:
            exclude_expr = " or ".join(self.args.exclude)
            args.extend(["-m", f"not ({exclude_expr})"])

        args.extend(["--html", self.report_file, "--self-contained-html"])

        if self.args.browser_type:
            args.extend(["--browser-type", self.args.browser_type])  # ← SỬA: --browser thay vì --browser-type
        if self.args.headless:
            args.append("--headed=false")  # ← SỬA: --headed=false thay vì --headless

        return args

    def run_pytest(self):
        """Run pytest directly using pytest.main()"""
        os.environ["PYTEST_VIDEO_DIR"] = str(self.video_dir)
        
        try:
            import pytest
        except ImportError:
            print("pytest not found. This should not happen in bundled .exe")
            sys.exit(1)
        
        args = self.build_pytest_args()
        
        # ✅ THÊM: Chỉ định conftest.py path
        conftest_path = self.bundled_dir / "conftest.py"
        if conftest_path.exists():
            # Pytest tự động tìm conftest.py ở cùng thư mục với tests
            # Nhưng để chắc chắn, ta set PYTHONPATH
            sys.path.insert(0, str(self.bundled_dir))
            print(f"Found conftest.py at: {conftest_path}")
        else:
            print(f"conftest.py not found at: {conftest_path}")
        
        print("=" * 60)
        print("Running pytest with args:", args)
        print(f"Videos will be saved to: {self.video_dir}")
        print(f"Reports will be saved to: {self.output_dir}")
        print(f"Working directory: {self.bundled_dir}")
        print("=" * 60)
        
        original_cwd = os.getcwd()
        os.chdir(self.bundled_dir)
        
        try:
            exit_code = pytest.main(args)
            
            if exit_code == 0:
                print("\n" + "=" * 60)
                print("Tests completed successfully!")
                print(f" Report: {self.report_file}")
                print(f" Videos: {self.video_dir}")
                print("=" * 60)
            else:
                print("\n" + "=" * 60)
                print(f" Tests failed with exit code: {exit_code}")
                print("=" * 60)
            
            sys.exit(exit_code)
        finally:
            os.chdir(original_cwd)

    def build_k6_cmd(self):
        k6_executable = get_k6_path()
        if not k6_executable:
            print(" k6 not found. Please install k6 or ensure k6.exe is in resources/")
            sys.exit(2)
        
        if self.args.file:
            selected = self.args.file[0]
        else:
            selected = "main.js"

        if os.path.isabs(selected):
            k6_cwd = os.path.dirname(selected)
            script_name = os.path.basename(selected)
        elif os.path.sep in selected:
            abs_path = self.bundled_dir / selected
            k6_cwd = abs_path.parent
            script_name = abs_path.name
        else:
            k6_cwd = self.perf_dir
            script_name = selected

        script_path = k6_cwd / script_name
        if not script_path.exists():
            print(f" k6 script not found: {script_path}")
            sys.exit(2)

        cmd = [k6_executable, "run", script_name]

        if self.args.k6_args:
            cmd[2:2] = self.args.k6_args

        return cmd, str(k6_cwd)

    def run_k6(self):
        cmd, cwd = self.build_k6_cmd()
        print(f"Running k6 in: {cwd}")
        print("Command:", " ".join(cmd))
        process = subprocess.Popen(cmd, cwd=cwd)
        process.communicate()
        sys.exit(process.returncode)

    def run(self):
        if self.args.performance:
            self.run_k6()
        else:
            self.run_pytest()
    
if __name__ == "__main__":
    setup_environment()
    
    parser = argparse.ArgumentParser(description="Run Pytest (UI) or k6 (performance)")
    parser.add_argument("-f", "--file", nargs="+", help="Test file(s) to run")
    parser.add_argument("-i", "--include", nargs="+", help="Run only tests with these markers")
    parser.add_argument("-e", "--exclude", nargs="+", help="Exclude tests with these markers")
    parser.add_argument("--headless", help="Run browser in headless mode", action="store_true")
    parser.add_argument("--browser-type", choices=["chromium", "chrome", "edge", "firefox", "webkit"],
                    help="Browser for pytest Playwright")
    parser.add_argument("--performance", help="Run performance tests with k6", action="store_true")
    parser.add_argument("--k6-args", nargs="+", help="Pass-through args to k6")

    args = parser.parse_args()
    RunPytest(args).run()