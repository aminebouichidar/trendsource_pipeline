import json
import os
import time
import logging
import re
import argparse
import signal
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from enum import Enum

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager


class ScrapingPhase(Enum):
    """Enum for different scraping phases"""
    COLLECTING_URLS = "collecting_urls"
    SCRAPING_DETAILS = "scraping_details"
    COMPLETED = "completed"


class ScrapingCheckpoint:
    """Handles checkpoint management for resumable scraping"""
    
    def __init__(self, checkpoint_file: str = "scraping_checkpoint.json"):
        self.checkpoint_file = checkpoint_file
        self.data = self._load_checkpoint()
    
    def _load_checkpoint(self) -> Dict:
        """Load existing checkpoint or create new one"""
        if os.path.exists(self.checkpoint_file):
            try:
                with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logging.warning(f"Could not load checkpoint: {e}")
        
        return {
            "phase": ScrapingPhase.COLLECTING_URLS.value,
            "current_category_index": 0,
            "current_subcategory_index": 0,
            "current_page": 1,
            "urls_collected": [],
            "urls_processed": [],
            "last_update": datetime.now().isoformat(),
            "total_urls_found": 0,
            "total_details_scraped": 0
        }
    
    def save_checkpoint(self):
        """Save current checkpoint state"""
        try:
            self.data["last_update"] = datetime.now().isoformat()
            with open(self.checkpoint_file, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Failed to save checkpoint: {e}")
    
    def update_phase(self, phase: ScrapingPhase):
        """Update current scraping phase"""
        self.data["phase"] = phase.value
        self.save_checkpoint()
    
    def update_category_progress(self, category_index: int, subcategory_index: int = 0, page: int = 1):
        """Update category processing progress"""
        self.data["current_category_index"] = category_index
        self.data["current_subcategory_index"] = subcategory_index
        self.data["current_page"] = page
        self.save_checkpoint()
    
    def add_urls(self, urls: List[Dict]):
        """Add URLs to collection"""
        self.data["urls_collected"].extend(urls)
        self.data["total_urls_found"] = len(self.data["urls_collected"])
        self.save_checkpoint()
    
    def mark_url_processed(self, url: str):
        """Mark URL as processed"""
        if url not in self.data["urls_processed"]:
            self.data["urls_processed"].append(url)
            self.data["total_details_scraped"] = len(self.data["urls_processed"])
            self.save_checkpoint()
    
    def get_unprocessed_urls(self) -> List[Dict]:
        """Get URLs that haven't been processed yet"""
        processed_urls = set(self.data["urls_processed"])
        return [url_data for url_data in self.data["urls_collected"] 
                if url_data["url"] not in processed_urls]
    
    def reset_checkpoint(self):
        """Reset checkpoint to start fresh"""
        if os.path.exists(self.checkpoint_file):
            os.remove(self.checkpoint_file)
        self.data = self._load_checkpoint()


class WebScraper:
    """Enhanced web scraper with two-phase approach and checkpointing."""
    
    def __init__(self, config_path: str, max_pages_per_category: int = None, max_products: int = None, 
                 max_categories: int = None, output_base: str = "scraped_data", auto_save_interval: int = 10,
                 resume: bool = True, reset_checkpoint: bool = False):
        """
        Initialize the WebScraper with enhanced checkpointing.
        
        Args:
            config_path: Path to JSON config file with CSS selectors
            max_pages_per_category: Limit pages per category (None for all)
            max_products: Limit number of products to scrape (None for all)
            max_categories: Limit number of categories to scrape (None for all)
            output_base: Base filename for output files
            auto_save_interval: Save data every N products (default: 10)
            resume: Whether to resume from checkpoint (default: True)
            reset_checkpoint: Whether to reset checkpoint and start fresh (default: False)
        """
        self.logger = self._setup_logger()
        self.config = self._load_config(config_path)
        self.driver = None
        self.data = []
        self.max_pages_per_category = max_pages_per_category
        self.max_products = max_products
        self.max_categories = max_categories
        self.output_base = output_base
        self.auto_save_interval = auto_save_interval
        self.interrupted = False
        self.csv_path = f"{output_base}.csv"
        self.json_path = f"{output_base}.json"
        self.urls_csv_path = f"{output_base}_urls.csv"
        self.urls_json_path = f"{output_base}_urls.json"
        
        # Initialize checkpoint manager
        self.checkpoint = ScrapingCheckpoint(f"{output_base}_checkpoint.json")
        
        if reset_checkpoint:
            self.checkpoint.reset_checkpoint()
            self.logger.info("Checkpoint reset - starting fresh")
        elif not resume:
            self.checkpoint.reset_checkpoint()
            self.logger.info("Resume disabled - starting fresh")
        
        # Load existing data if files exist
        self._load_existing_data()
        
        # Set up signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _load_existing_data(self):
        """Load existing data from files if they exist to continue scraping."""
        # Load detailed product data
        if os.path.exists(self.json_path):
            try:
                with open(self.json_path, 'r', encoding='utf-8') as f:
                    existing_data = json.load(f)
                self.data = existing_data
                self.logger.info(f"Loaded {len(self.data)} existing products from {self.json_path}")
            except Exception as e:
                self.logger.warning(f"Could not load existing JSON data: {e}")
                self.data = []
        elif os.path.exists(self.csv_path):
            try:
                df = pd.read_csv(self.csv_path, encoding='utf-8')
                self.data = df.to_dict('records')
                self.logger.info(f"Loaded {len(self.data)} existing products from {self.csv_path}")
            except Exception as e:
                self.logger.warning(f"Could not load existing CSV data: {e}")
                self.data = []
        else:
            self.data = []
            self.logger.info("No existing data files found, starting fresh")

    def _signal_handler(self, signum, frame):
        """Handle interrupt signals (Ctrl+C) gracefully."""
        self.logger.info(f"\nReceived signal {signum}. Saving data and shutting down gracefully...")
        self.interrupted = True
        self._save_current_data()
        self.checkpoint.save_checkpoint()
        self._cleanup()
        sys.exit(0)

    def _save_current_data(self):
        """Save current scraped data to files."""
        if self.data:
            self.save_to_csv(self.csv_path)
            self.save_to_json(self.json_path)
            self.logger.info(f"Saved {len(self.data)} products to {self.csv_path} and {self.json_path}")
        
        # Save URLs data
        if self.checkpoint.data["urls_collected"]:
            self._save_urls_data()

    def _save_urls_data(self):
        """Save collected URLs to separate files."""
        try:
            urls_data = self.checkpoint.data["urls_collected"]
            
            # Save to CSV
            df = pd.DataFrame(urls_data)
            df.to_csv(self.urls_csv_path, index=False, encoding='utf-8')
            
            # Save to JSON
            with open(self.urls_json_path, 'w', encoding='utf-8') as f:
                json.dump(urls_data, f, ensure_ascii=False, indent=2)
                
            self.logger.info(f"Saved {len(urls_data)} URLs to {self.urls_csv_path} and {self.urls_json_path}")
            
        except Exception as e:
            self.logger.error(f"Failed to save URLs data: {e}")

    def _auto_save_check(self):
        """Check if we should auto-save based on interval."""
        if (self.auto_save_interval > 0 and 
            len(self.data) > 0 and 
            len(self.data) % self.auto_save_interval == 0):
            
            self.save_to_csv(self.csv_path)
            self.save_to_json(self.json_path)
            self._save_urls_data()
            self.logger.info(f"Auto-saved {len(self.data)} products to main files")

    def _cleanup(self):
        """Clean up resources."""
        try:
            if hasattr(self, 'driver') and self.driver:
                self.driver.quit()
                self.logger.info("WebDriver closed successfully")
        except Exception as e:
            self.logger.error(f"Error during cleanup: {e}")

    def _setup_logger(self) -> logging.Logger:
        """Configure logging for the scraper."""
        logger = logging.getLogger('enhanced_scraper')
        logger.setLevel(logging.INFO)
        
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        ch = logging.StreamHandler()
        ch.setFormatter(formatter)
        logger.addHandler(ch)
        
        fh = logging.FileHandler('scraper.log')
        fh.setFormatter(formatter)
        logger.addHandler(fh)
        
        return logger

    def _load_config(self, config_path: str) -> Dict:
        """Load and validate the configuration file."""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            self.logger.info(f"Config loaded from {config_path}")
            return config
        except Exception as e:
            self.logger.error(f"Config loading failed: {e}")
            raise

    def _setup_driver(self) -> webdriver.Chrome:
        """Configure and initialize Chrome WebDriver."""
        try:
            chrome_options = Options()

            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--disable-http2")
            chrome_options.add_argument("--disable-quic")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option("useAutomationExtension", False)
            
            user_agents = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/96.0.4664.110 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.1 Safari/605.1.15",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/96.0.4664.45 Safari/537.36"
            ]
            import random
            user_agent = random.choice(user_agents)
            chrome_options.add_argument(f"user-agent={user_agent}")

            chrome_prefs = {
                "profile.default_content_setting_values": {
                    "images": 2,  # Don't load images, speeds up browsing
                    "plugins": 2,
                    "geolocation": 2,
                    "notifications": 2,
                    "auto_select_certificate": 2,
                    "fullscreen": 2,
                    "mouselock": 2,
                    "mixed_script": 2,
                    "media_stream": 2,
                    "media_stream_mic": 2,
                    "media_stream_camera": 2,
                    "protocol_handlers": 2,
                    "ppapi_broker": 2,
                    "automatic_downloads": 2,
                    "midi_sysex": 2,
                    "push_messaging": 2,
                    "ssl_cert_decisions": 2,
                    "metro_switch_to_desktop": 2,
                    "protected_media_identifier": 2,
                    "app_banner": 2,
                    "site_engagement": 2,
                    "durable_storage": 2
                },
                "profile.password_manager_enabled": False
            }
            chrome_options.add_experimental_option("prefs", chrome_prefs)
            
            self._clean_driver_cache()
            
            driver_path = ChromeDriverManager().install()
            executable_path = self._find_chromedriver_executable(driver_path)

            if not executable_path:
                raise FileNotFoundError("ChromeDriver executable not found")
            
            os.chmod(executable_path, 0o755)
            service = Service(executable_path)
            
            driver = webdriver.Chrome(service=service, options=chrome_options)
            driver.set_page_load_timeout(180)
            driver.set_script_timeout(180)
            
            self.logger.info("WebDriver initialized successfully")
            return driver
            
        except Exception as e:
            self.logger.error(f"Driver setup failed: {e}")
            raise

    def _clean_driver_cache(self):
        """Remove existing ChromeDriver installations."""
        chromedriver_dir = os.path.expanduser("~/.wdm/drivers/chromedriver")
        if os.path.exists(chromedriver_dir):
            import shutil
            shutil.rmtree(chromedriver_dir)
            self.logger.info("Cleaned existing ChromeDriver installations")

    def _find_chromedriver_executable(self, driver_path: str) -> Optional[str]:
        """Locate the actual ChromeDriver executable."""
        for root, _, files in os.walk(os.path.dirname(driver_path)):
            for file in files:
                if ("chromedriver" in file and 
                    not file.startswith("THIRD_PARTY_NOTICES")):
                    return os.path.join(root, file)
        return None

    def navigate_to_url(self, url: str, max_retries: int = 3) -> bool:
        """Navigate to URL with retry logic."""
        for retry in range(max_retries):
            try:
                if self.interrupted:
                    return False
                    
                self.driver.get(url)
                time.sleep(5)
                self.driver.execute_script("return document.readyState")
                self.logger.debug(f"Navigated to {url}")
                return True
                
            except Exception as e:
                self.logger.warning(
                    f"Attempt {retry + 1}/{max_retries} failed: {e}"
                )
                if retry == max_retries - 1:
                    self.logger.error(f"Failed to navigate to {url}")
                    return False
                time.sleep(5)
        return False

    def wait_for_element(self, selector: str, by: By = By.CSS_SELECTOR, timeout: int = 15) -> Optional[Any]:
        """Wait for an element to be present in DOM."""
        if self.interrupted:
            return None
            
        if ',' in selector:
            selectors = [s.strip() for s in selector.split(',')]
            for single_selector in selectors:
                try:
                    element = WebDriverWait(self.driver, timeout // len(selectors)).until(
                        EC.presence_of_element_located((by, single_selector))
                    )
                    return element
                except TimeoutException:
                    self.logger.debug(f"Selector not found: {single_selector}")
                    continue

            self.logger.warning(f"All selectors timed out: {selector}")
            return None
        else:
            try:
                element = WebDriverWait(self.driver, timeout).until(
                    EC.presence_of_element_located((by, selector))
                )
                return element
            except TimeoutException:
                self.logger.warning(f"Timeout waiting for: {selector}")
                return None

    def get_elements(self, selector: str, by: By = By.CSS_SELECTOR) -> List:
        """Get all elements matching selector."""
        try:
            if self.interrupted:
                return []
                
            time.sleep(1)
            elements = self.driver.find_elements(by, selector)
            self.logger.debug(f"Found {len(elements)} elements with: {selector}")
            return elements
        except Exception as e:
            self.logger.error(f"Element search failed: {selector} - {e}")
            return []

    def get_element_attribute(self, element, attribute: str) -> Optional[str]:
        """Get attribute of an element."""
        try:
            value = element.get_attribute(attribute)
            return value
        except Exception:
            return None

    def get_element_text(self, element) -> str:
        """Safely extract text from element."""
        try:
            return element.text.strip()
        except Exception:
            return ""

    def _handle_pagination(self) -> bool:
        """Handle pagination based on configuration."""
        try:
            if self.interrupted:
                return False
            
            pagination_config = self.config.get('pagination', {})
            pagination_type = pagination_config.get('type', 'none')
            
            if pagination_type == 'none':
                return False
            
            elif pagination_type == 'next_button':
                next_button_selector = pagination_config.get('selector', '.sui-pagination__next')
                next_button = self.wait_for_element(next_button_selector, timeout=10)
                
                if next_button and next_button.is_enabled():
                    # Check if button is not disabled
                    is_disabled = (
                        next_button.get_attribute('disabled') or
                        'disabled' in next_button.get_attribute('class') or
                        'sui-pagination__next--disabled' in next_button.get_attribute('class')
                    )
                    
                    if not is_disabled:
                        try:
                            # Scroll to button first
                            self.driver.execute_script(
                                "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                                next_button
                            )
                            time.sleep(1)
                            
                            # Try clicking
                            next_button.click()
                            time.sleep(pagination_config.get('scroll_delay', 3))
                            
                            self.logger.info("Successfully clicked next page button")
                            return True
                            
                        except Exception as e:
                            self.logger.warning(f"Next button click failed: {e}")
                            # Try JavaScript click as fallback
                            try:
                                self.driver.execute_script("arguments[0].click();", next_button)
                                time.sleep(pagination_config.get('scroll_delay', 3))
                                self.logger.info("Successfully clicked next page button (JS fallback)")
                                return True
                            except Exception as js_e:
                                self.logger.error(f"JavaScript click also failed: {js_e}")
                                return False
                    else:
                        self.logger.info("Next button is disabled - reached last page")
                        return False
                else:
                    self.logger.info("Next button not found or not enabled - reached last page")
                    return False
            
            elif pagination_type == 'infinite_scroll':
                # Scroll to bottom and wait for new content
                prev_height = self.driver.execute_script("return document.body.scrollHeight")
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(pagination_config.get('scroll_delay', 3))
                
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                if new_height > prev_height:
                    self.logger.info("New content loaded after scrolling")
                    return True
                else:
                    self.logger.info("No new content loaded - reached end")
                    return False
            
            elif pagination_type == 'load_more_button':
                load_more_selector = pagination_config.get('selector', '.load-more')
                load_more_button = self.wait_for_element(load_more_selector, timeout=10)
                
                if load_more_button and load_more_button.is_enabled():
                    try:
                        load_more_button.click()
                        time.sleep(pagination_config.get('scroll_delay', 3))
                        self.logger.info("Successfully clicked load more button")
                        return True
                    except Exception as e:
                        self.logger.warning(f"Load more button click failed: {e}")
                        return False
                else:
                    self.logger.info("Load more button not found - reached end")
                    return False
            
            else:
                self.logger.warning(f"Unknown pagination type: {pagination_type}")
                return False
                
        except Exception as e:
            self.logger.error(f"Pagination handling failed: {e}")
            return False

    def scrape_website(self) -> List[Dict]:
        """Main scraping workflow with two-phase approach and checkpointing."""
        try:
            current_phase = ScrapingPhase(self.checkpoint.data["phase"])
            self.logger.info(f"Starting scraper in phase: {current_phase.value}")
            
            # Initialize driver
            self.driver = self._setup_driver()
            
            if current_phase == ScrapingPhase.COLLECTING_URLS:
                self.logger.info("=== PHASE 1: COLLECTING PRODUCT URLS ===")
                self._collect_all_product_urls()
                
                # Move to next phase
                self.checkpoint.update_phase(ScrapingPhase.SCRAPING_DETAILS)
                current_phase = ScrapingPhase.SCRAPING_DETAILS
            
            if current_phase == ScrapingPhase.SCRAPING_DETAILS:
                self.logger.info("=== PHASE 2: SCRAPING PRODUCT DETAILS ===")
                self._scrape_product_details_from_urls()
                
                # Mark as completed
                self.checkpoint.update_phase(ScrapingPhase.COMPLETED)
            
            self.logger.info(f"Scraping complete. Products: {len(self.data)}")
            return self.data
            
        except Exception as e:
            self.logger.error(f"Scraping failed: {e}")
            return self.data
        finally:
            self._cleanup()

    def _collect_all_product_urls(self):
        """Phase 1: Collect all product URLs with sales data."""
        try:
            if not self.navigate_to_url(self.config['homepage_url']):
                return

            categories = self.scrape_categories()
            
            if self.max_categories is not None:
                categories = categories[:self.max_categories]
                self.logger.info(f"Limiting to {self.max_categories} categories")
            
            # Resume from checkpoint
            start_category = self.checkpoint.data["current_category_index"]
            
            for i, category in enumerate(categories[start_category:], start_category):
                if self.interrupted:
                    break
                
                self.checkpoint.update_category_progress(i)
                self.logger.info(f"\n{'='*50}")
                self.logger.info(f"COLLECTING URLs FROM CATEGORY {i+1}/{len(categories)}: {category['name']}")
                self.logger.info(f"{'='*50}")
                
                self._collect_urls_from_category(category, i)
                
                # Save URLs data periodically
                if (i + 1) % 5 == 0:  # Save every 5 categories
                    self._save_urls_data()
            
            # Final save
            self._save_urls_data()
            
            total_urls = len(self.checkpoint.data["urls_collected"])
            self.logger.info(f"Phase 1 completed. Total URLs collected: {total_urls}")
            
        except Exception as e:
            self.logger.error(f"URL collection failed: {e}")

    def _collect_urls_from_category(self, category: Dict, category_index: int):
        """Collect URLs from a single category and its subcategories."""
        # Check if subcategories are enabled
        subconfig = self.config.get('subcategories', {})
        
        if subconfig.get('enabled', False):
            subcategories = self.scrape_subcategories(category['url'])
            skip_main = subconfig.get('skip_main_category', False)
            
            if not subcategories or not skip_main:
                self.logger.info(f"Collecting URLs from main category: {category['name']}")
                urls_data = self._collect_urls_from_single_category(category['url'], category['name'])
                self.checkpoint.add_urls(urls_data)
            
            for j, subcategory in enumerate(subcategories):
                if self.interrupted:
                    break
                    
                self.checkpoint.update_category_progress(category_index, j)
                self.logger.info(f"Collecting URLs from subcategory: {subcategory['name']}")
                urls_data = self._collect_urls_from_single_category(
                    subcategory['url'], 
                    category['name'], 
                    subcategory['name']
                )
                self.checkpoint.add_urls(urls_data)
        else:
            self.logger.info(f"Collecting URLs from category: {category['name']}")
            urls_data = self._collect_urls_from_single_category(category['url'], category['name'])
            self.checkpoint.add_urls(urls_data)

    def _collect_urls_from_single_category(self, category_url: str, category_name: str, subcategory_name: str = None) -> List[Dict]:
        """Collect URLs and sales data from a single category/subcategory."""
        urls_data = []
        
        if not self.navigate_to_url(category_url):
            return urls_data
        
        page_count = 0
        
        while True:
            if self.interrupted:
                break
            
            page_count += 1
            self.checkpoint.update_category_progress(
                self.checkpoint.data["current_category_index"],
                self.checkpoint.data["current_subcategory_index"],
                page_count
            )
            
            self.logger.info(f"Collecting URLs from page {page_count}")
            
            # Wait for page to load and products to be visible
            time.sleep(3)
            
            # Get product elements
            config = self.config['product_list']
            product_elements = self.get_elements(config['item_selector'])
            
            if not product_elements:
                self.logger.warning(f"No products found on page {page_count}")
                # Try alternative selectors or wait longer
                time.sleep(5)
                product_elements = self.get_elements(config['item_selector'])
                
                if not product_elements:
                    self.logger.warning(f"Still no products found on page {page_count}, breaking")
                    break
            
            page_urls_count = 0
            for element in product_elements:
                if self.interrupted:
                    break
                
                try:
                    # Get product URL
                    product_url = None
                    if 'link_selector' in config:
                        link_elements = element.find_elements(By.CSS_SELECTOR, config['link_selector'])
                        if link_elements:
                            product_url = self.get_element_attribute(link_elements[0], 'href')
                    
                    # Fallback: try to get href from the main element
                    if not product_url:
                        product_url = self.get_element_attribute(element, 'href')
                    
                    # Additional fallback: look for any 'a' tag in the element
                    if not product_url:
                        a_elements = element.find_elements(By.TAG_NAME, 'a')
                        for a_element in a_elements:
                            href = self.get_element_attribute(a_element, 'href')
                            if href and '/product/' in href:  # Assuming Shein product URLs contain /product/
                                product_url = href
                                break
                    
                    if not product_url:
                        self.logger.debug("No product URL found for element, skipping")
                        continue
                    
                    # Make URL absolute if it's relative
                    if product_url.startswith('/'):
                        product_url = 'https://www.shein.co.uk' + product_url
                    
                    # Get sales data
                    sales_data = None
                    if 'sales_selector' in config:
                        try:
                            sales_elements = element.find_elements(By.CSS_SELECTOR, config['sales_selector'])
                            if sales_elements:
                                sales_data = self.get_element_text(sales_elements[0])
                        except Exception as e:
                            self.logger.debug(f"Failed to get sales data: {e}")
                    
                    # Create URL data entry
                    url_entry = {
                        'url': product_url,
                        'category': category_name,
                        'sales_data': sales_data,
                        'collected_at': datetime.now().isoformat(),
                        'page': page_count
                    }
                    
                    if subcategory_name:
                        url_entry['subcategory'] = subcategory_name
                    
                    urls_data.append(url_entry)
                    page_urls_count += 1
                    
                except Exception as e:
                    self.logger.warning(f"Failed to extract URL data from element: {e}")
            
            self.logger.info(f"Found {page_urls_count} products on page {page_count}")
            
            # Check if we should stop
            if (self.max_pages_per_category is not None and 
                page_count >= self.max_pages_per_category):
                self.logger.info(f"Reached max pages per category: {self.max_pages_per_category}")
                break
            
            if (self.max_products is not None and 
                len(urls_data) >= self.max_products):
                self.logger.info(f"Reached max products: {self.max_products}")
                break
            
            # Handle pagination
            if not self._handle_pagination():
                break
        
        self.logger.info(f"Collected {len(urls_data)} URLs from {page_count} pages")
        return urls_data

    def _scrape_product_details_from_urls(self):
        """Phase 2: Scrape detailed product information from collected URLs."""
        unprocessed_urls = self.checkpoint.get_unprocessed_urls()
        
        if not unprocessed_urls:
            self.logger.info("No unprocessed URLs found. All products may have been scraped.")
            return
        
        self.logger.info(f"Found {len(unprocessed_urls)} unprocessed URLs")
        
        for i, url_data in enumerate(unprocessed_urls):
            if self.interrupted:
                break
            
            if self.max_products is not None and len(self.data) >= self.max_products:
                self.logger.info(f"Reached max products: {self.max_products}")
                break
            
            self.logger.info(f"Scraping product {i+1}/{len(unprocessed_urls)}: {url_data['url']}")
            
            # Scrape product details
            product_data = self.scrape_product_details(url_data['url'])
            
            # Add metadata from URL collection phase
            product_data['category'] = url_data['category']
            if 'subcategory' in url_data:
                product_data['subcategory'] = url_data['subcategory']
            if 'sales_data' in url_data:
                product_data['sales_data'] = url_data['sales_data']
            
            product_data['url_collected_at'] = url_data['collected_at']
            product_data['details_scraped_at'] = datetime.now().isoformat()
            
            self.data.append(product_data)
            self.checkpoint.mark_url_processed(url_data['url'])
            
            # Auto-save check
            self._auto_save_check()
            
            # Delay between requests
            time.sleep(self.config.get('delay_between_requests', 1))
        
        self.logger.info(f"Phase 2 completed. Total products scraped: {len(self.data)}")

    def scrape_categories(self) -> List[Dict]:
        """Extract all product categories from the menu."""
        try:
            if self.interrupted:
                return []
                
            config = self.config['categories']
            
            # Check if dropdown navigation is enabled
            if config.get('dropdown', False):
                self.logger.info("Dropdown navigation enabled, looking for dropdown trigger")
                
                if 'dropdown_trigger' in config:
                    dropdown_trigger = self.wait_for_element(config['dropdown_trigger'])
                    
                    if dropdown_trigger:
                        self.logger.info("Found dropdown trigger, clicking to reveal categories")
                        try:
                            dropdown_trigger.click()
                            time.sleep(2)
                        except Exception as e:
                            self.logger.warning(f"Direct click failed: {e}")
                            try:
                                self.driver.execute_script("arguments[0].click();", dropdown_trigger)
                                time.sleep(2)
                            except Exception as js_e:
                                self.logger.error(f"JavaScript click also failed: {js_e}")
            
            # Wait for categories container
            container = self.wait_for_element(config['container_selector'], timeout=20)
            
            if not container:
                self.logger.warning(f"Categories container not found with selector: {config['container_selector']}")
                # Try alternative selectors
                alternative_selectors = [
                    "nav",
                    ".nav",
                    ".navigation",
                    ".menu",
                    ".header-nav",
                    "[class*='nav']",
                    "[class*='menu']"
                ]
                
                for alt_selector in alternative_selectors:
                    container = self.wait_for_element(alt_selector, timeout=5)
                    if container:
                        self.logger.info(f"Found categories with alternative selector: {alt_selector}")
                        break
                
                if not container:
                    self.logger.error("Could not find categories container")
                    return []
            
            # Get category elements
            category_elements = self.get_elements(config['item_selector'])
            
            if not category_elements:
                self.logger.warning(f"No category elements found with selector: {config['item_selector']}")
                # Try alternative selectors for categories
                alternative_item_selectors = [
                    "a[href*='category']",
                    "a[href*='products']",
                    ".nav a",
                    "nav a",
                    "li a"
                ]
                
                for alt_selector in alternative_item_selectors:
                    category_elements = self.get_elements(alt_selector)
                    if category_elements:
                        self.logger.info(f"Found categories with alternative item selector: {alt_selector}")
                        break
            
            categories = []
            for element in category_elements:
                try:
                    name = self.get_element_text(element)
                    url = self.get_element_attribute(element, 'href')
                    
                    if name and url and name.strip():
                        # Make URL absolute if it's relative
                        if url.startswith('/'):
                            url = 'https://www.shein.co.uk' + url
                        
                        categories.append({
                            'name': name.strip(),
                            'url': url
                        })
                except Exception as e:
                    self.logger.debug(f"Failed to extract category data: {e}")
            
            self.logger.info(f"Found {len(categories)} categories")
            return categories
            
        except Exception as e:
            self.logger.error(f"Category scraping failed: {e}")
            return []

    def scrape_subcategories(self, category_url: str) -> List[Dict]:
        """Extract subcategories from a category page."""
        try:
            if self.interrupted:
                return []
            
            if not self.navigate_to_url(category_url):
                return []
            
            subconfig = self.config.get('subcategories', {})
            if not subconfig.get('enabled', False):
                return []
            
            subcategory_elements = self.get_elements(subconfig['item_selector'])
            
            subcategories = []
            for element in subcategory_elements:
                try:
                    name = self.get_element_text(element)
                    url = self.get_element_attribute(element, 'href')
                    
                    if name and url:
                        if url.startswith('/'):
                            url = 'https://www.shein.co.uk' + url
                        
                        subcategories.append({
                            'name': name.strip(),
                            'url': url
                        })
                except Exception as e:
                    self.logger.debug(f"Failed to extract subcategory data: {e}")
            
            return subcategories
            
        except Exception as e:
            self.logger.error(f"Subcategory scraping failed: {e}")
            return []

    def scrape_product_details(self, product_url: str) -> Dict:
        """Extract detailed product information."""
        product_data = {
            'url': product_url,
            'created_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    
        if self.interrupted:
            return product_data
    
        if not self.navigate_to_url(product_url):
            return product_data
    
        # Check if we need to click a button to display product details
        if 'details_button' in self.config['product_details']:
            self._click_product_button(self.config['product_details']['details_button'], "details")
        
        self._get_basic_product_info_with_fallbacks(product_data)
    
        if 'variants' in self.config['product_details'] and not self.interrupted:
            try:
                if 'variants_button' in self.config['product_details']:
                    self._click_product_button(self.config['product_details']['variants_button'], "variants")
                
                product_data['variants'] = self._get_product_variants()
            except Exception as e:
                self.logger.warning(f"Failed to get variants: {e}")
    
        if 'reviews' in self.config and not self.interrupted:
            try:
                reviews_data = self.scrape_ratings_and_reviews()
                product_data.update(reviews_data)
            except Exception as e:
                self.logger.warning(f"Failed to get reviews: {e}")
                product_data['reviews'] = []
    
        self.logger.info(f"Scraped product: {product_data.get('title', product_url)}")
        return product_data
    
    def _click_product_button(self, selector: str, button_type: str) -> bool:
        """Click on a button to show product details, variants, etc."""
        if self.interrupted:
            return False
            
        try:
            button = self.wait_for_element(selector, timeout=10)
            if button:
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                    button
                )
                time.sleep(1)

                try:
                    button.click()
                    time.sleep(2)
                    return True
                except Exception as e:
                    self.driver.execute_script("arguments[0].click();", button)
                    time.sleep(2)
                    return True

            return False
        except Exception as e:
            self.logger.error(f"Error clicking {button_type} button: {e}")
            return False

    def _get_basic_product_info_with_fallbacks(self, product_data: Dict) -> None:
        """Extract basic product fields with fallbacks for missing elements."""
        if self.interrupted:
            return
            
        for field, selector in self.config['product_details'].items():
            if field in ['variants', 'details_button', 'variants_button']:
                continue

            element = self.wait_for_element(selector, timeout=10)

            if element:
                product_data[field] = self.get_element_text(element)
            else:
                # Try alternative selectors for key fields
                if field == 'title':
                    alternative_selectors = [
                        'h1',
                        '.product-title',
                        '[class*="title"]',
                        '.product-name'
                    ]
                elif field == 'price':
                    alternative_selectors = [
                        '.price',
                        '[class*="price"]',
                        '.cost',
                        '.amount'
                    ]
                else:
                    alternative_selectors = []
                
                found = False
                for alt_selector in alternative_selectors:
                    element = self.wait_for_element(alt_selector, timeout=5)
                    if element:
                        product_data[field] = self.get_element_text(element)
                        found = True
                        break
                
                if not found:
                    product_data[field] = None

        # Handle final_price conditionally
        if 'final_price' in product_data and (product_data['final_price'] is None or product_data['final_price'] == ""):
            if 'final_price' in product_data:
                del product_data['final_price']

    def _get_product_variants(self) -> List[Dict]:
        """Extract variant information if available."""
        variants = []
        
        if self.interrupted:
            return variants
            
        config = self.config['product_details']['variants']
        
        if 'variant_trigger' in config:
            self._activate_variants(config)
            
        for variant in self.get_elements(config['variant_selector']):
            if self.interrupted:
                break
            variants.append(self._process_variant(variant, config))
            
        return variants

    def _activate_variants(self, config: Dict):
        """Click variant trigger if needed."""
        if self.interrupted:
            return
            
        trigger = self.wait_for_element(config['variant_trigger'])
        if trigger:
            try:
                trigger.click()
                time.sleep(1)
            except Exception as e:
                self.logger.error(f"Variant activation failed: {e}")

    def _process_variant(self, variant, config: Dict) -> Dict:
        """Extract data for a single variant."""
        variant_data = {}
        
        if self.interrupted:
            return variant_data
        
        if config.get('click_variant', False):
            try:
                variant.click()
                time.sleep(1)
            except Exception as e:
                self.logger.error(f"Variant click failed: {e}")
                return variant_data
                
        for attr, selector in config['attributes'].items():
            if self.interrupted:
                break
            try:
                elements = (variant.find_elements(By.CSS_SELECTOR, selector) or 
                          self.get_elements(selector))
                if elements:
                    variant_data[attr] = self.get_element_text(elements[0])
            except Exception as e:
                self.logger.debug(f"Variant attribute {attr} failed: {e}")
                
        return variant_data

    def scrape_ratings_and_reviews(self) -> Dict:
        """Extract ratings and reviews for current product."""
        result = {
            'reviews': []
        }
        
        if self.interrupted:
            return result
        
        try:
            config = self.config['reviews']
            
            if 'pop_up' in config:
                self._click_reviews_button(config['pop_up'])
            
            self._scroll_to_reviews_section(config)
            result['reviews'] = self._collect_all_reviews(config)
            
        except Exception as e:
            self.logger.error(f"Review scraping failed: {e}")
            
        return result

    def _click_reviews_button(self, selector: str) -> bool:
        """Click on a button to show reviews"""
        if self.interrupted:
            return False
            
        try:
            button = self.wait_for_element(selector, timeout=10)
            if button:
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                    button
                )
                time.sleep(1)
                
                try:
                    button.click()
                    time.sleep(2)
                    return True
                except Exception as e:
                    self.driver.execute_script("arguments[0].click();", button)
                    time.sleep(2)
                    return True
            
            return False
        except Exception as e:
            self.logger.error(f"Error clicking reviews button: {e}")
            return False
    
    def _scroll_to_reviews_section(self, config: Dict) -> bool:
        """Ensure reviews section is visible."""
        if self.interrupted:
            return False
            
        if 'modal_selectors' in config:
            modal_selectors = config['modal_selectors']
            for selector in modal_selectors:
                modal = self.wait_for_element(selector, timeout=5)
                if modal:
                    return True

        selectors = config['container_selector'].split(',')
        for selector in selectors:
            selector = selector.strip()
            section = self.wait_for_element(selector, timeout=10)
            if section:
                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                        section
                    )
                    time.sleep(1)
                    return True
                except Exception as e:
                    self.logger.warning(f"Scroll to section failed: {e}")

        try:
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.7);")
            time.sleep(1)
        except Exception as e:
            self.logger.warning(f"JS scroll fallback failed: {e}")

        return True
    
    def _collect_all_reviews(self, config: Dict) -> List[Dict]:
        """Collect all reviews with pagination handling."""
        reviews = []
        max_reviews = config.get('max_reviews', float('inf'))
        
        if self.interrupted:
            return reviews
        
        selectors = config['review_item_selector'].split(',')
        current_reviews = []
        
        for selector in selectors:
            selector = selector.strip()
            elements = self.get_elements(selector)
            if elements:
                current_reviews = elements
                break
            
        if len(current_reviews) == 0:
            time.sleep(3)
            for selector in selectors:
                selector = selector.strip()
                elements = self.get_elements(selector)
                if elements:
                    current_reviews = elements
                    break
            
            if len(current_reviews) == 0:
                return reviews
        
        for i, review_element in enumerate(current_reviews):
            if self.interrupted or i >= max_reviews:
                break
            review_data = self._extract_review_data(review_element, config['fields'])
            if review_data:
                reviews.append(review_data)
        
        # Handle pagination if configured
        if ('pagination' in config and 
            config['pagination'].get('type') == 'infinite_scroll' and 
            len(reviews) < max_reviews and
            len(current_reviews) > 0 and
            not self.interrupted):
            
            attempts = 0
            max_attempts = 20
            
            while (len(reviews) < max_reviews and 
                   attempts < max_attempts and 
                   not self.interrupted):
                
                prev_len = len(reviews)
                
                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView(false);", 
                        current_reviews[-1]
                    )
                except StaleElementReferenceException:
                    self.driver.execute_script(
                        "window.scrollTo(0, document.body.scrollHeight);"
                    )
                
                time.sleep(config['pagination'].get('scroll_delay', 1.5))
                
                for selector in selectors:
                    selector = selector.strip()
                    elements = self.get_elements(selector)
                    if elements and len(elements) > len(current_reviews):
                        current_reviews = elements
                        break
                    
                for i in range(len(reviews), len(current_reviews)):
                    if i >= max_reviews or self.interrupted:
                        break
                    try:
                        review_data = self._extract_review_data(
                            current_reviews[i], 
                            config['fields']
                        )
                        if review_data:
                            reviews.append(review_data)
                    except Exception as e:
                        self.logger.warning(f"Failed to extract review {i}: {e}")
                
                if len(reviews) == prev_len:
                    attempts += 1
                    self.driver.execute_script("window.scrollBy(0, 500);")
                else:
                    attempts = 0
        
        return reviews[:max_reviews]
    
    def _extract_review_data(self, element, field_config: Dict) -> Dict:
        """Extract all fields from a review element."""
        review = {}
        
        if self.interrupted:
            return review
        
        for field, selector in field_config.items():
            selectors = [s.strip() for s in selector.split(',')]
            
            found = False
            for single_selector in selectors:
                try:
                    field_element = element.find_element(By.CSS_SELECTOR, single_selector)
                    review[field] = self.get_element_text(field_element)
                    found = True
                    break
                except (NoSuchElementException, StaleElementReferenceException):
                    continue
                
            if not found:
                review[field] = None
                    
        return review

    def save_to_csv(self, output_path: str = None) -> None:
        """Save scraped data to CSV file."""
        if output_path is None:
            output_path = self.csv_path
            
        try:
            if not self.data:
                self.logger.warning("No data to save")
                return

            flat_data = []
            for product in self.data:
                product_copy = {k: v for k, v in product.items() 
                              if k not in ['variants', 'reviews']}

                if 'price' in product_copy and 'final_price' in product_copy:
                    product_copy['regular_price'] = product_copy['price']
                    product_copy['price'] = product_copy['final_price']
                    del product_copy['final_price']

                if 'reviews' in product:
                    product_copy['review_count'] = len(product['reviews'])

                flat_data.append(product_copy)

            pd.DataFrame(flat_data).to_csv(output_path, index=False, encoding='utf-8')
            self.logger.info(f"Data saved to {output_path}")

        except Exception as e:
            self.logger.error(f"CSV save failed: {e}")

    def save_to_json(self, output_path: str = None) -> None:
        """Save scraped data to JSON file."""
        if output_path is None:
            output_path = self.json_path
            
        try:
            if not self.data:
                self.logger.warning("No data to save")
                return

            processed_data = []
            for product in self.data:
                product_copy = product.copy()

                if 'price' in product_copy and 'final_price' in product_copy:
                    product_copy['regular_price'] = product_copy['price']
                    product_copy['price'] = product_copy['final_price']
                    del product_copy['final_price']

                processed_data.append(product_copy)

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(processed_data, f, ensure_ascii=False, indent=4)
            self.logger.info(f"Data saved to {output_path}")

        except Exception as e:
            self.logger.error(f"JSON save failed: {e}")

    def get_page_source(self, url: str, output_path: str = 'page_source.html') -> None:
        """Save page HTML for debugging."""
        try:
            if self.navigate_to_url(url):
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(self.driver.page_source)
                self.logger.info(f"Page source saved to {output_path}")
        except Exception as e:
            self.logger.error(f"Page source save failed: {e}")

    def print_checkpoint_status(self):
        """Print current checkpoint status."""
        data = self.checkpoint.data
        phase = ScrapingPhase(data["phase"])
        
        print(f"\n{'='*60}")
        print(f"CHECKPOINT STATUS")
        print(f"{'='*60}")
        print(f"Current Phase: {phase.value.upper()}")
        print(f"Last Update: {data['last_update']}")
        print(f"Current Category Index: {data['current_category_index']}")
        print(f"Current Subcategory Index: {data['current_subcategory_index']}")
        print(f"Current Page: {data['current_page']}")
        print(f"Total URLs Collected: {data['total_urls_found']}")
        print(f"Total Details Scraped: {data['total_details_scraped']}")
        print(f"URLs Pending Processing: {len(self.checkpoint.get_unprocessed_urls())}")
        print(f"{'='*60}\n")


def main():
    """Handle command-line arguments and run the scraper."""
    parser = argparse.ArgumentParser(
        description='Enhanced Web Scraper with two-phase approach and checkpointing'
    )
    
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default='shein.json',
        help='Path to configuration file (default: shein.json)'
    )
    
    parser.add_argument(
        '-p', '--pages', 
        type=int, 
        default=None,
        help='Maximum number of pages per category (default: all)'
    )
    
    parser.add_argument(
        '-n', '--max-products', 
        type=int, 
        default=None,
        help='Maximum number of products to scrape (default: all)'
    )
    
    parser.add_argument(
        '-m', '--max-categories', 
        type=int, 
        default=None,
        help='Maximum number of categories to scrape (default: all)'
    )
    
    parser.add_argument(
        '-o', '--output', 
        type=str, 
        default='scraped_data',
        help='Base filename for output (default: scraped_data)'
    )
    
    parser.add_argument(
        '--auto-save', 
        type=int, 
        default=10,
        help='Auto-save every N products (default: 10, set to 0 to disable)'
    )
    
    parser.add_argument(
        '--csv', 
        action='store_true',
        help='Save results to CSV (default if no format specified)'
    )
    
    parser.add_argument(
        '--json', 
        action='store_true',
        help='Save results to JSON (default if no format specified)'
    )
    
    parser.add_argument(
        '--debug', 
        action='store_true',
        help='Save page source for debugging'
    )
    
    parser.add_argument(
        '--no-resume', 
        action='store_true',
        help='Start fresh without resuming from checkpoint'
    )
    
    parser.add_argument(
        '--reset', 
        action='store_true',
        help='Reset checkpoint and start completely fresh'
    )
    
    parser.add_argument(
        '--status', 
        action='store_true',
        help='Show current checkpoint status and exit'
    )
    
    args = parser.parse_args()
    
    if not args.csv and not args.json:
        args.csv = True
        args.json = True
    
    scraper = None
    try:
        scraper = WebScraper(
            args.config, 
            max_pages_per_category=args.pages,
            max_products=args.max_products,
            max_categories=args.max_categories,
            output_base=args.output,
            auto_save_interval=args.auto_save,
            resume=not args.no_resume,
            reset_checkpoint=args.reset
        )
        
        if args.status:
            scraper.print_checkpoint_status()
            return 0
        
        if args.debug:
            scraper.driver = scraper._setup_driver()
            scraper.get_page_source(scraper.config['homepage_url'], 'homepage.html')
            scraper._cleanup()
        
        print("Starting enhanced scraper with two-phase approach...")
        print("Phase 1: Collecting product URLs and sales data")
        print("Phase 2: Scraping detailed product information")
        print("Press Ctrl+C at any time to save data and exit gracefully.")
        
        scraper.print_checkpoint_status()
        
        scraper.scrape_website()
        
        # Final save if not interrupted
        if not scraper.interrupted:
            if args.csv:
                scraper.save_to_csv()
            
            if args.json:
                scraper.save_to_json()
                
            print(f"Scraping completed successfully. Found {len(scraper.data)} products.")
        else:
            print(f"Scraping was interrupted. Total products collected: {len(scraper.data)}")
        
        return 0
        
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
        if scraper and scraper.data:
            scraper._save_current_data()
        return 0
        
    except Exception as e:
        logging.error(f"Script failed: {e}", exc_info=True)
        print(f"Error: {e}")
        if scraper and scraper.data:
            print("Saving collected data before exit...")
            scraper._save_current_data()
        return 1


if __name__ == "__main__":
    exit(main())