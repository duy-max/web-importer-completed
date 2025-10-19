import pytest
from playwright.sync_api import Page, expect


def test_google_search_porsche_911(page: Page):
    """
    Simple test to verify GUI works by searching 'Porsche 911' on Google.
    This test opens Google homepage and performs a search.
    
    Args:
        page: Playwright page fixture from conftest.py
    """
    print("Opening Google homepage...")
    page.goto("https://www.google.com")
    
    # Handle cookie consent if it appears
    try:
        cookie_button = page.locator("button:has-text('Accept all'), button:has-text('I agree')")
        if cookie_button.is_visible(timeout=3000):
            cookie_button.click()
            print("Accepted cookies")
    except:
        print("No cookie consent found or already accepted")
    
    # Find search box and enter search term
    print("Searching for 'Porsche 911'...")
    search_box = page.locator("textarea[name='q'], input[name='q']")
    search_box.fill("Porsche 911")
    search_box.press("Enter")
    
    # Wait for results to load
    page.wait_for_load_state("networkidle")
    print("Search completed")
    
    # Verify search results page loaded
    expect(page).to_have_url("*google.com/search*", timeout=10000)
    print("Search results page loaded successfully")
    
    # Verify search results contain expected text
    results = page.locator("#search")
    expect(results).to_be_visible(timeout=10000)
    print("Search results are visible")
    
    print("Test completed successfully!")