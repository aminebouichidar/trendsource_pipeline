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


class DirectPageScraper:
    """Direct page navigation scraper that accesses each page by URL."""
    
    def __init__(self, config_path: str, max_products: int = None, output_base: str = "scraped_data", auto_save_interval: int = 10, start_page: int = 1, end_page: int = 107):
        """
        Initialize the DirectPageScraper with configuration.
        
        Args:
            config_path: Path to JSON config file with CSS selectors
            max_products: Limit number of products to scrape (None for all)
            output_base: Base filename for output files
            auto_save_interval: Save data every N products (default: 10)
            start_page: Page number to start from (default: 1)
            end_page: Page number to end at (default: 107)
        """
        self.logger = self._setup_logger()
        self.config = self._load_config(config_path)
        self.driver = self._setup_driver()
        self.data = []
        self.product_urls = []  # Store all product URLs
        self.scraped_urls = set()  # Track scraped URLs for checkpointing
        self.scraped_pages = set()  # Track which pages have been scraped for URLs
        self.max_products = max_products
        self.output_base = output_base
        self.auto_save_interval = auto_save_interval
        self.products_scraped_count = 0
        self.interrupted = False
        self.start_page = start_page
        self.end_page = end_page
        self.csv_path = f"{output_base}.csv"
        self.json_path = f"{output_base}.json"
        self.urls_checkpoint_path = f"{output_base}_urls_checkpoint.json"
        self.progress_checkpoint_path = f"{output_base}_progress_checkpoint.json"
        
        # Additional attributes for tracking progress
        self.max_page_seen = 0
        self.page_numbers_seen = set()
        
        # Load existing data and checkpoints
        self._load_existing_data()
        self._load_checkpoints()
        
        # Set up signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _load_existing_data(self):
        """Load existing data from files if they exist to continue scraping."""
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

    def _load_checkpoints(self):
        """Load checkpoint files to resume scraping from where it left off."""
        # Load product URLs checkpoint
        if os.path.exists(self.urls_checkpoint_path):
            try:
                with open(self.urls_checkpoint_path, 'r', encoding='utf-8') as f:
                    checkpoint_data = json.load(f)
                self.product_urls = checkpoint_data.get('product_urls', [])
                self.scraped_pages = set(checkpoint_data.get('scraped_pages', []))
                self.logger.info(f"Loaded {len(self.product_urls)} product URLs from checkpoint")
                self.logger.info(f"Already scraped pages: {sorted(list(self.scraped_pages))}")
            except Exception as e:
                self.logger.warning(f"Could not load URLs checkpoint: {e}")
                self.product_urls = []
                self.scraped_pages = set()
        
        # Load progress checkpoint
        if os.path.exists(self.progress_checkpoint_path):
            try:
                with open(self.progress_checkpoint_path, 'r', encoding='utf-8') as f:
                    progress_data = json.load(f)
                self.scraped_urls = set(progress_data.get('scraped_urls', []))
                self.logger.info(f"Loaded progress checkpoint with {len(self.scraped_urls)} scraped URLs")
            except Exception as e:
                self.logger.warning(f"Could not load progress checkpoint: {e}")
                self.scraped_urls = set()
        
        # If we have existing data, add those URLs to scraped_urls
        for product in self.data:
            if 'url' in product:
                self.scraped_urls.add(product['url'])

    def _save_urls_checkpoint(self):
        """Save the collected product URLs checkpoint."""
        try:
            checkpoint_data = {
                'product_urls': self.product_urls,
                'total_urls': len(self.product_urls),
                'scraped_pages': list(self.scraped_pages),
                'total_pages_scraped': len(self.scraped_pages),
                'saved_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            with open(self.urls_checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(checkpoint_data, f, ensure_ascii=False, indent=2)
            self.logger.info(f"Saved URLs checkpoint: {len(self.product_urls)} URLs from {len(self.scraped_pages)} pages")
        except Exception as e:
            self.logger.error(f"Failed to save URLs checkpoint: {e}")

    def _save_progress_checkpoint(self):
        """Save the scraping progress checkpoint."""
        try:
            progress_data = {
                'scraped_urls': list(self.scraped_urls),
                'total_scraped': len(self.scraped_urls),
                'total_products': len(self.data),
                'saved_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            with open(self.progress_checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(progress_data, f, ensure_ascii=False, indent=2)
            self.logger.info(f"Saved progress checkpoint: {len(self.scraped_urls)} URLs scraped")
        except Exception as e:
            self.logger.error(f"Failed to save progress checkpoint: {e}")

    def _signal_handler(self, signum, frame):
        """Handle interrupt signals (Ctrl+C) gracefully."""
        self.logger.info(f"\nReceived signal {signum}. Saving data and shutting down gracefully...")
        self.interrupted = True
        self._save_current_data()
        self._save_checkpoints()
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

    def _save_checkpoints(self):
        """Save all checkpoint files."""
        self._save_urls_checkpoint()
        self._save_progress_checkpoint()

    def _auto_save_check(self):
        """Check if we should auto-save based on interval."""
        if (self.auto_save_interval > 0 and 
            self.products_scraped_count > 0 and 
            self.products_scraped_count % self.auto_save_interval == 0):
            
            self.save_to_csv(self.csv_path)
            self.save_to_json(self.json_path)
            self._save_progress_checkpoint()
            self.logger.info(f"Auto-saved {len(self.data)} products and progress checkpoint")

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
        logger = logging.getLogger('made_direct_scraper')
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
                time.sleep(3)
                self.driver.execute_script("return document.readyState")
                self.logger.debug(f"Navigated to {url}")
                return True
                
            except Exception as e:
                self.logger.warning(
                    f"Attempt {retry + 1}/{max_retries} failed for {url}: {e}"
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

    def _construct_page_url(self, page_number: int) -> str:
        """Construct URL for a specific page number."""
        base_url = self.config.get('shop_url', 'https://www.made.com/shop')
        if page_number == 1:
            return base_url
        else:
            return f"{base_url}?p={page_number}"

    def _detect_page_availability(self, page_number: int) -> bool:
        """Check if a page number exists by trying to access it."""
        url = self._construct_page_url(page_number)
        
        if not self.navigate_to_url(url):
            return False
        
        # Wait for page to load
        time.sleep(3)
        
        # Check if products are present
        products = self.get_elements(self.config['product_list']['item_selector'])
        if len(products) == 0:
            self.logger.warning(f"Page {page_number} has no products")
            return False
        
        # Check for "no results" or error messages
        no_results_selectors = [
            '.no-results',
            '.no-products',
            '[data-testid="no-results"]',
            '.empty-results',
            '.error-message'
        ]
        
        for selector in no_results_selectors:
            if self.get_elements(selector):
                self.logger.warning(f"Page {page_number} shows no results message")
                return False
        
        return True

    def scrape_website(self) -> List[Dict]:
        """Main scraping workflow with direct page navigation."""
        try:
            # Phase 1: Collect all product URLs if not already done
            if not self.product_urls or len(self.scraped_pages) < (self.end_page - self.start_page + 1):
                self.logger.info("="*60)
                self.logger.info("PHASE 1: COLLECTING ALL PRODUCT URLs BY DIRECT PAGE ACCESS")
                self.logger.info("="*60)
                self._collect_all_product_urls_by_pages()
                self._save_urls_checkpoint()
            else:
                self.logger.info(f"Resuming from checkpoint with {len(self.product_urls)} URLs")

            # Phase 2: Scrape product details
            self.logger.info("="*60)
            self.logger.info("PHASE 2: SCRAPING PRODUCT DETAILS")
            self.logger.info("="*60)
            self._scrape_product_details_from_urls()

            self.logger.info(f"Scraping complete. Products: {len(self.data)}")
            return self.data
            
        except Exception as e:
            self.logger.error(f"Scraping failed: {e}")
            return self.data
        finally:
            self._cleanup()

    def _collect_all_product_urls_by_pages(self):
        """Phase 1: Collect all product URLs by accessing each page directly."""
        
        # Determine which pages to scrape
        pages_to_scrape = []
        for page_num in range(self.start_page, self.end_page + 1):
            if page_num not in self.scraped_pages:
                pages_to_scrape.append(page_num)
        
        if not pages_to_scrape:
            self.logger.info("All pages have been scraped already")
            return
        
        self.logger.info(f"Will scrape pages: {pages_to_scrape[0]} to {pages_to_scrape[-1]} ({len(pages_to_scrape)} pages)")
        
        for page_num in pages_to_scrape:
            if self.interrupted:
                break
            
            self.logger.info(f"📄 Scraping page {page_num}/{self.end_page}...")
            
            # Check if page exists first
            if not self._detect_page_availability(page_num):
                self.logger.warning(f"Page {page_num} appears to be empty or doesn't exist. Stopping page collection.")
                self.end_page = page_num - 1  # Update end page to actual last page
                break
            
            # Get URLs from this page
            page_urls = self._get_links_from_current_page()
            
            # Add new URLs to the main list
            new_urls_added = 0
            for url in page_urls:
                if url not in self.product_urls:
                    self.product_urls.append(url)
                    new_urls_added += 1
            
            # Mark this page as scraped
            self.scraped_pages.add(page_num)
            
            # Update progress tracking
            self.max_page_seen = max(self.max_page_seen, page_num)
            self.page_numbers_seen.add(page_num)
            
            self.logger.info(f"  ✅ Page {page_num}: Found {len(page_urls)} products, {new_urls_added} new URLs")
            self.logger.info(f"  📊 Total URLs collected so far: {len(self.product_urls)}")
            
            # Save checkpoint every 10 pages
            if page_num % 10 == 0:
                self._save_urls_checkpoint()
            
            # Check if we've reached the user's limit
            if self.max_products is not None and len(self.product_urls) >= self.max_products:
                self.logger.info(f"Reached max products limit: {self.max_products}")
                break
            
            # Small delay between pages to be respectful
            time.sleep(self.config.get('delay_between_requests', 2))
        
        self.logger.info(f"📊 URL collection complete!")
        self.logger.info(f"  📄 Pages scraped: {sorted(list(self.scraped_pages))}")
        self.logger.info(f"  🔗 Total URLs collected: {len(self.product_urls)}")

    def _get_links_from_current_page(self) -> List[str]:
        """Extract product links from the current page."""
        config = self.config['product_list']
        links = []
        
        if self.interrupted:
            return links
        
        # Wait for products to load
        if not self.wait_for_element(config['item_selector']):
            self.logger.warning("No products found on current page")
            return links
        
        product_elements = self.get_elements(config['item_selector'])
        
        for el in product_elements:
            if self.interrupted:
                break
                
            try:
                if 'link_selector' in config and config['link_selector']:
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
                        base_url = self.config.get('homepage_url', 'https://www.made.com')
                        product_url = f"{base_url.rstrip('/')}{product_url}"
                    links.append(product_url)
            except Exception as e:
                self.logger.debug(f"Failed to extract link: {e}")
                continue
                
        return links

    def _scrape_product_details_from_urls(self):
        """Phase 2: Scrape product details from collected URLs."""
        if not self.product_urls:
            self.logger.warning("No product URLs to scrape")
            return

        # Filter out URLs that have already been scraped
        remaining_urls = [url for url in self.product_urls if url not in self.scraped_urls]
        
        if not remaining_urls:
            self.logger.info("All URLs have been scraped already")
            return
            
        self.logger.info(f"Scraping details for {len(remaining_urls)} remaining URLs")
        self.logger.info(f"Already scraped: {len(self.scraped_urls)} URLs")

        for i, product_url in enumerate(remaining_urls, 1):
            if self.interrupted:
                break
                
            if self.max_products is not None and len(self.data) >= self.max_products:
                self.logger.info(f"Reached max products: {self.max_products}")
                break

            self.logger.info(f"🔍 Scraping product {i}/{len(remaining_urls)}: {product_url}")
            
            try:
                product_data = self.scrape_product_details(product_url)
                if product_data and product_data.get('title'):  # Only add if we got meaningful data
                    self.data.append(product_data)
                    self.products_scraped_count += 1
                    self.logger.info(f"  ✅ Scraped: {product_data.get('title', 'Unknown')}")
                else:
                    self.logger.warning(f"  ❌ No data extracted from {product_url}")
                
                # Mark URL as scraped regardless of success
                self.scraped_urls.add(product_url)
                
                # Check for auto-save
                self._auto_save_check()
                
            except Exception as e:
                self.logger.error(f"Failed to scrape {product_url}: {e}")
                # Still mark as scraped to avoid retrying
                self.scraped_urls.add(product_url)
            
            time.sleep(self.config.get('delay_between_requests', 1))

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
    
        self._get_basic_product_info_with_fallbacks(product_data)
        return product_data

    def _get_basic_product_info_with_fallbacks(self, product_data: Dict) -> None:
        """Extract basic product fields with fallbacks for missing elements."""
        if self.interrupted:
            return
            
        for field, selector in self.config['product_details'].items():
            element = self.wait_for_element(selector)

            if element:
                product_data[field] = self.get_element_text(element)
                self.logger.debug(f"Scraped {field}: {product_data[field]}")
            else:
                if field in ['title', 'final_price']:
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

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=4)
            self.logger.info(f"Data saved to {output_path}")

        except Exception as e:
            self.logger.error(f"JSON save failed: {e}")

    
    def print_progress_report(self) -> None:
        """Print a detailed progress report."""
        print("\n" + "="*60)
        print("SCRAPING PROGRESS REPORT")
        print("="*60)
        print(f"Total URLs collected: {len(self.product_urls)}")
        print(f"URLs already scraped: {len(self.scraped_urls)}")
        print(f"Remaining URLs: {len(self.product_urls) - len(self.scraped_urls)}")
        print(f"Products with data: {len(self.data)}")
        print(f"Maximum page reached: {self.max_page_seen}")
        
        if self.page_numbers_seen:
            pages_list = sorted(list(self.page_numbers_seen))
            print(f"Pages traversed: {pages_list[:5]}...{pages_list[-5:] if len(pages_list) > 10 else pages_list}")
        
        if self.product_urls:
            progress_percentage = (len(self.scraped_urls) / len(self.product_urls)) * 100
            print(f"Progress: {progress_percentage:.1f}%")
        
        if self.max_page_seen < 100:
            print(f"⚠ WARNING: Only reached page {self.max_page_seen} - may have stopped too early!")
        elif self.max_page_seen >= 106:
            print(f"🎉 SUCCESS: Reached page {self.max_page_seen} - likely complete!")
        
        print("="*60 + "\n")

    def get_page_source(self, url: str, output_path: str = 'page_source.html') -> None:
        """Save the page source for debugging purposes."""
        try:
            if not self.navigate_to_url(url):
                self.logger.error(f"Failed to navigate to {url} for page source")
                return
            
            page_source = self.driver.page_source
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(page_source)
            self.logger.info(f"Page source saved to {output_path}")
        except Exception as e:
            self.logger.error(f"Failed to save page source: {e}")

    def _collect_product_urls_from_shop_page(self):
        """Legacy method name - redirects to the new method."""
        self._collect_all_product_urls_by_pages()


def main():
    """Handle command-line arguments and run the scraper."""
    parser = argparse.ArgumentParser(
        description='Persistent Infinite Scroll Scraper for Made.com - Reaches Page 106+'
    )
    
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default='made.json',
        help='Path to configuration file (default: made.json)'
    )
    
    parser.add_argument(
        '-n', '--max-products', 
        type=int, 
        default=None,
        help='Maximum number of products to scrape (default: all)'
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
        '--urls-only', 
        action='store_true',
        help='Only collect URLs, skip product detail scraping'
    )
    
    parser.add_argument(
        '--details-only', 
        action='store_true',
        help='Only scrape product details from existing URLs checkpoint'
    )
    
    parser.add_argument(
        '--progress', 
        action='store_true',
        help='Show progress report and exit'
    )
    
    parser.add_argument(
        '--force-continue-scroll',
        action='store_true',
        help='Force continue URL collection even if checkpoint exists'
    )
    
    args = parser.parse_args()
    
    if not args.csv and not args.json:
        args.csv = True
        args.json = True
    
    scraper = None
    try:
        scraper = DirectPageScraper(
            args.config, 
            max_products=args.max_products,
            output_base=args.output,
            auto_save_interval=args.auto_save
        )
        
        if args.progress:
            scraper.print_progress_report()
            return 0
        
        if args.debug:
            shop_url = scraper.config.get('shop_url', 'https://www.made.com/shop')
            scraper.get_page_source(shop_url, 'shop_page_source.html')
        
        print("Starting PERSISTENT Made.com scraper - designed to reach page 106+")
        print("This version uses ultra-conservative end-detection and page tracking.")
        print("Press Ctrl+C at any time to save data and exit gracefully.")
        
        if args.urls_only:
            print("URL collection mode: Only collecting product URLs")
            if not scraper.product_urls or args.force_continue_scroll:
                if args.force_continue_scroll:
                    print("Forcing continuation of URL collection...")
                scraper._collect_product_urls_from_shop_page()
                scraper._save_urls_checkpoint()
            print(f"URL collection completed. Found {len(scraper.product_urls)} URLs.")
            print(f"Maximum page reached: {scraper.max_page_seen}")
            
        elif args.details_only:
            print("Details-only mode: Scraping product details from existing URLs")
            if scraper.product_urls:
                scraper._scrape_product_details_from_urls()
            else:
                print("No URLs found in checkpoint. Run without --details-only first.")
                return 1
                
        else:
            # Normal full scraping
            scraper.scrape_website()
        
        # Final save if not interrupted
        if not scraper.interrupted:
            if args.csv:
                scraper.save_to_csv()
            
            if args.json:
                scraper.save_to_json()
                
            scraper.print_progress_report()
            print(f"Scraping completed successfully. Found {len(scraper.data)} products.")
        else:
            print(f"Scraping was interrupted. Total products collected: {len(scraper.data)}")
        
        return 0
        
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
        if scraper and scraper.data:
            scraper._save_current_data()
            scraper._save_checkpoints()
        return 0
        
    except Exception as e:
        logging.error(f"Script failed: {e}", exc_info=True)
        print(f"Error: {e}")
        if scraper and scraper.data:
            print("Saving collected data before exit...")
            scraper._save_current_data()
            scraper._save_checkpoints()
        return 1


if __name__ == "__main__":
    exit(main())