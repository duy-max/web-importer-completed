
from __future__ import annotations
import imaplib
import email
from email.parser import BytesParser
from email.policy import default
from email.message import Message
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import re
import time
from pathlib import Path
from corelib import logger as _logger

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None  

logger = _logger.Logger(prefix="email", log_level="INFO")

# ======================================================================
# Helpers thời gian
# ======================================================================
def mark_now_utc() -> datetime:
    """
    Return the current UTC datetime and log an anchor timestamp.

    Returns:
        datetime: timezone-aware current UTC datetime.
    """
    now = datetime.now(timezone.utc)
    logger.info(f"[mark_now_utc] anchor={now.isoformat()}")
    return now

# ======================================================================
# Kết nối & tìm email
# ======================================================================
def _open_imap(server: str, port: int, username: str, password: str):
    """
    Connect to an IMAP server over SSL and log in.

    Args:
        server: IMAP server hostname or IP.
        port: IMAP SSL port number.
        username: login username.
        password: login password.

    Returns:
        imaplib.IMAP4_SSL: an authenticated IMAP4_SSL connection.
    """
    logger.info(f"[IMAP] connect {server}:{port} as {username}")
    m = imaplib.IMAP4_SSL(server, port)
    m.login(username, password)
    return m

def _imap_search(imap_conn: imaplib.IMAP4_SSL, criteria: str) -> List[bytes]:
    """
    Run an IMAP SEARCH with given criteria and return message IDs.

    Args:
        imap_conn: authenticated IMAP4_SSL connection.
        criteria: IMAP search criteria string (e.g. '(FROM "x" SINCE 01-Jan-2025)').

    Returns:
        List[bytes]: list of message id bytes; empty list on no results or error.
    """
    status, data = imap_conn.search(None, criteria)
    if status != "OK":
        return []
    if not data or not data[0]:
        return []
    return data[0].split()

def _parse_msg_date(msg: Message) -> Optional[datetime]:
    """
    Parse the 'Date' header of an email Message into UTC datetime.

    Args:
        msg: email.message.Message object.

    Returns:
        Optional[datetime]: timezone-aware datetime in UTC, or None if parsing fails.
    """
    raw = msg.get("date")
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

# ======================================================================
# Trích xuất body & link
# ======================================================================
def _extract_body(msg: Message) -> tuple[str, str]:
    """
    Extract plain text and HTML bodies from an email Message.

    Args:
        msg: email.message.Message to extract from.

    Returns:
        tuple[str, str]: (plain_text, html_text). Empty strings if not present.
    """
    plain, html = "", ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            try:
                payload = part.get_payload(decode=True) or b""
                text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            except Exception:
                text = ""
            if ctype == "text/plain" and not plain:
                plain = text
            elif ctype == "text/html" and not html:
                html = text
    else:
        ctype = (msg.get_content_type() or "").lower()
        payload = msg.get_payload(decode=True) or b""
        text = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/html":
            html = text
        else:
            plain = text
    return plain, html

def _extract_all_links(text: str) -> List[str]:
    """
    Find all HTTP/HTTPS links in the given text.

    Args:
        text: input string to search.

    Returns:
        List[str]: list of URL strings found; empty list if none.
    """
    if not text:
        return []
    pattern = re.compile(r"https?://[^\s\"'<>()]+", re.IGNORECASE)
    return pattern.findall(text)

# ======================================================================
# Parse nội dung email Excel
# ======================================================================
def parse_excel_email_details(subject: str, sender: str, html_body: str, plain_body: str) -> Dict[str, Any]:
    """
    Parse details from an Excel-related email.

    The parser prefers HTML body when available, falls back to plain text.
    It extracts fields like make, function_name, version, enum_version,
    download_url, raw_links, and truncated raw_html/raw_text for debugging.

    Args:
        subject: email Subject header.
        sender: email From header.
        html_body: HTML body string (may be empty).
        plain_body: plain text body string (may be empty).

    Returns:
        Dict[str, Any]: dictionary with keys:
            - subject, from, make, function_name, version, enum_version,
            - download_url, raw_links, raw_html, raw_text
    """
    source = html_body or plain_body
    details = {
        "subject": subject,
        "from": sender,
        "make": None,
        "function_name": None,
        "version": None,
        "enum_version": None,
        "download_url": None,
        "raw_links": [],
        "raw_html": html_body[:4000] if html_body else "",
        "raw_text": plain_body[:4000] if plain_body else ""
    }

    # Lấy link “Download Excel File” (ưu tiên anchor chứa text “Download Excel”)
    if html_body and BeautifulSoup:
        try:
            soup = BeautifulSoup(html_body, "html.parser")
            # Anchor theo text
            a_tag = soup.find("a", string=re.compile(r"Download\s+Excel", re.IGNORECASE))
            if a_tag and a_tag.get("href"):
                details["download_url"] = a_tag.get("href").strip()
            # Nếu chưa thấy, lấy anchor đầu có .zip
            if not details["download_url"]:
                z = soup.find("a", href=re.compile(r"\.zip($|\?)", re.IGNORECASE))
                if z and z.get("href"):
                    details["download_url"] = z.get("href").strip()
        except Exception:
            pass

    if not details["download_url"]:
        # fallback tìm link .zip bằng regex
        zip_links = [l for l in _extract_all_links(source) if l.lower().endswith(".zip") or ".zip?" in l.lower()]
        if zip_links:
            details["download_url"] = zip_links[0]

    # Lấy danh sách tất cả links (debug / cần thiết)
    details["raw_links"] = _extract_all_links(source)

    # Regex các trường bên trong list <li> (HTML) hoặc dòng text
    patterns = {
        "make": r"[Mm]ake:\s*</?strong>?\s*([^<\n\r]+)",
        "function_name": r"[Ff]unction\s*Name:\s*</?strong>?\s*([^<\n\r]+)",
        "version": r"[Vv]ersion:\s*</?strong>?\s*([^<\n\r]+)",
        "enum_version": r"[Ee]num\s*[Vv]ersion:\s*</?strong>?\s*([^<\n\r]+)",
    }

    for key, pat in patterns.items():
        m = re.search(pat, source, re.IGNORECASE)
        if m:
            details[key] = m.group(1).strip()

    # Làm sạch giá trị 'null'
    if details["enum_version"] and details["enum_version"].lower() == "null":
        details["enum_version"] = None

    return details

def fetch_latest_email(imap_server: str,imap_port: int,username: str,password: str,sender_filter: str,cutoff_dt_utc: Optional[datetime],
    subject_keyword: str ,  delivery_wait: int = 5,max_search_days: int = 7,download_first_match: bool = True
) -> Optional[Dict[str, Any]]:
    """
    Search IMAP INBOX and return the latest email matching filters.

    Args:
        imap_server: IMAP server hostname.
        imap_port: IMAP SSL port.
        username: IMAP username.
        password: IMAP password.
        sender_filter: substring to match in the From header.
        cutoff_dt_utc: if provided, only return emails with Date >= this UTC datetime.
        subject_keyword: keyword that must appear in subject (case-insensitive).
        delivery_wait: seconds to wait once before searching (allow delivery).
        max_search_days: (unused detail) maximum days to look back for safety.
        download_first_match: (unused) whether to stop at first match.

    Returns:
        Optional[Dict[str, Any]]: parsed details dict for the matched email, or None if not found.
    """
    if cutoff_dt_utc and cutoff_dt_utc.tzinfo is None:
        raise ValueError("cutoff_dt_utc phải timezone-aware (UTC).")

    logger.info(f"[ExcelMail] WAIT {delivery_wait}s for email delivery...")
    time.sleep(delivery_wait)

    if cutoff_dt_utc:
        since_date = cutoff_dt_utc.date()
        since_date_str = since_date.strftime("%d-%b-%Y")
    else:
        since_date_str = datetime.now(timezone.utc).strftime("%d-%b-%Y")

    criteria = f'(FROM "{sender_filter}" SINCE {since_date_str})'
    logger.info(f"[ExcelMail] search criteria: {criteria}")

    imap_conn = None
    try:
        imap_conn = _open_imap(imap_server, imap_port, username, password)
        imap_conn.select("INBOX")

        ids = _imap_search(imap_conn, criteria)
        if not ids:
            logger.info("[ExcelMail] no email IDs found.")
            return None

        logger.info(f"[ExcelMail] total matched by search (date-only) = {len(ids)}")

        # Duyệt mới nhất trước
        for eid in reversed(ids):
            status, data = imap_conn.fetch(eid, "(RFC822)")
            if status != "OK" or not data:
                continue

            msg = BytesParser(policy=default).parsebytes(data[0][1])
            subject = msg.get("subject") or ""
            sender = msg.get("from") or ""
            received_dt = _parse_msg_date(msg)

            logger.info(f"  • [{received_dt}] {subject} - From: {sender}")

            # Lọc thời gian
            if cutoff_dt_utc and received_dt and received_dt < cutoff_dt_utc:
                logger.info("    ↳ Skip (older than cutoff)")
                continue

            # Lọc subject
            if subject_keyword.lower() not in subject.lower():
                logger.info(f"    ↳ Skip (subject lacks '{subject_keyword}')")
                continue

            # Lọc sender
            if sender_filter.lower() not in sender.lower():
                logger.info("    ↳ Skip (sender mismatch)")
                continue

            logger.info("   ✅ MATCH: subject contains keyword & time >= cutoff")

            # Chỉ parse Excel nếu keyword là "Excel"
            if subject_keyword.lower() == "excel":
                plain_body, html_body = _extract_body(msg)
                details = parse_excel_email_details(subject, sender, html_body, plain_body)
            else:
                # Chỉ trả về subject & sender cho các loại email khác
                details = {
                    "subject": subject,
                    "from": sender,
                    "received_at": received_dt.isoformat() if received_dt else None,
                    "message_id": eid.decode()
                }

            return details

        logger.info("[ExcelMail] no matching email after cutoff.")
        return None
    finally:
        try:
            if imap_conn:
                imap_conn.logout()
        except Exception:
            pass


# ======================================================================
# Hàm wrapper chờ (poll) đến khi có email Excel
# ======================================================================
def wait_for_excel_email(imap_server: str,imap_port: int,username: str,password: str,sender_filter: str,cutoff_dt_utc: datetime,
    subject_keyword: str,delivery_wait: int = 5,timeout: int = 180,interval: int = 8,
) -> Dict[str, Any]:
    """
    Poll the IMAP inbox until an email matching the filters is found or timeout.

    Args:
        imap_server: IMAP server hostname.
        imap_port: IMAP SSL port.
        username: IMAP username.
        password: IMAP password.
        sender_filter: substring to match in the From header.
        cutoff_dt_utc: only consider emails with Date >= this UTC datetime.
        subject_keyword: keyword that must appear in subject (case-insensitive).
        delivery_wait: seconds to wait before first search.
        timeout: overall timeout in seconds.
        interval: seconds between polling attempts.

    Returns:
        Dict[str, Any]: parsed details of the matched email.

    Raises:
        TimeoutError: if no matching email is found within the timeout.
    """
    start = time.time()
    attempt = 0
    logger.info(f"[ExcelMail] START wait | cutoff={cutoff_dt_utc.isoformat()} | timeout={timeout}s | interval={interval}s")
    while time.time() - start < timeout:
        attempt += 1
        remain = timeout - int(time.time() - start)
        logger.info(f"[ExcelMail] attempt={attempt} remain={remain}s")

        result = fetch_latest_email(
            imap_server=imap_server,
            imap_port=imap_port,
            username=username,
            password=password,
            sender_filter=sender_filter,
            cutoff_dt_utc=cutoff_dt_utc,
            subject_keyword=subject_keyword,
            delivery_wait=delivery_wait if attempt == 1 else 0,  # chỉ sleep ở vòng đầu
        )
        if result:
            logger.info(f"[ExcelMail] FOUND Excel email: {result.get('subject')}")
            return result

        logger.info("[ExcelMail] not found yet, sleep...")
        time.sleep(interval)

    raise TimeoutError("Không tìm thấy email Excel trong thời gian chờ.")

# ======================================================================
# Tiện ích lưu file (tùy chọn)
# ======================================================================

