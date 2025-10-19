#!/usr/bin/env python3
"""
Build script for Web Importer Test Runner GUI
Creates a standalone executable using PyInstaller
"""

import os
import sys
import shutil
import subprocess
from pathlib import Path

def check_pyinstaller():
    """Check if PyInstaller is installed"""
    try:
        import PyInstaller
        print("✅ PyInstaller is available")
        return True
    except ImportError:
        print("❌ PyInstaller not found")
        print("📦 Please install it with: pip install pyinstaller")
        return False

def clean_build_dirs():
    """Remove old build and dist directories"""
    dirs_to_clean = ["build", "dist"]
    
    for dir_name in dirs_to_clean:
        if Path(dir_name).exists():
            print(f"🧹 Removing old {dir_name}/ directory...")
            shutil.rmtree(dir_name)
            print(f"✅ Removed {dir_name}/")
    
    print("🧹 Clean build environment ready")

def verify_source_files():
    """Verify that required source files exist"""
    required_files = [
        "pyqt6_gui_dev.py",
        "config.yaml",
        "conftest.py",
        "chevron-down.svg"  # ✅ Thêm check file icon
    ]
    
    required_dirs = [
        # "test_data",
        "tests",
        "corelib",
        "locators", 
        "page"
    ]
    
    missing_files = []
    
    for file_path in required_files:
        if not Path(file_path).exists():
            missing_files.append(file_path)
    
    for dir_path in required_dirs:
        if not Path(dir_path).exists():
            missing_files.append(f"{dir_path}/")
    
    if missing_files:
        print("❌ Missing required files/directories:")
        for item in missing_files:
            print(f"   - {item}")
        return False
    
    print("✅ All required source files found")
    return True

def build_executable():
    """Build the executable using PyInstaller"""
    
    cmd = [
        "pyinstaller",
        "--onefile",
        "--windowed",
        "--name=WebImporterTestRunner",
        "--distpath=dist",
        
        # ========== HIDDEN IMPORTS ==========
        "--hidden-import=PyQt6",
        "--hidden-import=PyQt6.QtCore",
        "--hidden-import=PyQt6.QtGui",
        "--hidden-import=PyQt6.QtWidgets",
        "--hidden-import=allure_pytest",
        "--hidden-import=allure_python_commons",
        "--hidden-import=attrs",
        "--hidden-import=bs4",
        "--hidden-import=certifi",
        "--hidden-import=cffi",
        "--hidden-import=charset_normalizer",
        "--hidden-import=colorama",
        "--hidden-import=cryptography",
        "--hidden-import=greenlet",
        "--hidden-import=idna",
        "--hidden-import=iniconfig",
        "--hidden-import=jinja2",
        "--hidden-import=markupsafe",
        "--hidden-import=msal",
        "--hidden-import=packaging",
        "--hidden-import=playwright.sync_api",
        "--hidden-import=pluggy",
        "--hidden-import=pycparser",
        "--hidden-import=pyee",
        "--hidden-import=pygments",
        "--hidden-import=jwt",
        "--hidden-import=pytest_base_url",
        "--hidden-import=pytest_html.plugin",
        "--hidden-import=pytest_metadata.plugin",
        "--hidden-import=pytest_playwright.pytest_playwright",
        "--hidden-import=slugify",
        "--hidden-import=yaml",
        "--hidden-import=requests",
        "--hidden-import=soupsieve",
        "--hidden-import=text_unidecode",
        "--hidden-import=typing_extensions",
        "--hidden-import=urllib3",
        "--hidden-import=openpyxl",
        "--hidden-import=pytest",
        "--hidden-import=_pytest",
        "--hidden-import=_pytest.config",
        "--hidden-import=_pytest.main",
        "--hidden-import=re",  # ✅ THÊM: cho parse_js_exports()
        
        # ========== COLLECT ALL ==========
        "--collect-all=pytest",
        "--collect-all=_pytest",
        "--collect-all=pluggy",
        "--collect-all=pytest_html",
        "--collect-all=pytest_playwright",
        "--collect-all=pytest_metadata",
        # "--collect-all=PyQt6",  # ✅ THÊM: collect all PyQt6 submodules
        # ========== EXCLUDE UNUSED MODULES ==========
        # ✅ Loại bỏ PyQt6 modules không dùng
        "--exclude-module=PyQt6.QtBluetooth",
        "--exclude-module=PyQt6.QtDBus",
        "--exclude-module=PyQt6.QtDesigner",
        "--exclude-module=PyQt6.QtHelp",
        "--exclude-module=PyQt6.QtMultimedia",
        "--exclude-module=PyQt6.QtMultimediaWidgets",
        "--exclude-module=PyQt6.QtNetwork",
        "--exclude-module=PyQt6.QtNetworkAuth",
        "--exclude-module=PyQt6.QtNfc",
        "--exclude-module=PyQt6.QtOpenGL",
        "--exclude-module=PyQt6.QtOpenGLWidgets",
        "--exclude-module=PyQt6.QtPdf",
        "--exclude-module=PyQt6.QtPdfWidgets",
        "--exclude-module=PyQt6.QtPositioning",
        "--exclude-module=PyQt6.QtPrintSupport",
        "--exclude-module=PyQt6.QtQml",
        "--exclude-module=PyQt6.QtQuick",
        "--exclude-module=PyQt6.QtQuick3D",
        "--exclude-module=PyQt6.QtQuickWidgets",
        "--exclude-module=PyQt6.QtRemoteObjects",
        "--exclude-module=PyQt6.QtSensors",
        "--exclude-module=PyQt6.QtSerialPort",
        "--exclude-module=PyQt6.QtSpatialAudio",
        "--exclude-module=PyQt6.QtSql",
        "--exclude-module=PyQt6.QtSvg",
        "--exclude-module=PyQt6.QtSvgWidgets",
        "--exclude-module=PyQt6.QtTest",
        "--exclude-module=PyQt6.QtTextToSpeech",
        "--exclude-module=PyQt6.QtWebChannel",
        "--exclude-module=PyQt6.QtWebEngineCore",
        "--exclude-module=PyQt6.QtWebEngineQuick",
        "--exclude-module=PyQt6.QtWebEngineWidgets",
        "--exclude-module=PyQt6.QtWebSockets",
        "--exclude-module=PyQt6.QtXml",
        
        # ========== COPY METADATA ==========
        "--copy-metadata=pytest-html",
        "--copy-metadata=pytest-playwright",
        "--copy-metadata=pytest-metadata",
        "--copy-metadata=PyQt6",  # ✅ THÊM
        
        # ========== DATA FILES ==========
        "--add-data", "config.yaml;.",
        # "--add-data", "test_data;test_data",
        "--add-data", "tests;tests",
        "--add-data", "corelib;corelib",
        "--add-data", "locators;locators",
        "--add-data", "page;page",
        "--add-data", "conftest.py;.",
        "--add-data", "chevron-down.svg;.",  # ✅ ĐÃ CÓ - Đúng rồi
        
        "pyqt6_latest.py"
    ]
    
    print("🔨 Building executable...")
    print(f"📋 Command: {' '.join(cmd)}")
    print("-" * 60)
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=False)
        
        exe_path = Path("dist/WebImporterTestRunner.exe")
        if exe_path.exists():
            file_size = exe_path.stat().st_size / (1024 * 1024)
            print("-" * 60)
            print("✅ Build successful!")
            print(f"📦 Executable created: {exe_path}")
            print(f"📏 File size: {file_size:.1f} MB")
            return True
        else:
            print("❌ Build completed but executable not found")
            return False
            
    except subprocess.CalledProcessError as e:
        print("❌ Build failed!")
        print(f"Error code: {e.returncode}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

def check_resources_folder():
    """Check if resources folder exists"""
    resources_path = Path("resources")
    
    print("\n📁 Checking external resources...")
    
    if not resources_path.exists():
        print("⚠️  resources/ folder not found")
        print("ℹ️  You can create it and add:")
        print("   - browsers/ (Playwright browser binaries)")
        print("   - k6.exe (k6 performance testing tool)")
        return False
    
    expected_items = ["browsers", "k6.exe"]
    found_items = []
    missing_items = []
    
    for item in expected_items:
        item_path = resources_path / item
        if item_path.exists():
            found_items.append(item)
        else:
            missing_items.append(item)
    
    if found_items:
        print("✅ Found in resources/:")
        for item in found_items:
            print(f"   - {item}")
    
    if missing_items:
        print("⚠️  Missing in resources/:")
        for item in missing_items:
            print(f"   - {item}")
        print("ℹ️  Application will use system k6 and Playwright browsers if available")
    
    return True

def print_distribution_info():
    """Print distribution information"""
    print("\n" + "=" * 60)
    print("📦 DISTRIBUTION INFORMATION")
    print("=" * 60)
    print("To distribute the Web Importer Test Runner:")
    print("")
    print("1️⃣  The executable file:")
    print("   📁 dist/WebImporterTestRunner.exe")
    print("")
    print("2️⃣  Optional: resources folder (for bundled k6 & browsers):")
    print("   📁 resources/")
    print("   ├── browsers/  (Playwright browser binaries - optional)")
    print("   └── k6.exe     (k6 performance testing tool - optional)")
    print("")
    print("📋 Minimal deployment (if system has k6 & Playwright):")
    print("   your-app-folder/")
    print("   └── WebImporterTestRunner.exe")
    print("")
    print("📋 Full deployment (with bundled resources):")
    print("   your-app-folder/")
    print("   ├── WebImporterTestRunner.exe")
    print("   └── resources/")
    print("       ├── browsers/")
    print("       └── k6.exe")
    print("")
    print("✅ WHAT'S BUNDLED IN .EXE:")
    print("   - All Python code")
    print("   - All tests (UI & Performance)")
    print("   - Test data")
    print("   - Config files")
    print("   - UI icons (chevron-down.svg)")
    print("")
    print("⚠️  IMPORTANT:")
    print("   - Users don't need Python installed")
    print("   - The .exe will create reports/ and videos/ folders automatically")
    print("   - If resources/ folder not found, app will use system k6 & browsers")
    print("=" * 60)

def main():
    """Main build function"""
    print("🚀 Web Importer Test Runner - Build Script")
    print("=" * 50)
    
    if not check_pyinstaller():
        sys.exit(1)
    
    if not verify_source_files():
        sys.exit(1)
    
    clean_build_dirs()
    check_resources_folder()
    
    print("\n🔨 Starting build process...")
    if not build_executable():
        sys.exit(1)
    
    print_distribution_info()
    print("\n🎉 Build process completed successfully!")

if __name__ == "__main__":
    main()