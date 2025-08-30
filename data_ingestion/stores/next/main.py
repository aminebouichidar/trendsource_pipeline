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

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager


class WebScraper:
    """Main web scraper class for product data extraction with URL collection and checkpoint functionality."""
    
    def __init__(self, config_path: str, max_pages_per_category: int = None, max_products: int = None, max_categories: int = None, output_base: str = "scraped_data", auto_save_interval: int = 10, urls_only: bool = False):
        """
        Initialize the WebScraper with configuration.
        
        Args:
            config_path: Path to JSON config file with CSS selectors
            max_pages_per_category: Limit pages per category (None for all)
            max_products: Limit number of products to scrape (None for all)
            max_categories: Limit number of categories to scrape (None for all)
            output_base: Base filename for output files
            auto_save_interval: Save data every N products (default: 10)
            urls_only: If True, only collect URLs without scraping details
        """
        self.logger = self._setup_logger()
        self.config = self._load_config(config_path)
        self.driver = self._setup_driver()
        self.data = []
        self.product_urls = []  # List to store all product URLs
        self.processed_urls = set()  # Set to track processed URLs
        self.max_pages_per_category = max_pages_per_category
        self.max_products = max_products
        self.max_categories = max_categories
        self.output_base = output_base
        self.auto_save_interval = auto_save_interval
        self.urls_only = urls_only
        self.products_scraped_count = 0
        self.interrupted = False
        self.csv_path = f"{output_base}.csv"
        self.json_path = f"{output_base}.json"
        self.urls_path = f"{output_base}_urls.json"  # File to store collected URLs
        self.checkpoint_path = f"{output_base}_checkpoint.json"  # Checkpoint file
        
        # Load existing data and URLs if files exist
        self._load_existing_data()
        self._load_existing_urls()
        self._load_checkpoint()
        
        # Set up signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _load_existing_urls(self):
        """Load existing product URLs from file if it exists."""
        if os.path.exists(self.urls_path):
            try:
                with open(self.urls_path, 'r', encoding='utf-8') as f:
                    url_data = json.load(f)
                self.product_urls = url_data.get('urls', [])
                self.logger.info(f"Loaded {len(self.product_urls)} existing URLs from {self.urls_path}")
            except Exception as e:
                self.logger.warning(f"Could not load existing URLs: {e}")
                self.product_urls = []
        else:
            self.product_urls = []
            self.logger.info("No existing URLs file found")

    def _load_checkpoint(self):
        """Load checkpoint information if it exists."""
        if os.path.exists(self.checkpoint_path):
            try:
                with open(self.checkpoint_path, 'r', encoding='utf-8') as f:
                    checkpoint_data = json.load(f)
                self.processed_urls = set(checkpoint_data.get('processed_urls', []))
                last_processed_index = checkpoint_data.get('last_processed_index', -1)
                self.logger.info(f"Loaded checkpoint: {len(self.processed_urls)} processed URLs, last index: {last_processed_index}")
            except Exception as e:
                self.logger.warning(f"Could not load checkpoint: {e}")
                self.processed_urls = set()
        else:
            self.processed_urls = set()
            self.logger.info("No checkpoint file found")

    def _save_checkpoint(self):
        """Save current progress to checkpoint file."""
        try:
            checkpoint_data = {
                'processed_urls': list(self.processed_urls),
                'last_processed_index': len(self.processed_urls) - 1,
                'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'total_urls': len(self.product_urls),
                'remaining_urls': len(self.product_urls) - len(self.processed_urls)
            }
            with open(self.checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(checkpoint_data, f, ensure_ascii=False, indent=2)
            self.logger.info(f"Checkpoint saved: {len(self.processed_urls)} processed URLs")
        except Exception as e:
            self.logger.error(f"Failed to save checkpoint: {e}")

    def _save_urls(self):
        """Save collected product URLs to file."""
        try:
            url_data = {
                'urls': self.product_urls,
                'total_count': len(self.product_urls),
                'collected_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'categories_processed': getattr(self, 'categories_processed', 0)
            }
            with open(self.urls_path, 'w', encoding='utf-8') as f:
                json.dump(url_data, f, ensure_ascii=False, indent=2)
            self.logger.info(f"Saved {len(self.product_urls)} URLs to {self.urls_path}")
        except Exception as e:
            self.logger.error(f"Failed to save URLs: {e}")

    def _load_existing_data(self):
        """Load existing data from files if they exist to continue scraping."""
        # Load from JSON if it exists (more complete data structure)
        if os.path.exists(self.json_path):
            try:
                with open(self.json_path, 'r', encoding='utf-8') as f:
                    existing_data = json.load(f)
                self.data = existing_data
                self.logger.info(f"Loaded {len(self.data)} existing products from {self.json_path}")
            except Exception as e:
                self.logger.warning(f"Could not load existing JSON data: {e}")
                self.data = []
        # Fallback to CSV if JSON doesn't exist but CSV does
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
        self._save_checkpoint()
        if self.product_urls:
            self._save_urls()
        self._cleanup()
        sys.exit(0)

    def _save_current_data(self):
        """Save current scraped data to the main files."""
        if self.data:
            self.save_to_csv(self.csv_path)
            self.save_to_json(self.json_path)
            self.logger.info(f"Saved {len(self.data)} products to {self.csv_path} and {self.json_path}")
        else:
            self.logger.info("No data to save.")

    def _auto_save_check(self):
        """Check if we should auto-save based on interval."""
        if (self.auto_save_interval > 0 and 
            self.products_scraped_count > 0 and 
            self.products_scraped_count % self.auto_save_interval == 0):
            
            self.save_to_csv(self.csv_path)
            self.save_to_json(self.json_path)
            self._save_checkpoint()
            self.logger.info(f"Auto-saved {len(self.data)} products and checkpoint")

    def _is_duplicate_product(self, product_url: str) -> bool:
        """Check if a product URL already exists in the data."""
        return any(item.get('url') == product_url for item in self.data)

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
        logger = logging.getLogger('zalando_scraper')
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
            chrome_options.add_argument(
                "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                
            )
            
            self._clean_driver_cache()
            
            driver_path = ChromeDriverManager().install()
            executable_path = self._find_chromedriver_executable(driver_path)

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

            user_agents = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/96.0.4664.110 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.1 Safari/605.1.15",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/96.0.4664.45 Safari/537.36"
            ]
            import random
            user_agent = random.choice(user_agents)
            chrome_options.add_argument(f"user-agent={user_agent}")

            
            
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
                self.logger.info(f"Navigated to {url}")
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

    def collect_all_product_urls(self) -> List[str]:
        """Main method to collect all product URLs from all categories."""
        try:
            if not self.navigate_to_url(self.config['homepage_url']):
                return []

            self.logger.info("="*60)
            self.logger.info("PHASE 1: COLLECTING PRODUCT URLs FROM ALL CATEGORIES")
            self.logger.info("="*60)

            categories = self.scrape_categories() 
            
            if self.max_categories is not None:
                categories = categories[:self.max_categories]
                self.logger.info(f"Limiting to {self.max_categories} categories")
            
            self.categories_processed = 0
            
            for category in categories:
                if self.interrupted:
                    self.logger.info("URL collection interrupted by user")
                    break
                    
                self._collect_urls_from_category(category)
                self.categories_processed += 1

            # Remove duplicates while preserving order
            seen = set()
            unique_urls = []
            for url in self.product_urls:
                if url not in seen:
                    seen.add(url)
                    unique_urls.append(url)
            
            self.product_urls = unique_urls
            self._save_urls()

            self.logger.info("="*60)
            self.logger.info(f"URL COLLECTION COMPLETE: {len(self.product_urls)} unique URLs collected")
            self.logger.info("="*60)
            
            return self.product_urls
            
        except Exception as e:
            self.logger.error(f"URL collection failed: {e}")
            return self.product_urls
        finally:
            if not self.urls_only:
                # Don't cleanup driver if we're going to scrape details next
                pass
            else:
                self._cleanup()

    def scrape_product_details_from_urls(self) -> List[Dict]:
        """Scrape product details from collected URLs with checkpoint support."""
        if not self.product_urls:
            self.logger.warning("No product URLs to process. Run URL collection first.")
            return self.data

        self.logger.info("="*60)
        self.logger.info("PHASE 2: SCRAPING PRODUCT DETAILS FROM COLLECTED URLs")
        self.logger.info("="*60)

        remaining_urls = [url for url in self.product_urls if url not in self.processed_urls]
        
        self.logger.info(f"Total URLs: {len(self.product_urls)}")
        self.logger.info(f"Already processed: {len(self.processed_urls)}")
        self.logger.info(f"Remaining to process: {len(remaining_urls)}")

        if not remaining_urls:
            self.logger.info("All URLs have already been processed!")
            return self.data

        for i, product_url in enumerate(remaining_urls):
            if self.interrupted:
                self.logger.info("Product scraping interrupted by user")
                break
                
            if self.max_products is not None and len(self.data) >= self.max_products:
                self.logger.info(f"Reached max products: {self.max_products}")
                break

            # Skip if product already exists in data
            if self._is_duplicate_product(product_url):
                self.logger.info(f"Skipping duplicate product: {product_url}")
                self.processed_urls.add(product_url)
                continue

            self.logger.info(f"Processing URL {len(self.processed_urls) + 1}/{len(self.product_urls)}: {product_url}")
            
            product_data = self.scrape_product_details(product_url)
            
            if product_data and product_data.get('title'):  # Only add if we got valid data
                self.data.append(product_data)
                self.products_scraped_count += 1
                self.logger.info(f"Successfully scraped: {product_data.get('title', 'Unknown title')}")
            else:
                self.logger.warning(f"Failed to scrape product details from: {product_url}")

            # Mark URL as processed regardless of success/failure
            self.processed_urls.add(product_url)
            
            # Check for auto-save
            self._auto_save_check()
            
            time.sleep(self.config.get('delay_between_requests', 1))

        self.logger.info("="*60)
        self.logger.info(f"PRODUCT SCRAPING COMPLETE: {len(self.data)} products scraped")
        self.logger.info("="*60)
        
        return self.data

    def scrape_website(self) -> List[Dict]:
        """Main scraping workflow: collect URLs first, then scrape details."""
        try:
            # Phase 1: Collect all product URLs
            if not self.product_urls or len(self.product_urls) == 0:
                self.collect_all_product_urls()
            
            # Phase 2: Scrape product details (skip if urls_only mode)
            if not self.urls_only:
                self.scrape_product_details_from_urls()

            return self.data
            
        except Exception as e:
            self.logger.error(f"Scraping failed: {e}")
            return self.data
        finally:
            self._cleanup()

    def _collect_urls_from_category(self, category: Dict):
        """Collect product URLs from a category and its subcategories."""
        if self.interrupted:
            return
            
        self.logger.info(f"\n{'='*50}")
        self.logger.info(f"COLLECTING URLs FROM CATEGORY: {category['name']}")
        self.logger.info(f"URL: {category['url']}")
        self.logger.info(f"{'='*50}")

        # Check if subcategories are enabled
        subconfig = self.config.get('subcategories', {})

        if subconfig.get('enabled', False):
            self.logger.info("Subcategories enabled - collecting URLs from subcategories...")
            
            # Check if we should visit the category page or scrape subcategories directly
            should_visit_category = self.config['categories'].get('visit', True)
            
            # Get subcategories
            if should_visit_category:
                subcategories = self.scrape_subcategories(category['url'])
            else:
                subcategories = self.scrape_subcategories_from_current_page(category)

            skip_main = subconfig.get('skip_main_category', False)
            self.logger.info(f"Found {len(subcategories)} subcategories. Skip main category: {skip_main}")

            # If no subcategories found or we should not skip the main category
            if not subcategories or not skip_main:
                self.logger.info(f"Collecting URLs from main category: {category['name']}")
                category_urls = self.scrape_product_links(category['url'])
                self.product_urls.extend(category_urls)
                self.logger.info(f"Collected {len(category_urls)} URLs from main category")

            # Process each subcategory
            for subcategory in subcategories:
                if self.interrupted:
                    break
                    
                self.logger.info(f"Collecting URLs from subcategory: {subcategory['name']}")
                subcategory_urls = self.scrape_product_links(subcategory['url'])
                self.product_urls.extend(subcategory_urls)
                self.logger.info(f"Collected {len(subcategory_urls)} URLs from subcategory")
        else:
            self.logger.info("Subcategories disabled - collecting URLs only from main category")
            category_urls = self.scrape_product_links(category['url'])
            self.product_urls.extend(category_urls)
            self.logger.info(f"Collected {len(category_urls)} URLs from main category")

        self.logger.info(f"Total URLs collected so far: {len(self.product_urls)}")

    def scrape_categories(self) -> List[Dict]:
        """Extract all product categories from the menu, handling dropdowns if configured."""
        try:
            if self.interrupted:
                return []
                
            config = self.config['categories']
            
            # Check if dropdown navigation is enabled
            if config.get('dropdown', False):
                self.logger.info("Dropdown navigation enabled, looking for dropdown trigger")
                
                # Check if dropdown trigger selector is provided
                if 'dropdown_trigger' in config:
                    dropdown_trigger = self.wait_for_element(config['dropdown_trigger'])
                    
                    if dropdown_trigger:
                        self.logger.info("Found dropdown trigger, clicking to reveal categories")
                        try:
                            # Try direct click
                            dropdown_trigger.click()
                            time.sleep(2)  # Wait for dropdown animation
                        except Exception as e:
                            self.logger.warning(f"Direct click failed: {e}")
                            try:
                                # Try JavaScript click as fallback
                                self.driver.execute_script("arguments[0].click();", dropdown_trigger)
                                time.sleep(2)  # Wait for dropdown animation
                            except Exception as js_e:
                                self.logger.error(f"JavaScript click also failed: {js_e}")
                    else:
                        self.logger.warning("Dropdown trigger not found, attempting to locate categories directly")
                else:
                    self.logger.warning("Dropdown navigation enabled but no trigger selector provided")
            
            # Continue with normal category extraction
            container = self._find_category_container(config)
            
            if not container:
                return self._get_categories_directly(config)
                
            return [
                {'name': self.get_element_text(el), 
                 'url': self.get_element_attribute(el, 'href')}
                for el in self.get_elements(config['item_selector'])
                if self.get_element_attribute(el, 'href')
            ]
            
        except Exception as e:
            self.logger.error(f"Category scraping failed: {e}")
            return []

    def _find_category_container(self, config: Dict) -> Optional[Any]:
        """Locate category container with fallback selectors."""
        container = self.wait_for_element(config['container_selector'])
        
        if not container:
            for selector in [
                "div[data-testid='top-categories-container']",
                "[data-testid='top-categories-container']",
                "nav ul li[data-testid='top-category']"
            ]:
                container = self.wait_for_element(selector)
                if container:
                    break
                    
        return container

    def _get_categories_directly(self, config: Dict) -> List[Dict]:
        """Fallback method to get categories without container."""
        elements = (self.get_elements(config['item_selector']) or 
                   self.get_elements("li[data-testid='top-category'] a"))
        
        return [
            {'name': self.get_element_text(el), 
             'url': self.get_element_attribute(el, 'href')}
            for el in elements
            if self.get_element_attribute(el, 'href')
        ]

    def scrape_subcategories_from_current_page(self, category: Dict) -> List[Dict]:
        """Extract subcategories directly from the current page without navigating to category URL."""
        subcategories = []
        self.logger.info(f"Attempting to scrape subcategories for '{category['name']}' from current page")
        
        if self.interrupted:
            return subcategories
        
        # Get configuration
        config = self.config.get('subcategories', {})
        
        # Try to find subcategory container that matches the category
        container_selector = config.get('container_selector', '')
        item_selector = config.get('item_selector', '')
        
        # Try to find subcategory elements directly
        try:
            # Look for subcategory elements
            self.logger.debug(f"Looking for subcategory items with selector: '{item_selector}'")
            subcategory_elements = self.get_elements(item_selector)
            self.logger.info(f"Found {len(subcategory_elements)} potential subcategory elements")
            
            if not subcategory_elements:
                # Try alternative selectors
                alt_selectors = config.get('alternative_selectors', [])
                for alt_selector in alt_selectors:
                    self.logger.debug(f"Trying alternative selector: '{alt_selector}'")
                    subcategory_elements = self.get_elements(alt_selector)
                    if subcategory_elements:
                        self.logger.info(f"Found {len(subcategory_elements)} elements with alternative selector")
                        break
                        
            # Process subcategory elements
            for element in subcategory_elements:
                if self.interrupted:
                    break
                    
                name = self.get_element_text(element)
                url = self.get_element_attribute(element, 'href')
                
                if not name and not url:
                    continue
                    
                if not url:
                    # Try to find URL in child elements
                    link_elements = element.find_elements(By.TAG_NAME, 'a')
                    if link_elements:
                        url = self.get_element_attribute(link_elements[0], 'href')
                        
                if not name:
                    # Try to find name in child elements
                    name = self.get_element_text(element.find_element(By.XPATH, ".//*"))
                    
                if name and url:
                    subcategory = {
                        'name': name.strip(),
                        'url': url if url.startswith('http') else f"https://www.next.co.uk{url}"
                    }
                    subcategories.append(subcategory)
                    self.logger.info(f"Added subcategory: {subcategory['name']} ({subcategory['url']})")
                    
        except Exception as e:
            self.logger.error(f"Error scraping subcategories from current page: {str(e)}")
            
        return subcategories

    def scrape_subcategories(self, category_url: str, current_depth: int = 1) -> List[Dict]:
        """Extract subcategories from a category page with enhanced logging and interruption handling."""
        subcategories = []
        
        if self.interrupted:
            return subcategories
            
        self.logger.info(f"Attempting to scrape subcategories from: {category_url} (Depth: {current_depth})")

        if not self.navigate_to_url(category_url):
            self.logger.warning(f"Failed to navigate to category URL: {category_url}")
            return subcategories

        # Get configuration
        config = self.config.get('subcategories', {})
        max_depth = config.get('max_depth', 1)
        container_selector = config.get('container_selector', '')
        item_selector = config.get('item_selector', '')

        self.logger.debug(f"Subcategory config - max_depth: {max_depth}, container: '{container_selector}', item: '{item_selector}'")

        # Stop if we've reached max depth
        if current_depth > max_depth:
            self.logger.info(f"Reached maximum depth ({max_depth}), stopping recursion")
            return subcategories

        # Wait for subcategory container with detailed logging
        container = None
        if container_selector:
            self.logger.debug(f"Looking for subcategory container with selector: '{container_selector}'")
            container = self.wait_for_element(container_selector)
            if container:
                self.logger.debug("Found subcategory container")
            else:
                self.logger.warning(f"Could not find subcategory container with selector: '{container_selector}'")
        else:
            self.logger.warning("No container selector defined in config")

        # Get subcategory elements with detailed logging
        subcategory_elements = []
        if item_selector:
            self.logger.debug(f"Looking for subcategory items with selector: '{item_selector}'")
            subcategory_elements = self.get_elements(item_selector)
            self.logger.info(f"Found {len(subcategory_elements)} potential subcategory elements")

            if not subcategory_elements:
                # Try alternative selectors if configured
                alt_selectors = config.get('alternative_selectors', [])
                for alt_selector in alt_selectors:
                    self.logger.debug(f"Trying alternative selector: '{alt_selector}'")
                    subcategory_elements = self.get_elements(alt_selector)
                    if subcategory_elements:
                        self.logger.info(f"Found {len(subcategory_elements)} elements with alternative selector")
                        break
        else:
            self.logger.warning("No item selector defined in config")

        # Log page source if debugging is needed
        if not subcategory_elements:
            self.logger.debug("No subcategory elements found. Current page structure:")
            self.logger.debug(f"Page title: {self.driver.title}")
            self.logger.debug(f"Page URL: {self.driver.current_url}")

        for i, element in enumerate(subcategory_elements):
            if self.interrupted:
                break
                
            try:
                self.logger.debug(f"Processing subcategory element {i+1}/{len(subcategory_elements)}")

                # Get name and URL with fallbacks
                name = self.get_element_text(element)
                url = self.get_element_attribute(element, 'href')

                self.logger.debug(f"Element text: '{name}'")
                self.logger.debug(f"Element href: '{url}'")

                if not name and not url:
                    self.logger.debug("Element has no text or URL, skipping")
                    continue

                if not url:
                    # Try to find URL in child elements if not directly on the element
                    self.logger.debug("No URL on main element, checking child <a> tags")
                    link_elements = element.find_elements(By.TAG_NAME, 'a')
                    if link_elements:
                        url = self.get_element_attribute(link_elements[0], 'href')
                        self.logger.debug(f"Found URL in child element: '{url}'")

                if not name:
                    # Try to find name in child elements
                    self.logger.debug("No name on main element, checking child elements")
                    try:
                        name = self.get_element_text(element.find_element(By.XPATH, ".//*[text()]"))
                        self.logger.debug(f"Found name in child element: '{name}'")
                    except:
                        pass

                if name and url:
                    subcategory = {
                        'name': name.strip(),
                        'url': url if url.startswith('http') else f"https://www.next.co.uk{url}"
                    }
                    subcategories.append(subcategory)
                    self.logger.info(f"Added subcategory: {subcategory['name']} ({subcategory['url']})")

                    # Recursively get nested subcategories if needed
                    if current_depth < max_depth and not self.interrupted:
                        self.logger.debug(f"Recursing into subcategory: {subcategory['name']}")
                        nested_subcategories = self.scrape_subcategories(
                            subcategory['url'], 
                            current_depth + 1
                        )
                        for nested in nested_subcategories:
                            # Create hierarchical naming
                            nested['name'] = f"{name} > {nested['name']}"
                            subcategories.append(nested)
                            self.logger.debug(f"Added nested subcategory: {nested['name']}")
                else:
                    self.logger.warning(f"Incomplete subcategory data - name: '{name}', url: '{url}'")

            except Exception as e:
                self.logger.error(f"Error processing subcategory element {i+1}: {str(e)}")

        self.logger.info(f"Found {len(subcategories)} subcategories at depth {current_depth}")
        return subcategories
    
    def scrape_product_links(self, category_url: str) -> List[str]:
        """Extract all product links from category pages with ultra-robust infinite scroll support."""
        links = []
        scroll_count = 0
        consecutive_no_content = 0
        max_consecutive_failures = self.config['pagination'].get('max_no_content_attempts', 5)
        max_total_scrolls = self.config['pagination'].get('max_total_scrolls', 200)  # Safety limit
        
        if self.interrupted:
            return links
        
        if not self.navigate_to_url(category_url):
            return links

        self.logger.info(f"🚀 Starting ultra-persistent product URL collection from: {category_url}")
        self.logger.info(f"📋 Configuration: max_consecutive_failures={max_consecutive_failures}, max_total_scrolls={max_total_scrolls}")
        
        # Initial setup - scroll to top and wait
        self.driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(3)
        
        # Get initial batch of links
        initial_links = self._get_links_from_page()
        links.extend(initial_links)
        self.logger.info(f"📦 Initial load: Found {len(initial_links)} product links")

        while True:
            if self.interrupted:
                self.logger.info("🛑 Interrupted by user")
                break
            
            scroll_count += 1
            
            # Safety check - prevent infinite loops
            if scroll_count > max_total_scrolls:
                self.logger.warning(f"🚨 Reached maximum scroll limit ({max_total_scrolls}). Stopping to prevent infinite loop.")
                break
            
            # Check if we should stop based on page limits
            if self._should_stop_scraping_urls(scroll_count, links):
                break
            
            self.logger.info(f"📜 Scroll attempt {scroll_count}...")
            
            # Record state before scrolling
            links_before = len(links)
            
            # Try to scroll and load more content
            pagination_type = self.config['pagination']['type']
            
            if pagination_type == 'infinite_scroll':
                # Attempt infinite scroll with ultra-conservative detection
                content_loaded = self._handle_infinite_scroll()
                
                # Get new links after scrolling
                current_page_links = self._get_links_from_page()
                
                # Count truly new links (not duplicates)
                new_links_count = 0
                for link in current_page_links:
                    if link not in links:
                        links.append(link)
                        new_links_count += 1
                
                links_after = len(links)
                
                # Determine if we made progress
                progress_made = new_links_count > 0 or content_loaded
                
                if progress_made:
                    consecutive_no_content = 0  # Reset failure counter
                    self.logger.info(f"  ✅ Progress made: {new_links_count} new links, total: {links_after}")
                else:
                    consecutive_no_content += 1
                    self.logger.info(f"  ❌ No progress: {consecutive_no_content}/{max_consecutive_failures} failures")
                
                # Ultra-conservative stopping condition
                if consecutive_no_content >= max_consecutive_failures:
                    self.logger.info(f"🏁 Stopping: {consecutive_no_content} consecutive scrolls with no new content")
                    
                    # Do one final verification scroll to be absolutely sure
                    self.logger.info("🔍 Performing final verification scroll...")
                    time.sleep(2)
                    
                    final_content_loaded = self._handle_infinite_scroll()
                    final_links = self._get_links_from_page()
                    final_new_count = sum(1 for link in final_links if link not in links)
                    
                    if final_new_count > 0 or final_content_loaded:
                        self.logger.info(f"🎉 Final verification found {final_new_count} more links! Continuing...")
                        for link in final_links:
                            if link not in links:
                                links.append(link)
                        consecutive_no_content = 0  # Reset and continue
                    else:
                        self.logger.info("✋ Final verification confirmed no more content. Stopping.")
                        break
                        
            elif pagination_type == 'next_button':
                # Handle next button pagination
                if not self._go_to_next_page(self.config['pagination']):
                    self.logger.info("🔚 No more next button found")
                    break
                    
                # Get links from new page
                page_links = self._get_links_from_page()
                new_count = 0
                for link in page_links:
                    if link not in links:
                        links.append(link)
                        new_count += 1
                
                if new_count == 0:
                    consecutive_no_content += 1
                else:
                    consecutive_no_content = 0
                    
                self.logger.info(f"  📄 Next page: {new_count} new links, total: {len(links)}")
                
            else:
                self.logger.warning(f"❓ Unknown pagination type: {pagination_type}")
                break
            
            # Progress reporting every 10 scrolls
            if scroll_count % 10 == 0:
                self.logger.info(f"📊 Progress Report: {scroll_count} scrolls, {len(links)} total links, {consecutive_no_content} consecutive failures")
                
        # Final summary
        self.logger.info("="*60)
        self.logger.info(f"🎯 URL COLLECTION COMPLETE")
        self.logger.info(f"📜 Total scrolls performed: {scroll_count}")
        self.logger.info(f"🔗 Total unique product links found: {len(links)}")
        self.logger.info(f"❌ Final consecutive failures: {consecutive_no_content}")
        self.logger.info("="*60)
        
        return links

    def _get_links_from_page(self) -> List[str]:
        """Extract product links from current page."""
        config = self.config['product_list']
        links = []
        
        if self.interrupted:
            return links
        
        product_elements = self.get_elements(config['item_selector'])
        
        for el in product_elements:
            if self.interrupted:
                break
                
            try:
                if 'link_selector' in config:
                    link_elements = el.find_elements(By.CSS_SELECTOR, config['link_selector'])
                    if link_elements:
                        link_element = link_elements[0]
                    else:
                        link_element = el
                else:
                    link_element = el
                    
                product_url = self.get_element_attribute(link_element, 'href')
                
                if product_url and product_url not in links:
                    # Ensure URL is absolute
                    if not product_url.startswith('http'):
                        product_url = f"https://www.next.co.uk{product_url}"
                    links.append(product_url)
            except Exception as e:
                self.logger.warning(f"Failed to extract link: {e}")
                
        return links

    def _should_stop_scraping_urls(self, page_count: int, links: List[str]) -> bool:
        """Check if we've reached page limit during URL collection."""
        if self.interrupted:
            return True
            
        if (self.max_pages_per_category is not None and 
            page_count >= self.max_pages_per_category):
            self.logger.info(f"Reached max pages: {self.max_pages_per_category}")
            return True
            
        return False

    def _handle_pagination(self) -> bool:
        """Handle pagination (next page or infinite scroll)."""
        if self.interrupted:
            return False
            
        pagination = self.config['pagination']
        
        if pagination['type'] == 'next_button':
            return self._go_to_next_page(pagination)
        elif pagination['type'] == 'infinite_scroll':
            return self._handle_infinite_scroll()
        return False

    def _go_to_next_page(self, config: Dict) -> bool:
        """Navigate to next page if available."""
        if self.interrupted:
            return False
            
        next_button = self.wait_for_element(config['selector'])
        if next_button and next_button.is_enabled():
            next_url = self.get_element_attribute(next_button, 'href')
            if next_url:
                return self.navigate_to_url(next_url)
            else:
                # Try clicking the button if no href
                try:
                    next_button.click()
                    time.sleep(3)
                    return True
                except Exception as e:
                    self.logger.warning(f"Failed to click next button: {e}")
                    return False
        return False

    def _handle_infinite_scroll(self) -> bool:
        """Scroll to load more items with ultra-conservative detection and multiple retry strategies."""
        if self.interrupted:
            return False
        
        pagination_config = self.config['pagination']
        scroll_pause_time = pagination_config.get('scroll_pause_time', 4)
        max_scroll_attempts = pagination_config.get('max_scroll_attempts', 5)
        
        # Get comprehensive state before scrolling
        last_height = self.driver.execute_script("return document.body.scrollHeight")
        scroll_top_before = self.driver.execute_script("return window.pageYOffset || document.documentElement.scrollTop")
        
        # Count products before scrolling
        config = self.config['product_list']
        products_before = len(self.get_elements(config['item_selector']))
        
        # Try multiple scrolling strategies
        scroll_strategies = [
            # Strategy 1: Scroll to absolute bottom
            "window.scrollTo(0, document.body.scrollHeight);",
            # Strategy 2: Scroll by large increment
            "window.scrollBy(0, 1000);",
            # Strategy 3: Scroll to 90% of page height
            "window.scrollTo(0, document.body.scrollHeight * 0.9);",
            # Strategy 4: Smooth scroll to bottom
            "window.scrollTo({top: document.body.scrollHeight, behavior: 'smooth'});",
        ]
        
        content_loaded = False
        
        for strategy_index, scroll_command in enumerate(scroll_strategies):
            if self.interrupted:
                break
                
            self.logger.debug(f"Trying scroll strategy {strategy_index + 1}/{len(scroll_strategies)}")
            
            # Execute scroll strategy
            try:
                self.driver.execute_script(scroll_command)
            except Exception as e:
                self.logger.warning(f"Scroll strategy {strategy_index + 1} failed: {e}")
                continue
            
            # Wait for content to load
            time.sleep(scroll_pause_time)
            
            # Check if new content appeared
            new_height = self.driver.execute_script("return document.body.scrollHeight")
            scroll_top_after = self.driver.execute_script("return window.pageYOffset || document.documentElement.scrollTop")
            products_after = len(self.get_elements(config['item_selector']))
            
            # Multiple checks for new content
            height_changed = new_height > last_height
            products_increased = products_after > products_before
            scroll_position_changed = abs(scroll_top_after - scroll_top_before) > 100
            
            self.logger.debug(f"Strategy {strategy_index + 1} results:")
            self.logger.debug(f"  Height: {last_height} -> {new_height} (changed: {height_changed})")
            self.logger.debug(f"  Products: {products_before} -> {products_after} (increased: {products_increased})")
            self.logger.debug(f"  Scroll pos: {scroll_top_before} -> {scroll_top_after} (moved: {scroll_position_changed})")
            
            if height_changed or products_increased:
                content_loaded = True
                self.logger.debug(f"✅ Strategy {strategy_index + 1} successfully loaded new content!")
                break
            
            # If no immediate success, try micro-scrolls for this strategy
            for micro_attempt in range(max_scroll_attempts):
                if self.interrupted:
                    break
                    
                self.logger.debug(f"  Micro-scroll attempt {micro_attempt + 1}/{max_scroll_attempts}")
                
                # Try small incremental scrolls
                self.driver.execute_script("window.scrollBy(0, 250);")
                time.sleep(scroll_pause_time / 3)
                
                # Check again
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                products_after = len(self.get_elements(config['item_selector']))
                
                if new_height > last_height or products_after > products_before:
                    content_loaded = True
                    self.logger.debug(f"✅ Micro-scroll {micro_attempt + 1} loaded new content!")
                    break
            
            if content_loaded:
                break
        
        # Final verification - wait a bit longer and check again
        if not content_loaded:
            self.logger.debug("No content detected with initial strategies, doing final verification...")
            time.sleep(scroll_pause_time * 2)  # Wait longer
            
            final_height = self.driver.execute_script("return document.body.scrollHeight")
            final_products = len(self.get_elements(config['item_selector']))
            
            if final_height > last_height or final_products > products_before:
                content_loaded = True
                self.logger.debug("✅ Final verification found new content!")
        
        # Log final results
        if content_loaded:
            self.logger.debug(f"🎉 New content successfully loaded!")
            return True
        else:
            self.logger.debug(f"❌ No new content after all strategies")
            return False

    def scrape_product_details(self, product_url: str) -> Dict:
        """Extract detailed product information with improved error handling and interruption support."""
        product_data = {
            'url': product_url,
            'created_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    
        if self.interrupted:
            return product_data
    
        if not self.navigate_to_url(product_url):
            return product_data
    
        # Check if we need to click a button to display product details or variants
        if 'details_button' in self.config['product_details']:
            self._click_product_button(self.config['product_details']['details_button'], "details")
        
        self._get_basic_product_info_with_fallbacks(product_data)
    
        if 'variants' in self.config['product_details'] and not self.interrupted:
            try:
                # Check if we need to click a button to show variants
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
                self.logger.info(f"Found {button_type} button, clicking...")
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                    button
                )
                time.sleep(1)

                try:
                    button.click()
                    self.logger.info(f"Clicked {button_type} button")
                    time.sleep(2)
                    return True
                except Exception as e:
                    self.logger.warning(f"Direct click failed: {e}")

                try:
                    self.driver.execute_script("arguments[0].click();", button)
                    self.logger.info(f"Clicked {button_type} button via JavaScript")
                    time.sleep(2)
                    return True
                except Exception as e:
                    self.logger.warning(f"JavaScript click failed: {e}")

            self.logger.warning(f"Could not find or click {button_type} button: {selector}")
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

            element = self.wait_for_element(selector)

            if element:
                product_data[field] = self.get_element_text(element)
                self.logger.debug(f"Scraped {field}: {product_data[field]}")
            else:
                if field in ['title', 'price']:
                    try:
                        js_result = self.driver.execute_script(f'''
                            return document.querySelector("{selector.split(',')[0]}") 
                                ? document.querySelector("{selector.split(',')[0]}").textContent.trim() 
                                : "";
                        ''')
                        if js_result:
                            product_data[field] = js_result
                            self.logger.debug(f"Scraped {field} via JS: {product_data[field]}")
                    except Exception as e:
                        self.logger.warning(f"JS fallback for {field} failed: {e}")
                        product_data[field] = None
                else:
                    product_data[field] = None

        # Handle final_price conditionally - remove it if null/empty
        if 'final_price' in product_data and (product_data['final_price'] is None or product_data['final_price'] == ""):
            self.logger.debug("Final price is empty, removing from product data")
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
        """Extract ratings and reviews for current product, handling both modal and direct content."""
        result = {
            'reviews': []
        }
        
        if self.interrupted:
            return result
        
        try:
            config = self.config['reviews']
            
            # If there's a pop-up button that needs to be clicked
            if 'pop_up' in config:
                self._click_reviews_button(config['pop_up'])
            
            # Try to scroll to reviews section (modal or direct)
            self._scroll_to_reviews_section(config)
            
            # Attempt to collect reviews regardless of where they appear
            result['reviews'] = self._collect_all_reviews(config)
            
            self.logger.info(f"Collected {len(result['reviews'])} reviews")
            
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
                self.logger.info("Found reviews button, clicking...")
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                    button
                )
                time.sleep(1)
                
                try:
                    button.click()
                    self.logger.info("Clicked reviews button")
                    time.sleep(2)
                    return True
                except Exception as e:
                    self.logger.warning(f"Direct click failed: {e}")
                
                try:
                    self.driver.execute_script("arguments[0].click();", button)
                    self.logger.info("Clicked reviews button via JavaScript")
                    time.sleep(2)
                    return True
                except Exception as e:
                    self.logger.warning(f"JavaScript click failed: {e}")
            
            self.logger.warning(f"Could not find or click reviews button: {selector}")
            return False
        except Exception as e:
            self.logger.error(f"Error clicking reviews button: {e}")
            return False
    
    def _scroll_to_reviews_section(self, config: Dict) -> bool:
        """Ensure reviews section is visible, handling both modal and direct content."""
        if self.interrupted:
            return False
            
        # Only check for modals if modal_selectors is provided in the config
        if 'modal_selectors' in config:
            modal_selectors = config['modal_selectors']

            # Try to find reviews in a modal first
            for selector in modal_selectors:
                modal = self.wait_for_element(selector, timeout=5)
                if modal:
                    self.logger.info(f"Found reviews in modal/popup: {selector}")
                    return True

        # If no modal is found or no modal_selectors provided, 
        # look for reviews directly on the page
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

        # Fallback: scroll to the lower part of the page where reviews are often located
        try:
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.7);")
            time.sleep(1)

            for selector in selectors:
                selector = selector.strip()
                js_check = self.driver.execute_script(f'''
                    var el = document.querySelector("{selector}");
                    if (el) {{
                        el.scrollIntoView({{behavior: 'smooth', block: 'center'}});
                        return true;
                    }}
                    return false;
                ''')
                if js_check:
                    time.sleep(1)
                    return True
        except Exception as e:
            self.logger.warning(f"JS scroll fallback failed: {e}")

        # Return True anyway to continue with the review extraction attempt
        self.logger.info("No dedicated reviews section found, continuing with extraction attempt")
        return True
    
    def _collect_all_reviews(self, config: Dict) -> List[Dict]:
        """Collect all reviews with pagination handling and interruption support."""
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
                self.logger.info(f"Found {len(elements)} reviews with selector: {selector}")
                break
            
        initial_count = len(current_reviews)
        self.logger.info(f"Found {initial_count} initial reviews")
        
        if initial_count == 0:
            self.logger.warning("No reviews found. Trying to wait and check again...")
            time.sleep(3)
            
            try:
                js_count = self.driver.execute_script('''
                    var reviewItems = document.querySelectorAll("div.fPM-yD, div.k9D41m");
                    return reviewItems.length;
                ''')
                
                if js_count > 0:
                    self.logger.info(f"Found {js_count} reviews via JavaScript")
                    
                    for selector in selectors:
                        selector = selector.strip()
                        elements = self.get_elements(selector)
                        if elements:
                            current_reviews = elements
                            break
                        
            except Exception as e:
                self.logger.warning(f"JavaScript review check failed: {e}")
            
            if len(current_reviews) == 0:
                return reviews
        
        for i, review_element in enumerate(current_reviews):
            if self.interrupted or i >= max_reviews:
                break
            review_data = self._extract_review_data(review_element, config['fields'])
            if review_data:
                reviews.append(review_data)
        
        # Check if pagination configuration exists and if type is load_more_button
        if ('pagination' in config and 
            config['pagination'].get('type') == 'load_more_button' and 
            len(reviews) < max_reviews and
            len(current_reviews) > 0 and
            not self.interrupted):
            
            attempts = 0
            max_attempts = 20
            
            while (len(reviews) < max_reviews and 
                   attempts < max_attempts and 
                   not self.interrupted):
                
                prev_len = len(reviews)
                
                # Try to find and click load more button
                load_more_button = self.wait_for_element(config['pagination']['selector'], timeout=5)
                if load_more_button:
                    try:
                        load_more_button.click()
                        self.logger.info("Clicked load more reviews button")
                        time.sleep(config['pagination'].get('scroll_delay', 1.5))
                    except Exception as e:
                        self.logger.warning(f"Failed to click load more button: {e}")
                        break
                else:
                    self.logger.info("No more load more button found")
                    break
                
                # Get updated reviews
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
                
                self.logger.info(f"Now have {len(reviews)} reviews")
                
                if len(reviews) == prev_len:
                    attempts += 1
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
        """Save scraped data to CSV file, handling final_price field."""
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

                # If both price and final_price exist, you might want to rename regular price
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
        """Save scraped data to JSON file, handling final_price field."""
        if output_path is None:
            output_path = self.json_path
            
        try:
            if not self.data:
                self.logger.warning("No data to save")
                return

            # Create a deep copy of the data to avoid modifying the original
            processed_data = []
            for product in self.data:
                product_copy = product.copy()

                # If both price and final_price exist, rename regular price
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

def main():
    """Handle command-line arguments and run the scraper."""
    parser = argparse.ArgumentParser(
        description='Enhanced Web Scraper with URL collection, checkpoints and graceful shutdown'
    )
    
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default='next.json',
        help='Path to configuration file (default: next.json)'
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
        '--urls-only', 
        action='store_true',
        help='Only collect product URLs without scraping details'
    )
    
    parser.add_argument(
        '--details-only', 
        action='store_true',
        help='Only scrape product details from existing URLs file'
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
        '--resume', 
        action='store_true',
        help='Resume from checkpoint (automatically enabled if checkpoint exists)'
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
            urls_only=args.urls_only
        )
        
        if args.debug:
            scraper.get_page_source(scraper.config['homepage_url'], 'homepage.html')
        
        print("Starting scraper... Press Ctrl+C at any time to save data and exit gracefully.")
        
        # Handle different modes
        if args.urls_only:
            print("Mode: Collecting URLs only")
            scraper.collect_all_product_urls()
            print(f"URL collection completed. Found {len(scraper.product_urls)} unique URLs.")
            
        elif args.details_only:
            print("Mode: Scraping product details from existing URLs")
            if not scraper.product_urls:
                print("No URLs found. Please run URL collection first or check the URLs file.")
                return 1
            scraper.scrape_product_details_from_urls()
            print(f"Product details scraping completed. Scraped {len(scraper.data)} products.")
            
        else:
            print("Mode: Full scraping (URLs + Details)")
            scraper.scrape_website()
            print(f"Full scraping completed. Found {len(scraper.product_urls)} URLs and scraped {len(scraper.data)} products.")
        
        # Final save if not interrupted
        if not scraper.interrupted:
            if args.csv:
                scraper.save_to_csv()
            
            if args.json:
                scraper.save_to_json()
            
            # Always save URLs and checkpoint
            if scraper.product_urls:
                scraper._save_urls()
            scraper._save_checkpoint()
                
            print(f"All data saved successfully!")
        else:
            print(f"Scraping was interrupted. Progress saved.")
            print(f"URLs collected: {len(scraper.product_urls)}")
            print(f"Products scraped: {len(scraper.data)}")
            print(f"URLs processed: {len(scraper.processed_urls)}")
        
        return 0
        
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
        if scraper:
            if scraper.data:
                scraper._save_current_data()
            if scraper.product_urls:
                scraper._save_urls()
            scraper._save_checkpoint()
        return 0
        
    except Exception as e:
        logging.error(f"Script failed: {e}", exc_info=True)
        print(f"Error: {e}")
        if scraper:
            if scraper.data:
                print("Saving collected data before exit...")
                scraper._save_current_data()
            if scraper.product_urls:
                scraper._save_urls()
            scraper._save_checkpoint()
        return 1


if __name__ == "__main__":
    exit(main())