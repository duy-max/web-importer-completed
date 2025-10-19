from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import Locator, expect
from corelib import utils, logger
from playwright.sync_api import Response
from typing import Callable, Any
import random
import time


BY_MAP = {
    "role": "get_by_role",
    "text": "get_by_text",
    "placeholder": "get_by_placeholder",
    "label": "get_by_label",
    "alt-text": "get_by_alt_text",
    "title": "get_by_title",
    "test-id": "get_by_test_id",
    "id": "locator",
    "xpath":"locator"
}



DEFAULT_TIMEOUT = 30_000  # 30s

class WebHandler:
    def __init__(self, page):
        self.page = page
        self.logger = logger.Logger(prefix="WebHandler", log_level= "INFO")
    
    def click_element(self, locator: str | Locator, timeout: int = DEFAULT_TIMEOUT) -> None:
        """
        Click an element resolved from a locator.

        Args:
            locator: locator string or Locator object.
            timeout: click timeout in milliseconds.

        Raises:
            Exception on timeout or failure.
        """
        try:
            locator_obj = self._resolve_locator(locator)
            # highlight trước khi click
            self.highlight_flash_element(locator_obj)
            locator_obj.click(timeout = timeout)
            self.logger.info(f"Clicked: {locator}")
        except PlaywrightTimeoutError:
            raise Exception(f"Timeout {timeout/1000}s khi click {locator}")
    
    def fill_element(self, locator: str | Locator, value: str, timeout: int = DEFAULT_TIMEOUT) -> None:
        """
        Fill text into an input element.

        Args:
            locator: locator string or Locator object.
            value: text to fill.
            timeout: fill timeout in milliseconds.

        Raises:
            Exception on timeout or failure.
        """
        try:
            locator_obj = self._resolve_locator(locator)
            locator_obj.fill(value, timeout=timeout)
            self.logger.info(f"Filled '{value}' into: {locator}")

        except PlaywrightTimeoutError:
            raise Exception(f"Timeout {timeout/1000}s khi fill {locator}")
        
    def highlight_flash_element(
        self, 
        locator: str | Locator, 
        duration: float = 0.3, 
        color: str = "red", 
        border: int = 2, 
        flashes: int = 3
    ) -> None:
        """
        Temporarily change element style to visually flash a highlight.

        Args:
            locator: locator string or Locator object.
            duration: seconds to hold each highlight state.
            color: highlight border color.
            border: border width in pixels.
            flashes: number of highlight cycles.

        Returns:
            None
        """
        locator_obj = self._resolve_locator(locator)

        # Lấy style gốc
        original_style = locator_obj.evaluate("el => el.getAttribute('style') || ''")
        highlight_style = f"{original_style}; border: {border}px dashed {color};"

        for _ in range(flashes):
            # Set highlight style
            locator_obj.evaluate(
                "(el, style) => el.setAttribute('style', style)", 
                highlight_style
            )
            time.sleep(duration)

            # Set lại style cũ
            locator_obj.evaluate(
                "(el, style) => el.setAttribute('style', style)", 
                original_style
            )
            time.sleep(duration)

        self.logger.info(f"Flashed highlight on: {locator}")

    def goto_page(self, url: str, timeout: int  = DEFAULT_TIMEOUT) -> Response | None:
        """
        Navigate the page to a URL.

        Args:
            url: destination URL.
            timeout: navigation timeout in milliseconds.

        Returns:
            Playwright Response or None.
        """
        self.logger.info(f"Navigating to: {url}")
        return self.page.goto(url, timeout=timeout)

    # convert str -> locator object if not locator
    def _resolve_locator(self, target: str | Locator) -> Locator:
        """
        Resolve a locator string or return the Locator if provided.

        Args:
            target: locator string in custom format or a Locator.

        Returns:
            Locator: Playwright Locator object.

        Raises:
            TypeError: if target type is unsupported.
            ValueError: if locator method is not supported.
        """
        if isinstance(target, Locator):
            return target
        if not isinstance(target, str):
            raise TypeError(f"Unsupported target type: {type(target)}")
        parsed = utils.extract_locator_to_element(target)
        method = parsed["method"]
        args = parsed["args"]
        if method not in BY_MAP:
            raise ValueError(f"Unsupported locator method: {method}")
        return getattr(self.page, BY_MAP[method])(*args)
    
    def expect_disabled(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT, message: str | None = None) -> None:
        """
        Assert that the element is disabled within timeout.

        Args:
            target: locator string or Locator.
            timeout: wait timeout in milliseconds.
            message: optional message for the assertion error.

        Raises:
            AssertionError on failure.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_be_disabled(timeout=timeout)
            self.logger.info(f"disabled: {target}")
        except AssertionError as e:
            self.logger.error(f"[FAIL] disabled: {target} -> {e}")
            raise AssertionError(message or str(e))

    def expect_checked(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT, message: str | None = None) -> None:
        """
        Assert that the element is checked (e.g. checkbox/radio).

        Args:
            target: locator string or Locator.
            timeout: wait timeout in milliseconds.
            message: optional message for the assertion error.

        Raises:
            AssertionError on failure.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_be_checked(timeout=timeout)
            self.logger.info(f"[PASS] checked: {target}")
        except AssertionError as e:
            self.logger.error(f"[FAIL] checked: {target} -> {e}")
            raise AssertionError(message or str(e))

    def expect_has_attribute(self, target: str | Locator, name: str, value: str, timeout: int = DEFAULT_TIMEOUT, message: str | None = None) -> None:
        """
        Assert that an element has a specific attribute value.

        Args:
            target: locator string or Locator.
            name: attribute name to check.
            value: expected attribute value.
            timeout: wait timeout in milliseconds.
            message: optional message for the assertion error.

        Raises:
            AssertionError on failure.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_have_attribute(name, value, timeout=timeout)
            self.logger.info(f"[PASS] attribute {name}='{value}': {target}")
        except AssertionError as e:
            self.logger.error(f"[FAIL] attribute {name}='{value}': {target} -> {e}")
            raise AssertionError(message or str(e))

    def expect_contains_text(self, target: str | Locator, text: str , timeout: int = DEFAULT_TIMEOUT, message: str | None = None) -> None:
        """
        Assert that the element's text contains a substring.

        Args:
            target: locator string or Locator.
            text: substring expected to be present.
            timeout: wait timeout in milliseconds.
            message: optional message for the assertion error.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_contain_text(text, timeout=timeout)
            self.logger.info(f"[PASS] contains_text '{text}': {target}")
        except AssertionError as e:
            self.logger.error(f"[FAIL] contains_text '{text}': {target} -> {e}")
            raise AssertionError(message or str(e))
    
    def expect_enabled(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT, message: str | None = None) -> None:
        """
        Assert that the element is enabled within timeout.

        Args:
            target: locator string or Locator.
            timeout: wait timeout in milliseconds.
            message: optional message for the assertion error.

        Raises:
            AssertionError on failure.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_be_enabled(timeout=timeout)
            self.logger.info(f"[PASS] enabled: {target}")
        except AssertionError as e:
            self.logger.error(f"[FAIL] enabled: {target} -> {e}")
            raise AssertionError(message or str(e))
    
    def scroll_into_view(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT) -> None:
        """
        Scroll the first element matching the locator into view if needed.

        Args:
            target: locator string or Locator.
            timeout: wait timeout in milliseconds.

        Returns:
            None
        """
        loc = self._resolve_locator(target).first
        try:
            loc.scroll_into_view_if_needed(timeout=timeout)
        except Exception:
            pass
    def press(self, target: str | Locator, key: str, timeout: int = DEFAULT_TIMEOUT) -> None:
        """
        Press a key on the first matching element.

        Args:
            target: locator string or Locator.
            key: key to press (e.g. "Enter").
            timeout: timeout in milliseconds.

        Returns:
            None
        """
        loc = self._resolve_locator(target).first
        try:
            loc.press(key, timeout=timeout)
        except Exception as e:
            self.logger.warning(f"Failed to press {key} on {target}: {e}")
            
    def is_visible(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """
        Check whether an element becomes visible within timeout.

        Args:
            target: locator string or Locator.
            timeout: wait timeout in milliseconds.

        Returns:
            bool: True if visible, False otherwise.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_be_visible(timeout=timeout)
            self.logger.info(f"[PASS] visible: {target}")
            return True
        except AssertionError as e:
            self.logger.error(f"[FAIL] visible: {target} -> {e}")
            return False

    def is_invisible(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """
        Check whether an element is hidden or absent within timeout.

        Args:
            target: locator string or Locator.
            timeout: wait timeout in milliseconds.

        Returns:
            bool: True if invisible/hidden, False otherwise.
        """
        loc = self._resolve_locator(target)
        try:
            expect(loc).to_be_hidden(timeout=timeout)
            self.logger.info(f"[PASS] invisible: {target}")
            return True
        except AssertionError as e:
            self.logger.error(f"[FAIL] invisible: {target} -> {e}")
            return False

    
    def get_text(self, target: str | Locator, timeout: int = DEFAULT_TIMEOUT) -> str:
        """
        Return the inner text of the first matching element, trimmed.

        Args:
            target: locator string or Locator.
            timeout: timeout in milliseconds.

        Returns:
            str: inner text or empty string on failure.
        """
        # get first element 
        loc = self._resolve_locator(target).first
        try:
            return (loc.inner_text(timeout=timeout) or "").strip()
        except Exception:
            return ""
    
    def get_value_attribute(self, target: str | Locator, attribute_name: str, timeout: int = DEFAULT_TIMEOUT) -> str:
        """
        Get an attribute value from the first matching element.

        Args:
            target: locator string or Locator.
            attribute_name: attribute name to retrieve.
            timeout: timeout in milliseconds.

        Returns:
            str: attribute value or empty string if missing.
        """
        loc = self._resolve_locator(target).first
        try:
            value = loc.get_attribute(attribute_name, timeout=timeout)
            return (value or "").strip()
        except Exception:
            return ""

    def _action(
        self,
        target: str | Locator,
        action: Callable[[Locator], Any],
        on_elements: Callable[[int, Locator], bool] = lambda index, loc: True,
        stop_on_first: bool = False,
        timeout: int = DEFAULT_TIMEOUT,
        action_name: str = "action",
    ) -> list[Any]:
        """
        Apply a callable action to elements matching a locator, optionally filtered.

        Args:
            target: locator string or Locator.
            action: callable that receives a Locator and performs work.
            on_elements: predicate to decide which elements to act on.
            stop_on_first: stop after first successful application.
            timeout: wait timeout in milliseconds for element presence.
            action_name: descriptive name for logging.

        Returns:
            list[Any]: list of results from action calls.
        """
        loc = self._resolve_locator(target)
        try:
            loc.first.wait_for(state="attached", timeout=timeout)
        except PlaywrightTimeoutError:
            raise Exception(f"No elements present @ `{target}` within {timeout/1000}s")

        count = loc.count()
        self.logger.info(f"`{target}` has {count} element(s); applying {action_name} conditionally.")
        results: list[Any] = []
        applied = 0

        for i in range(count):
            nth = loc.nth(i)
            self.logger.info(f"text cua locator {nth}: {self.get_text(nth)}")
            try:
                if not on_elements(i, nth):
                    continue
                # if is_scroll:
                #     try:
                #         self.scroll_into_view(nth, timeout=timeout)
                #     except Exception:
                #         pass
                res = action(nth)
                results.append(res)
                applied += 1
                # self.logger.warning(f"{action_name} applied on index {i} @ `{target}`")
                if stop_on_first:
                    break
            except PlaywrightTimeoutError:
                self.logger.error(f"Timeout when {action_name} index {i} @ `{target}`")
            except Exception as e:
                self.logger.error(f"Failed to {action_name} index {i} @ `{target}` -> {e}")

        if applied == 0:
            self.logger.warning(f"No element matched condition for `{target}` during {action_name}.")
        return results
    

    def clicks(
        self,
        target: str | Locator,
        on_elements: Callable[[int, Locator], bool] = lambda index, loc: True,
        stop_on_first: bool = True,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        """
        Click elements matching locator, optionally filtered.

        Args:
            target: locator string or Locator.
            on_elements: predicate to choose elements to click.
            stop_on_first: stop after the first click if True.
            timeout: wait timeout in milliseconds.

        Returns:
            list[Any]: results returned by underlying actions.
        """
        return self._action(
            target=target,
            action=lambda l: self.click_element(l),
            on_elements=on_elements,
            stop_on_first=stop_on_first,
            timeout=timeout,
            action_name="click_element",
        )

    def get_texts(self, locator_or_elements: str | Locator, 
        on_elements: Callable[[int, Locator], bool] = lambda index, loc: True,
        stop_on_first: bool = False,
        timeout: int = DEFAULT_TIMEOUT) -> list[str]:
        """
        Collect inner text from multiple elements.

        Args:
            locator_or_elements: locator string or Locator for multiple elements.
            on_elements: predicate to select elements.
            stop_on_first: stop after first match if True.
            timeout: timeout in milliseconds.

        Returns:
            list[str]: list of texts (possibly empty).
        """
        # _action nhận action là callable trên Locator
        return self._action(
            target=locator_or_elements,
            action=lambda l: self.get_text(l),
            on_elements=on_elements,
            timeout= timeout,
            # mặc định lấy tất cả element
            stop_on_first=stop_on_first,    # lấy tất cả element, không dừng
            action_name="get_text"
        )

    
    def click_random_index(self, radio_locator: str) -> int:
        """
        Click a random element among those matching the locator.

        Args:
            radio_locator: locator string or Locator for the group.

        Returns:
            int: index clicked (0-based).

        Raises:
            Exception if no elements found.
        """
        locators = self._resolve_locator(radio_locator)
        count = locators.count()
        if count == 0:
            raise Exception(f"No elements found for {radio_locator}")

        random_index = random.randint(0, count - 1)
        self.logger.info(f"Clicking random element index={random_index}")
        self.logger.info(f"locator click random {locators.nth(random_index)}")
        self.click_element(locators.nth(random_index))
        return random_index
    
    def get_text_by_index(self, text_locator: str, index: int) -> str:
        """
        Get inner text of the element at a specific index.

        Args:
            text_locator: locator string or Locator that matches multiple elements.
            index: zero-based index of the element to read.

        Returns:
            str: trimmed inner text.

        Raises:
            Exception if index is out of range.
        """
        loc_text = self._resolve_locator(text_locator)
        if index >= loc_text.count():
            raise Exception(f"Index {index} out of range for {text_locator}")
        
        # Sử dụng get_text của bạn
        self.logger.info(f"locator text random {loc_text.nth(index)}")
        text = self.get_text(loc_text.nth(index))
        self.logger.info(f"Text at index {index}: {text}")
        return text
    
    def reload_page(self, wait_until: str = "domcontentloaded", timeout: int = DEFAULT_TIMEOUT) -> Response | None:
        """
        Reload the current page.

        Args:
            wait_until: wait condition ("load"|"domcontentloaded"|"networkidle").
            timeout: timeout in milliseconds.

        Returns:
            Playwright Response or None.

        Raises:
            Exception on timeout.
        """
        self.logger.info("Reloading current page")
        try:
            return self.page.reload(wait_until=wait_until, timeout=timeout)
        except PlaywrightTimeoutError:
            raise Exception(f"Timeout {timeout/1000}s when reloading page")

    def forward(self, wait_until: str = "domcontentloaded", timeout: int = DEFAULT_TIMEOUT) -> Response | None:
        """
        Navigate forward in browser history.

        Args:
            wait_until: wait condition.
            timeout: timeout in milliseconds.

        Returns:
            Playwright Response or None.

        Raises:
            Exception on timeout.
        """
        self.logger.info("Navigating forward")
        try:
            return self.page.go_forward(wait_until=wait_until, timeout=timeout)
        except PlaywrightTimeoutError:
            raise Exception(f"Timeout {timeout/1000}s when going forward")

    def backward(self, wait_until: str = "domcontentloaded", timeout: int = DEFAULT_TIMEOUT) -> Response | None:
        """
        Navigate backward in browser history.

        Args:
            wait_until: wait condition.
            timeout: timeout in milliseconds.

        Returns:
            Playwright Response or None.

        Raises:
            Exception on timeout.
        """
        self.logger.info("Navigating backward")
        try:
            return self.page.go_back(wait_until=wait_until, timeout=timeout)
        except PlaywrightTimeoutError:
            raise Exception(f"Timeout {timeout/1000}s when going backward")



    def get_tabular_data(self, header: str | list | tuple, locators: str | Locator, row: int | None =None):
        """
        Convert a flat list of cell texts into structured table rows.

        Args:
            header: list/tuple of header names or a locator to header elements.
            locators: locator for cell elements (flat order).
            row: optional 1-based row index to return.

        Returns:
            list[dict] or dict or None: grouped table data as list or single row.
        """
        if isinstance(header, (list, tuple)):
            header_texts = list(header)
        else:
        # header là locator
            header_texts = self.get_texts(header)
        _row = utils.soft_format(row, int)
        data = self.get_texts(locators)
        return utils.group_tabular_data(header_texts, data, _row)

    def fill_all(
        self,
        target: str | Locator,
        text: str,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> int:
        """
        Fill the same text into all elements matching a locator.

        Args:
            target: locator string or Locator.
            text: text to fill into each element.
            timeout: timeout in milliseconds for each fill.

        Returns:
            int: number of elements successfully filled.
        """
        loc = self._resolve_locator(target)
        try:
            loc.first.wait_for(state="attached", timeout=timeout)
        except PlaywrightTimeoutError:
            raise Exception(f"No elements present @ `{target}` within {timeout/1000}s")

        count = loc.count()
        if count == 0:
            self.logger.warning(f"No elements found for `{target}` to fill.")
            return 0

        self.logger.info(f"Filling {count} element(s) @ `{target}` with text: {text!r}")
        filled = 0
        for i in range(count):
            nth = loc.nth(i)
            try:
                # if is_scroll:
                #     try:
                #         self.scroll_into_view(nth, timeout=timeout)
                #     except Exception:
                #         pass
                nth.fill(text, timeout=timeout)
                self.logger.info(f"[fill_all] index={i} OK")
                filled += 1
            except PlaywrightTimeoutError:
                self.logger.error(f"[fill_all] Timeout filling index={i} @ `{target}`")
            except Exception as e:
                self.logger.error(f"[fill_all] Failed filling index={i} @ `{target}` -> {e}")

        if filled == 0:
            self.logger.warning(f"No element filled for `{target}`.")
        return filled

    def get_table_data(
        self,
        header_locators: list[str | Locator] | str | Locator,
        contents_locators: str | Locator,  # locator để tìm các <tr>
        row: int | None = None,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> list[dict[str, str]] | dict[str, str]:
        """
        Extract structured rows from an HTML table.

        Args:
            header_locators: list of header locators or a locator that returns header elements.
            contents_locators: locator for table rows container (should target tbody/tr).
            row: 1-based row index to return or None for all rows.
            timeout: timeout in milliseconds when reading headers.

        Returns:
            list[dict]: list of row dictionaries if row is None.
            dict[str,str]: single row dictionary if row is provided.

        Raises:
            ValueError when no headers found.
            IndexError when requested row is out of range.
        """

        # 1. Lấy header
        if isinstance(header_locators, (list, tuple)):
            headers: list[str] = [self.get_text(h, timeout=timeout) for h in header_locators]
        else:
            headers = self.get_texts(self._resolve_locator(header_locators), timeout=timeout)
        headers = [h.strip() for h in headers if h and h.strip()]
        cols = len(headers)

        if cols == 0:
            raise ValueError("Số cột header phải > 0")

        # 2. Lấy từng dòng <tr>
        row_locator = self._resolve_locator(contents_locators)
        # tr_elements = row_locator.locator("tr:not([aria-hidden='true']):not(.ant-table-measure-row)")
        tr_elements = row_locator.locator("tr:not([aria-hidden='true'])")

        # tr_elements = row_locator.locator("tr")  # Tìm các dòng thực tế

        row_count = tr_elements.count()
        if row_count == 0:
            return [] if row is None else {}

        def extract_row(tr) -> dict[str, str]:
            td_cells = tr.locator("td")
            texts = td_cells.all_inner_texts()
            # Pad/truncate để match headers
            if len(texts) < cols:
                texts += [""] * (cols - len(texts))
            elif len(texts) > cols:
                texts = texts[:cols]
            return dict(zip(headers, [t.strip() for t in texts]))

        if row is None:
            return [extract_row(tr_elements.nth(i)) for i in range(row_count)]
        index0 = row - 1
        if index0 < 0 or index0 >= row_count:
            raise IndexError(f"row={row} vượt giới hạn (1..{row_count})")
        return extract_row(tr_elements.nth(index0))
