# base_spider.py
import time
import random
from playwright.sync_api import sync_playwright

class BaseSpider:
    def __init__(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            viewport={"width": 1920, "height": 1080}
        )
        self.page = self.context.new_page()

    def random_sleep(self, min_seconds, max_seconds):
        sleep_time = random.uniform(min_seconds, max_seconds)
        time.sleep(sleep_time)

    def close(self):
        self.browser.close()
        self.playwright.stop()
