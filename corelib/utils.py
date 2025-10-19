try:
    import time
    import hmac
    import hashlib
    import yaml
    import platform
    import json
    from corelib import logger
    from yaml.scanner import ScannerError
    from json.decoder import JSONDecodeError
    from pathlib import Path
    import re
    import requests


except ImportError as imp_err:
    print('There was an error importing files - From %s' % __file__)
    print('\n---{{{ Failed - ' + format(imp_err) + ' }}}---\n')
    raise

logger = logger.Logger(prefix="utils", log_level="INFO")


def convert_value_type(value: str):
    """
    Convert a string value to its appropriate type.

    Args:
        value: The string value to convert.

    Returns:
        The converted value as a boolean, number, or string.
    """
    # Trim whitespace
    value = value.strip()

    # Remove quotes if present
    if (value.startswith("'") and value.endswith("'")) or \
       (value.startswith('"') and value.endswith('"')):
        return value[1:-1]

    # Convert boolean
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False

    # Convert number
    if value.replace(".", "", 1).isdigit():
        # support both int and float
        return int(value) if value.isdigit() else float(value)

    # Return as string
    return value


def handle_role_locator(rest: str):
    """
    Parse a role-based locator string into a structured dictionary.

    Args:
        rest: The role-based locator string (e.g., "button|name=Login").

    Returns:
        A dictionary with the method and arguments for the locator.
    """
    # Ví dụ: rest = "button|name=Login"
    parts = rest.split("|")
    role_name = parts[0]  # "button"
    option_strings = parts[1:]  # ["name=Login"]

    options = {}

    for option_string in option_strings:
        if "=" in option_string:
            key, value = option_string.split("=", 1)
            options[key] = convert_value_type(value)

    return {"method": "role", "args": [role_name, options]}


def extract_locator_to_element(locator: str):
    """
    Extract the method and arguments from a locator string.

    Args:
        locator: The locator string (e.g., "role:button|name=Login").

    Returns:
        A dictionary with the method and arguments for the locator.

    Raises:
        ValueError: If the locator format is invalid.
    """
    # Bước 1: Tách method và phần còn lại
    colon_index = locator.find(":")
    if colon_index == -1:
        raise ValueError(f"Invalid locator format: {locator}")

    method = locator[:colon_index]
    rest = locator[colon_index + 1:]

    # Bước 2: Xử lý riêng cho role
    if method == "role":
        return handle_role_locator(rest)
    
    if method == "id":
        if not rest.startswith("#"):
            rest = f"#{rest}"
        return {"method" :"id", "args":[rest]}


    # Bước 3: Các trường hợp khác
    return {"method": method, "args": [rest]}


# --- Ví dụ sử dụng ---
# print(extract_locator_to_element("placeholder:Username"))
# → {'method': 'placeholder', 'args': ['Username']}
#
# print(extract_locator_to_element("role:button|name=Login"))
# → {'method': 'role', 'args': ['button', {'name': 'Login'}]}
#
# print(extract_locator_to_element("role:button|name='Login'"))
# → {'method': 'role', 'args': ['button', {'name': 'Login'}]}
#
# print(extract_locator_to_element("role:input|disabled=true"))
# → {'method': 'role', 'args': ['input', {'disabled': True}]}
#
# print(extract_locator_to_element("role:button|tabIndex=5"))
# → {'method': 'role', 'args': ['button', {'tabIndex': 5}]}



def read_config_file(file):
    """
    Read a configuration file in YAML or JSON format.

    Args:
        file: The path to the configuration file.

    Returns:
        The parsed content of the configuration file.

    Raises:
        Exception: If the file type is unsupported or contains syntax errors.
    """
    with open(file, 'r') as f:
        try:
            return yaml.load(f, Loader=yaml.UnsafeLoader)
        except ScannerError:
            try:
                return json.load(f)
            except JSONDecodeError:
                raise Exception('The config file type is not supported or the config syntax got errors.')
            
def soft_format(text, format_func):
    """
    Safely format a value using a given formatting function.

    Args:
        text: The value to format.
        format_func: The formatting function to apply.

    Returns:
        The formatted value, or the original value if formatting fails.
    """
    try:
        return format_func(text)
    except (ValueError, TypeError):
        return text

def group_tabular_data(header: list | tuple, contents: list | tuple, row=None, playwright_index=False):
    """
    Group tabular data into rows based on headers.

    Args:
        header: List or tuple of column headers.
        contents: List or tuple of cell values.
        row: Optional row index to return (1-based or 0-based depending on playwright_index).
        playwright_index: Whether to use 0-based indexing for rows.

    Returns:
        A list of dictionaries representing rows, or a single dictionary for the specified row.
    """
    if not contents:
        return {} if row is not None else []

    if len(contents) % len(header) != 0:
        return {}

    data_partition = [contents[i:i + len(header)] for i in range(0, len(contents), len(header))]

    # Nếu không truyền row -> return all rows
    if row is None:
        return [{field: line_data[i] for i, field in enumerate(header)} for line_data in data_partition]

    # Nếu row có truyền
    if playwright_index:
        # Playwright: row=0 → dòng đầu tiên trong DOM (kể cả dummy)
        if 0 <= row < len(data_partition):
            return {field: data_partition[row][i] for i, field in enumerate(header)}
    else:
        # Logic cũ: row=1 → dòng đầu tiên hiển thị
        if 1 <= row <= len(data_partition):
            return {field: data_partition[row - 1][i] for i, field in enumerate(header)}

    return {}

def parse_fields_to_dict(fields: list[str]) -> dict:
    """
    Parse a list of "key: value" strings into a dictionary.

    Args:
        fields: List of strings in "key: value" format.

    Returns:
        A dictionary with normalized keys and their corresponding values.
    """
    result = {}
    for line in fields:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        normalized_key = key.strip().lower().replace(" ", "_").replace(":", "")
        result[normalized_key] = value.strip()
    return result


def find_import_file(make_name: str, function_name: str, test_case: str = "", folder: str = "test_data") -> Path:
    """
    Find a .zip file in the test_data folder matching a specific naming pattern.

    Args:
        make_name: The make name to match.
        function_name: The function name to match.
        test_case: Optional test case name to match.
        folder: The folder to search in (default: "test_data").

    Returns:
        Path: The path to the most recently modified matching file.

    Raises:
        FileNotFoundError: If no matching file is found.
    """
    proj_root = Path(__file__).resolve().parents[1]
    data_dir = proj_root / folder
    if not data_dir.exists():
        raise FileNotFoundError(f"Test data folder not found: {data_dir}")

    def norm(s: str) -> str:
        return re.sub(r"\W+", "", (s or "")).lower()

    mk = norm(make_name)
    fn = norm(function_name)
    tc = norm(test_case)
    expected_stem = norm(f"{make_name}_{function_name}" + (f"_{test_case}" if test_case else ""))

    exact: list[Path] = []
    loose: list[Path] = []
    scanned: list[str] = []

    for p in data_dir.rglob("*.zip"):
        stem_norm = norm(p.stem)
        scanned.append(str(p))
        # exact match tất cả
        if stem_norm == expected_stem:
            exact.append(p)
        # loose match: ít nhất make + function, test_case nếu có thì cũng match
        elif mk in stem_norm and fn in stem_norm and (not tc or tc in stem_norm):
            loose.append(p)

    def pick(cands: list[Path]) -> Path | None:
        if not cands:
            return None
        cands.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        return cands[0]

    chosen = pick(exact) or pick(loose)
    if not chosen:
        raise FileNotFoundError(
            f"No .zip matched file '{make_name}_{function_name}_{test_case}.zip' in {data_dir}\n"
            f"Scanned zips:\n- " + "\n- ".join(scanned)
        )

    logger.info(f"[import_excel] chosen file: {chosen}")
    return chosen


# def find_import_file(make_name: str, function_name: str, test_case: str , folder: str = "test_data") -> Path:
#     """
#     Tìm file .zip trong test_data theo dạng tên ghép: {make_name}_{function_name}.zip (không phân biệt hoa/thường, bỏ ký tự đặc biệt).
#     - Ưu tiên khớp "exact" theo stem (tên file không tính .zip).
#     - Fallback: stem chứa cả make và function.
#     - Quét đệ quy mọi thư mục con của test_data.
#     Trả về: Path file mới nhất nếu có nhiều kết quả.
#     """
#     proj_root = Path(__file__).resolve().parents[1]  # d:\webimporter
#     data_dir = proj_root / folder
#     if not data_dir.exists():
#         raise FileNotFoundError(f"Test data folder not found: {data_dir}")

#     def norm(s: str) -> str:
#         return re.sub(r"\W+", "", (s or "")).lower()

#     mk = norm(make_name)
#     fn = norm(function_name)
#     expected_stem = norm(f"{make_name}_{function_name}")  # ví dụ: mitsubishi_networkscan -> mitsubishinetworkscan

#     exact: list[Path] = []
#     loose: list[Path] = []
#     scanned: list[str] = []

#     for p in data_dir.rglob("*.zip"):
#         stem_norm = norm(p.stem)            # tên file không tính .zip
#         scanned.append(str(p))
#         if stem_norm == expected_stem:
#             exact.append(p)
#         elif mk in stem_norm and fn in stem_norm:
#             loose.append(p)

#     def pick(cands: list[Path]) -> Path | None:
#         if not cands:
#             return None
#         cands.sort(key=lambda x: x.stat().st_mtime, reverse=True)
#         return cands[0]

#     chosen = pick(exact) or pick(loose)
#     if not chosen:
#         raise FileNotFoundError(
#             f"No .zip matched file '{make_name}_{function_name}.zip' in {data_dir}\n"
#             f"Scanned zips:\n- " + "\n- ".join(scanned)
#         )

#     logger.info(f"[import_excel] chosen file: {chosen}")
#     return chosen

def download_file(url: str, file_name: str | Path, out_dir: str | Path = "downloads"):
    """
    Download a file from a URL and save it to a specified directory.

    Args:
        url: The URL of the file to download.
        file_name: The name to save the file as.
        out_dir: The directory to save the file in (default: "downloads").

    Returns:
        Path: The path to the downloaded file.

    Raises:
        requests.exceptions.RequestException: If the download fails.
    """
    proj_root = Path(__file__).resolve().parents[1]  # d:\webimporter
    down_dir = proj_root / out_dir
    down_dir.mkdir(parents=True, exist_ok=True)
    file_path = down_dir / Path(file_name).name
    logger.info(f"[download] GET {url}")
    r = requests.get(url, stream=True, timeout=120)
    r.raise_for_status()
    with open(file_path, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)
    logger.info(f"[download] saved -> {file_path.resolve()}")
    return file_path