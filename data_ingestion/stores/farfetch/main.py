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
    """Main web scraper class with two-phase approach and checkpointing."""
    
    def __init__(self, config_path: str, max_pages_per_category: int = None, max_products: int = None, max_categories: int = None, output_base: str = "scraped_data", auto_save_interval: int = 10):
        """
        Initialize the WebScraper with configuration.
        
        Args:
            config_path: Path to JSON config file with CSS selectors
            max_pages_per_category: Limit pages per category (None for all)
            max_products: Limit number of products to scrape (None for all)
            max_categories: Limit number of categories to scrape (None for all)
            output_base: Base filename for output files
            auto_save_interval: Save data every N products (default: 10)
        """
        self.logger = self._setup_logger()
        self.config = self._load_config(config_path)
        self.driver = self._setup_driver()
        self.data = []
        self.product_urls = []  # Store all product URLs
        self.scraped_urls = set()  # Track scraped URLs for checkpointing
        self.max_pages_per_category = max_pages_per_category
        self.max_products = max_products
        self.max_categories = max_categories
        self.output_base = output_base
        self.auto_save_interval = auto_save_interval
        self.products_scraped_count = 0
        self.interrupted = False
        self.csv_path = f"{output_base}.csv"
        self.json_path = f"{output_base}.json"
        self.urls_checkpoint_path = f"{output_base}_urls_checkpoint.json"
        self.progress_checkpoint_path = f"{output_base}_progress_checkpoint.json"
        
        # Load existing data and checkpoints
        self._load_existing_data()
        self._load_checkpoints()
        
        # Set up signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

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

    def _load_checkpoints(self):
        """Load checkpoint files to resume scraping from where it left off."""
        # Load product URLs checkpoint
        if os.path.exists(self.urls_checkpoint_path):
            try:
                with open(self.urls_checkpoint_path, 'r', encoding='utf-8') as f:
                    checkpoint_data = json.load(f)
                self.product_urls = checkpoint_data.get('product_urls', [])
                self.logger.info(f"Loaded {len(self.product_urls)} product URLs from checkpoint")
            except Exception as e:
                self.logger.warning(f"Could not load URLs checkpoint: {e}")
                self.product_urls = []
        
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
                'saved_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            with open(self.urls_checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(checkpoint_data, f, ensure_ascii=False, indent=2)
            self.logger.info(f"Saved URLs checkpoint with {len(self.product_urls)} URLs")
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
            chrome_options.add_argument("--headless")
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

    def get_homepage_urls(self) -> List[str]:
        """Get all homepage URLs to scrape."""
        homepage_urls = []
        
        # Check if homepage_url is a list or single URL
        if isinstance(self.config.get('homepage_urls'), list):
            homepage_urls = self.config['homepage_urls']
        elif 'homepage_url' in self.config:
            homepage_urls = [self.config['homepage_url']]
            
        # Also support additional URLs if specified
        additional_urls = [
            "https://www.farfetch.com/uk/shopping/women/items.aspx",
            "https://www.farfetch.com/uk/shopping/home/items.aspx", 
            "https://www.farfetch.com/uk/shopping/kids/items.aspx"
        ]
        
        # Add additional URLs if they're not already in the config
        for url in additional_urls:
            if url not in homepage_urls:
                homepage_urls.append(url)
                
        return homepage_urls

    def scrape_website(self) -> List[Dict]:
        """Main scraping workflow with two-phase approach."""
        try:
            # Phase 1: Collect all product URLs if not already done
            if not self.product_urls:
                self.logger.info("="*60)
                self.logger.info("PHASE 1: COLLECTING ALL PRODUCT URLs")
                self.logger.info("="*60)
                self._collect_all_product_urls()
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

    def _collect_all_product_urls(self):
        """Phase 1: Collect all product URLs from all store sections and their categories."""
        homepage_urls = self.get_homepage_urls()
        
        for homepage_url in homepage_urls:
            if self.interrupted:
                break
                
            self.logger.info(f"\n{'='*60}")
            self.logger.info(f"PROCESSING STORE SECTION: {homepage_url}")
            self.logger.info(f"{'='*60}")
            
            # Extract store section name from URL for logging
            section_name = "unknown"
            if "/women/" in homepage_url:
                section_name = "Women"
            elif "/home/" in homepage_url:
                section_name = "Home"
            elif "/kids/" in homepage_url:
                section_name = "Kids"
                
            self.logger.info(f"Processing {section_name} section")
            
            if not self.navigate_to_url(homepage_url):
                self.logger.error(f"Failed to navigate to {section_name} section")
                continue

            # Get categories for this store section
            categories = self.scrape_categories()
            
            if categories:
                self.logger.info(f"Found {len(categories)} categories in {section_name} section")
                
                # Apply category limit per section, not globally
                section_categories = categories
                if self.max_categories is not None:
                    section_categories = categories[:self.max_categories]
                    self.logger.info(f"Limiting to {self.max_categories} categories for {section_name}")
                
                # Process each category in this section
                for i, category in enumerate(section_categories, 1):
                    if self.interrupted:
                        break
                        
                    self.logger.info(f"\n{'-'*40}")
                    self.logger.info(f"{section_name} - Category {i}/{len(section_categories)}: {category['name']}")
                    self.logger.info(f"URL: {category['url']}")
                    self.logger.info(f"{'-'*40}")
                    
                    # Collect URLs from this category
                    category_urls = self.scrape_product_links(category['url'])
                    
                    # Add URLs to the main list, avoiding duplicates
                    new_urls_count = 0
                    for url in category_urls:
                        if url not in self.product_urls:
                            self.product_urls.append(url)
                            new_urls_count += 1
                    
                    self.logger.info(f"Category '{category['name']}': {len(category_urls)} URLs found, {new_urls_count} new URLs added")
                    self.logger.info(f"Total URLs collected so far: {len(self.product_urls)}")
                    
                    # Save checkpoint periodically
                    if len(self.product_urls) % 100 == 0:
                        self._save_urls_checkpoint()
                        
            else:
                # If no categories found, treat the section homepage as a direct product listing
                self.logger.info(f"No categories found in {section_name} section, treating as direct product listing")
                
                direct_urls = self.scrape_product_links(homepage_url)
                
                # Add URLs to the main list, avoiding duplicates
                new_urls_count = 0
                for url in direct_urls:
                    if url not in self.product_urls:
                        self.product_urls.append(url)
                        new_urls_count += 1
                
                self.logger.info(f"{section_name} direct listing: {len(direct_urls)} URLs found, {new_urls_count} new URLs added")
                self.logger.info(f"Total URLs collected so far: {len(self.product_urls)}")
                
                # Save checkpoint
                if len(self.product_urls) % 100 == 0:
                    self._save_urls_checkpoint()
            
            self.logger.info(f"\n{'='*60}")
            self.logger.info(f"COMPLETED {section_name.upper()} SECTION")
            self.logger.info(f"Total URLs collected: {len(self.product_urls)}")
            self.logger.info(f"{'='*60}")

        # Final save after all sections
        self._save_urls_checkpoint()
        self.logger.info(f"\n🎉 URL collection complete from all store sections!")
        self.logger.info(f"📊 Total URLs collected: {len(self.product_urls)}")
        self.logger.info(f"🏪 Sections processed: {len(homepage_urls)}")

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
            
        self.logger.info(f"\n🚀 Starting product details scraping")
        self.logger.info(f"📋 Total URLs to scrape: {len(remaining_urls)}")
        self.logger.info(f"✅ Already scraped: {len(self.scraped_urls)} URLs")
        self.logger.info(f"📦 Products with data: {len(self.data)}")

        for i, product_url in enumerate(remaining_urls, 1):
            if self.interrupted:
                break
                
            if self.max_products is not None and len(self.data) >= self.max_products:
                self.logger.info(f"Reached max products limit: {self.max_products}")
                break

            # Progress logging
            percentage = (i / len(remaining_urls)) * 100
            self.logger.info(f"\n[{i}/{len(remaining_urls)} - {percentage:.1f}%] Scraping: {product_url}")
            
            try:
                product_data = self.scrape_product_details(product_url)
                if product_data and product_data.get('title'):  # Only add if we got meaningful data
                    self.data.append(product_data)
                    self.products_scraped_count += 1
                    self.logger.info(f"✅ Successfully scraped: {product_data.get('title', 'Unknown Title')}")
                else:
                    self.logger.warning(f"⚠️  No meaningful data extracted from: {product_url}")
                
                # Mark URL as scraped regardless of success
                self.scraped_urls.add(product_url)
                
                # Check for auto-save
                self._auto_save_check()
                
            except Exception as e:
                self.logger.error(f"❌ Failed to scrape {product_url}: {e}")
                # Still mark as scraped to avoid retrying
                self.scraped_urls.add(product_url)
            
            # Respectful delay between requests
            time.sleep(self.config.get('delay_between_requests', 1))

        self.logger.info(f"\n🎉 Product details scraping completed!")
        self.logger.info(f"📊 Final statistics:")
        self.logger.info(f"   - Total products scraped: {len(self.data)}")
        self.logger.info(f"   - URLs processed: {len(self.scraped_urls)}")
        self.logger.info(f"   - Success rate: {(len(self.data)/len(self.scraped_urls)*100):.1f}%" if self.scraped_urls else "N/A")

    def scrape_categories(self) -> List[Dict]:
        """Extract all product categories from the menu."""
        try:
            if self.interrupted:
                return []
                
            config = self.config.get('categories', {})
            
            # If no categories config, return empty list
            if not config:
                self.logger.info("No categories configuration found")
                return []
            
            container = self._find_category_container(config)
            
            if not container:
                categories = self._get_categories_directly(config)
            else:
                categories = [
                    {'name': self.get_element_text(el), 
                     'url': self.get_element_attribute(el, 'href')}
                    for el in self.get_elements(config['item_selector'])
                    if self.get_element_attribute(el, 'href')
                ]
            
            # Filter out empty categories and ensure URLs are absolute
            valid_categories = []
            for category in categories:
                if category['name'] and category['url']:
                    # Ensure URL is absolute
                    if not category['url'].startswith('http'):
                        category['url'] = f"https://www.farfetch.com{category['url']}"
                    valid_categories.append(category)
            
            self.logger.info(f"Found {len(valid_categories)} valid categories")
            return valid_categories
            
        except Exception as e:
            self.logger.error(f"Category scraping failed: {e}")
            return []

    def _find_category_container(self, config: Dict) -> Optional[Any]:
        """Locate category container with fallback selectors."""
        if not config.get('container_selector'):
            return None
            
        container = self.wait_for_element(config['container_selector'], timeout=10)
        
        if not container:
            # Try fallback selectors
            fallback_selectors = [
                "div[data-testid='top-categories-container']",
                "[data-testid='top-categories-container']",
                "nav ul li[data-testid='top-category']",
                "nav[data-component='NavBar']",
                "[data-component='NavBar']"
            ]
            
            for selector in fallback_selectors:
                container = self.wait_for_element(selector, timeout=5)
                if container:
                    self.logger.info(f"Found category container with fallback selector: {selector}")
                    break
                    
        return container

    def _get_categories_directly(self, config: Dict) -> List[Dict]:
        """Fallback method to get categories without container."""
        if not config.get('item_selector'):
            return []
            
        elements = self.get_elements(config['item_selector'])
        
        # Try fallback selectors if main selector doesn't work
        if not elements:
            fallback_selectors = [
                "li[data-testid='top-category'] a",
                "[data-component='NavBarItemLink']",
                "nav a[href*='shopping']",
                "a[href*='/shopping/']"
            ]
            
            for selector in fallback_selectors:
                elements = self.get_elements(selector)
                if elements:
                    self.logger.info(f"Found category elements with fallback selector: {selector}")
                    break
        
        categories = []
        for el in elements:
            name = self.get_element_text(el)
            url = self.get_element_attribute(el, 'href')
            
            if name and url:
                categories.append({'name': name, 'url': url})
        
        return categories

    def scrape_product_links(self, category_url: str) -> List[str]:
        """Extract all product links from category pages."""
        links = []
        page_count = 0
        
        if self.interrupted:
            return links
        
        if not self.navigate_to_url(category_url):
            return links

        while True:
            if self.interrupted:
                break
                
            new_links = self._get_links_from_page()
            links.extend(new_links)
            page_count += 1
            
            if self._should_stop_scraping(page_count, links):
                break
                
            next_page = self._handle_pagination()
            if not next_page:
                break
                
        self.logger.info(f"Found {len(links)} products from {page_count} pages")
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
                if self.max_products is not None and len(links) >= self.max_products:
                    break
                    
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
                        product_url = f"https://www.farfetch.com{product_url}"
                    links.append(product_url)
            except Exception as e:
                self.logger.warning(f"Failed to extract link: {e}")
                
        return links

    def _should_stop_scraping(self, page_count: int, links: List[str]) -> bool:
        """Check if we've reached page or product limit."""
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
                # Try clicking the button directly
                try:
                    next_button.click()
                    time.sleep(3)
                    return True
                except Exception as e:
                    self.logger.warning(f"Failed to click next button: {e}")
                    return False
        return False

    def _handle_infinite_scroll(self) -> bool:
        """Scroll to load more items."""
        if self.interrupted:
            return False
            
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(2)
        return True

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
    
        self.logger.info(f"Scraped product: {product_data.get('title', product_url)}")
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
                        else:
                            product_data[field] = None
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

    def debug_page_structure(self, url: str) -> None:
        """Debug method to understand page structure."""
        if not self.navigate_to_url(url):
            return
            
        self.logger.info(f"Debugging page structure for: {url}")
        self.logger.info(f"Page title: {self.driver.title}")
        
        # Check for various navigation elements
        nav_selectors = [
            "[data-component='NavBarListContainer']",
            "[data-component='NavBarItemLink']", 
            "[data-component='NavBar']",
            "nav",
            "[data-testid='productCard']",
            "[data-testid='product']"
        ]
        
        for selector in nav_selectors:
            elements = self.get_elements(selector)
            self.logger.info(f"Selector '{selector}': Found {len(elements)} elements")
            
            if elements and len(elements) <= 10:  # Log details for small numbers
                for i, el in enumerate(elements[:5]):
                    text = self.get_element_text(el)[:50]
                    href = self.get_element_attribute(el, 'href')
                    self.logger.info(f"  Element {i+1}: Text='{text}', Href='{href}'")

    def print_progress_report(self) -> None:
        """Print a detailed progress report."""
        print("\n" + "="*60)
        print("🚀 FARFETCH SCRAPING PROGRESS REPORT")
        print("="*60)
        
        # Store sections analysis
        women_urls = [url for url in self.product_urls if '/women/' in url]
        home_urls = [url for url in self.product_urls if '/home/' in url]
        kids_urls = [url for url in self.product_urls if '/kids/' in url]
        other_urls = [url for url in self.product_urls if not any(section in url for section in ['/women/', '/home/', '/kids/'])]
        
        print(f"📊 URLs by Store Section:")
        print(f"   👗 Women: {len(women_urls)} URLs")
        print(f"   🏠 Home: {len(home_urls)} URLs") 
        print(f"   👶 Kids: {len(kids_urls)} URLs")
        if other_urls:
            print(f"   ❓ Other: {len(other_urls)} URLs")
        print(f"   📋 Total URLs collected: {len(self.product_urls)}")
        
        print(f"\n🎯 Scraping Progress:")
        print(f"   ✅ URLs scraped: {len(self.scraped_urls)}")
        print(f"   📦 Products with data: {len(self.data)}")
        print(f"   ⏳ Remaining URLs: {len(self.product_urls) - len(self.scraped_urls)}")
        
        if self.product_urls:
            progress_percentage = (len(self.scraped_urls) / len(self.product_urls)) * 100
            print(f"   📈 Progress: {progress_percentage:.1f}%")
            
        if self.scraped_urls:
            success_rate = (len(self.data) / len(self.scraped_urls)) * 100
            print(f"   🎪 Success Rate: {success_rate:.1f}%")
        
        print("="*60 + "\n")


def main():
    """Handle command-line arguments and run the scraper."""
    parser = argparse.ArgumentParser(
        description='Enhanced Web Scraper with two-phase approach and checkpointing'
    )
    
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default='farfetch.json',
        help='Path to configuration file (default: farfetch.json)'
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
        help='Maximum number of products to scrape per category (default: all)'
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
        '--debug-structure', 
        action='store_true',
        help='Debug page structure for all homepage URLs'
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
            auto_save_interval=args.auto_save
        )
        
        if args.progress:
            scraper.print_progress_report()
            return 0
            
        if args.debug_structure:
            homepage_urls = scraper.get_homepage_urls()
            for url in homepage_urls:
                scraper.debug_page_structure(url)
            return 0
        
        if args.debug:
            homepage_urls = scraper.get_homepage_urls()
            for i, url in enumerate(homepage_urls):
                scraper.get_page_source(url, f'homepage_{i}.html')
        
        print("Starting scraper... Press Ctrl+C at any time to save data and exit gracefully.")
        
        if args.urls_only:
            print("URL collection mode: Only collecting product URLs")
            if not scraper.product_urls:
                scraper._collect_all_product_urls()
                scraper._save_urls_checkpoint()
            print(f"URL collection completed. Found {len(scraper.product_urls)} URLs.")
            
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