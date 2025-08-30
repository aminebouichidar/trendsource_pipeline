import json
import os
import time
import logging
import re
import argparse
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
    """Main web scraper class for Zalando product data extraction with proxy support."""
    
    def __init__(self, config_path: str, max_pages_per_category: int = None, max_products: int = None, max_categories: int = None, proxy_config: Dict = None):
        """
        Initialize the WebScraper with configuration.
        
        Args:
            config_path: Path to JSON config file with CSS selectors
            max_pages_per_category: Limit pages per category (None for all)
            max_products: Limit number of products to scrape (None for all)
            max_categories: Limit number of categories to scrape (None for all)
            proxy_config: Dict with proxy settings {'host': '', 'port': '', 'username': '', 'password': ''}
        """
        self.logger = self._setup_logger()
        self.config = self._load_config(config_path)
        
        # Default proxy configuration - using your provided credentials
        if proxy_config is None:
            proxy_config = {
                'host': 'geo.iproyal.com',
                'port': '12321',
                'username': 'zIcheVvYu6FdvRof',
                'password': 'Test123_'
            }
        
        self.proxy_config = proxy_config
        self.driver = self._setup_driver()
        self.data = []
        self.max_pages_per_category = max_pages_per_category
        self.max_products = max_products
        self.max_categories = max_categories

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

    def _setup_proxy_extension(self) -> str:
        """Create a Chrome extension for authenticated proxy support."""
        if not self.proxy_config:
            return None
            
        proxy_host = self.proxy_config.get('host')
        proxy_port = self.proxy_config.get('port')
        proxy_username = self.proxy_config.get('username')
        proxy_password = self.proxy_config.get('password')
        
        if not all([proxy_host, proxy_port, proxy_username, proxy_password]):
            self.logger.warning("Incomplete proxy configuration")
            return None
        
        # Create manifest.json for the proxy extension
        manifest_json = """
        {
            "version": "1.0.0",
            "manifest_version": 2,
            "name": "Chrome Proxy",
            "permissions": [
                "proxy",
                "tabs",
                "unlimitedStorage",
                "storage",
                "<all_urls>",
                "webRequest",
                "webRequestBlocking"
            ],
            "background": {
                "scripts": ["background.js"]
            },
            "minimum_chrome_version":"22.0.0"
        }
        """
        
        # Create background.js for the proxy extension
        background_js = f"""
        var config = {{
            mode: "fixed_servers",
            rules: {{
                singleProxy: {{
                    scheme: "http",
                    host: "{proxy_host}",
                    port: parseInt({proxy_port})
                }},
                bypassList: ["localhost"]
            }}
        }};

        chrome.proxy.settings.set({{value: config, scope: "regular"}}, function() {{}});

        function callbackFn(details) {{
            return {{
                authCredentials: {{
                    username: "{proxy_username}",
                    password: "{proxy_password}"
                }}
            }};
        }}

        chrome.webRequest.onAuthRequired.addListener(
            callbackFn,
            {{urls: ["<all_urls>"]}},
            ['blocking']
        );
        """
        
        # Create extension directory
        plugin_dir = os.path.join(os.getcwd(), "proxy_auth_plugin")
        os.makedirs(plugin_dir, exist_ok=True)
        
        # Write extension files
        with open(os.path.join(plugin_dir, "manifest.json"), "w") as f:
            f.write(manifest_json)
        
        with open(os.path.join(plugin_dir, "background.js"), "w") as f:
            f.write(background_js)
        
        self.logger.info(f"Proxy extension created at {plugin_dir}")
        return plugin_dir

    def _setup_driver(self) -> webdriver.Chrome:
        """Configure and initialize Chrome WebDriver with proxy support."""
        try:
            chrome_options = Options()
            
            # Setup proxy if configured
            proxy_extension_path = None
            if self.proxy_config:
                self.logger.info(f"Setting up proxy configuration: {self.proxy_config['host']}:{self.proxy_config['port']}")
                proxy_extension_path = self._setup_proxy_extension()
                
                if proxy_extension_path:
                    chrome_options.add_argument(f"--load-extension={proxy_extension_path}")
                    chrome_options.add_argument("--disable-extensions-except=" + proxy_extension_path)
                    self.logger.info(f"Proxy extension loaded: {proxy_extension_path}")
                else:
                    # Fallback to simple proxy without authentication
                    proxy_host = self.proxy_config.get('host')
                    proxy_port = self.proxy_config.get('port')
                    if proxy_host and proxy_port:
                        chrome_options.add_argument(f'--proxy-server=http://{proxy_host}:{proxy_port}')
                        self.logger.info(f"Simple proxy configured: {proxy_host}:{proxy_port}")
            
            # Keep headless mode but add window size for better compatibility
            
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--disable-http2")
            chrome_options.add_argument("--disable-quic")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option("useAutomationExtension", False)
            
            # Additional proxy-friendly options
            chrome_options.add_argument("--disable-web-security")
            chrome_options.add_argument("--allow-running-insecure-content")
            chrome_options.add_argument("--disable-features=VizDisplayCompositor")
            chrome_options.add_argument("--ignore-certificate-errors")
            chrome_options.add_argument("--ignore-ssl-errors")
            chrome_options.add_argument("--ignore-certificate-errors-spki-list")
            
            # Randomize user agent
            user_agents = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ]
            import random
            user_agent = random.choice(user_agents)
            chrome_options.add_argument(f"user-agent={user_agent}")
            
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
            
            if not executable_path:
                raise FileNotFoundError("ChromeDriver executable not found")
            
            os.chmod(executable_path, 0o755)
            service = Service(executable_path)
            
            driver = webdriver.Chrome(service=service, options=chrome_options)
            driver.set_page_load_timeout(180)
            driver.set_script_timeout(180)
            
            # Test proxy connection if configured
            if self.proxy_config:
                self._test_proxy_connection(driver)
            
            self.logger.info("WebDriver initialized successfully")
            return driver
            
        except Exception as e:
            self.logger.error(f"Driver setup failed: {e}")
            raise

    def _test_proxy_connection(self, driver):
        """Test if proxy is working by checking IP address."""
        try:
            self.logger.info("Testing proxy connection...")
            driver.get("https://httpbin.org/ip")
            time.sleep(3)
            
            # Get the response body
            body = driver.find_element(By.TAG_NAME, "body").text
            self.logger.info(f"Current IP response: {body}")
            
            # Try to parse IP from response
            import json
            try:
                ip_data = json.loads(body)
                current_ip = ip_data.get('origin', 'Unknown')
                self.logger.info(f"Current IP address: {current_ip}")
            except:
                self.logger.info("Could not parse IP response, but connection seems to work")
                
        except Exception as e:
            self.logger.warning(f"Proxy test failed: {e}")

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
        """Navigate to URL with retry logic and proxy handling."""
        for retry in range(max_retries):
            try:
                self.driver.get(url)
                
                # Add random delay to appear more human-like
                import random
                delay = random.uniform(3, 7)
                time.sleep(delay)
                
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
                
                # Longer delay between retries when using proxy
                retry_delay = 10 if self.proxy_config else 5
                time.sleep(retry_delay)
        return False

    def wait_for_element(self, selector: str, by: By = By.CSS_SELECTOR, timeout: int = 15) -> Optional[Any]:
        """Wait for an element to be present in DOM."""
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

    def scrape_website(self) -> List[Dict]:
        """Main scraping workflow."""
        try:
            if not self.navigate_to_url(self.config['homepage_url']):
                return []

            categories = self.scrape_categories() 
            
            if self.max_categories is not None:
                categories = categories[:self.max_categories]
                self.logger.info(f"Limiting to {self.max_categories} categories")
            
            for category in categories:
                self._process_category(category)

            self.logger.info(f"Scraping complete. Products: {len(self.data)}")
            return self.data
            
        except Exception as e:
            self.logger.error(f"Scraping failed: {e}")
            return self.data
        finally:
            self.driver.quit()
            # Clean up proxy extension directory
            if self.proxy_config:
                self._cleanup_proxy_extension()

    def _cleanup_proxy_extension(self):
        """Clean up the proxy extension directory."""
        try:
            plugin_dir = os.path.join(os.getcwd(), "proxy_auth_plugin")
            if os.path.exists(plugin_dir):
                import shutil
                shutil.rmtree(plugin_dir)
                self.logger.info("Cleaned up proxy extension")
        except Exception as e:
            self.logger.warning(f"Failed to clean up proxy extension: {e}")

    def scrape_categories(self) -> List[Dict]:
        """Extract all product categories from the menu, handling dropdowns if configured."""
        try:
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

    def _process_category(self, category: Dict):
        """Process a category and its subcategories with enhanced logging."""
        self.logger.info(f"\n{'='*50}")
        self.logger.info(f"START PROCESSING CATEGORY: {category['name']}")
        self.logger.info(f"URL: {category['url']}")
        self.logger.info(f"{'='*50}")

        # Check if subcategories are enabled
        subconfig = self.config.get('subcategories', {})
        self.logger.debug(f"Subcategory config: {json.dumps(subconfig, indent=2)}")

        if subconfig.get('enabled', False):
            self.logger.info("Subcategories enabled - attempting to scrape...")
            
            # Check if we should visit the category page or scrape subcategories directly
            should_visit_category = self.config['categories'].get('visit', True)
            self.logger.info(f"Visit category page before scraping subcategories: {should_visit_category}")
            
            # Get subcategories
            if should_visit_category:
                # Navigate to category page first
                self.logger.info(f"Navigating to category page: {category['url']}")
                subcategories = self.scrape_subcategories(category['url'])
            else:
                # Get subcategories directly from current page (homepage or sitemap)
                self.logger.info("Getting subcategories directly from current page")
                subcategories = self.scrape_subcategories_from_current_page(category)

            skip_main = subconfig.get('skip_main_category', False)
            self.logger.info(f"Found {len(subcategories)} subcategories. Skip main category: {skip_main}")

            # If no subcategories found or we should not skip the main category
            if not subcategories or not skip_main:
                self.logger.info(f"Processing main category: {category['name']}")
                product_links = self.scrape_product_links(category['url'])
                self._process_product_links(product_links, category['name'])
            else:
                self.logger.info("Skipping main category as configured")

            # Process each subcategory
            for subcategory in subcategories:
                self.logger.info(f"\n{'~'*50}")
                self.logger.info(f"Processing subcategory: {subcategory['name']}")
                self.logger.info(f"URL: {subcategory['url']}")
                self.logger.info(f"{'~'*50}")

                product_links = self.scrape_product_links(subcategory['url'])
                self._process_product_links(
                    product_links, 
                    category['name'], 
                    subcategory['name']
                )
        else:
            self.logger.info("Subcategories disabled - processing only main category")
            product_links = self.scrape_product_links(category['url'])
            self._process_product_links(product_links, category['name'])

        self.logger.info(f"\n{'='*50}")
        self.logger.info(f"FINISHED PROCESSING CATEGORY: {category['name']}")
        self.logger.info(f"Total products so far: {len(self.data)}")
        self.logger.info(f"{'='*50}\n")

    def scrape_subcategories_from_current_page(self, category: Dict) -> List[Dict]:
        """Extract subcategories directly from the current page without navigating to category URL."""
        subcategories = []
        self.logger.info(f"Attempting to scrape subcategories for '{category['name']}' from current page")
        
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
                        'url': url if url.startswith('http') else f"https://www.zalando.co.uk{url}"
                    }
                    subcategories.append(subcategory)
                    self.logger.info(f"Added subcategory: {subcategory['name']} ({subcategory['url']})")
                    
        except Exception as e:
            self.logger.error(f"Error scraping subcategories from current page: {str(e)}")
            
        return subcategories

    def _process_product_links(self, product_links: List[str], category_name: str, subcategory_name: str = None):
        """Process a list of product links with category information."""
        for product_url in product_links:
            if self.max_products is not None and len(self.data) >= self.max_products:
                self.logger.info(f"Reached max products: {self.max_products}")
                break

            product_data = self.scrape_product_details(product_url)
            product_data['category'] = category_name

            if subcategory_name:
                product_data['subcategory'] = subcategory_name

            self.data.append(product_data)
            
            # Add random delay between requests when using proxy
            if self.proxy_config:
                import random
                delay = random.uniform(2, 5)
                time.sleep(delay)
            else:
                time.sleep(self.config.get('delay_between_requests', 1))

    def scrape_subcategories(self, category_url: str, current_depth: int = 1) -> List[Dict]:
        """Extract subcategories from a category page with enhanced logging."""
        subcategories = []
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
            self.logger.debug("Taking screenshot for debugging...")
            try:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                screenshot_path = f"debug_subcategory_{timestamp}.png"
                self.driver.save_screenshot(screenshot_path)
                self.logger.info(f"Screenshot saved to {screenshot_path}")
            except Exception as e:
                self.logger.warning(f"Failed to take screenshot: {e}")

        for i, element in enumerate(subcategory_elements):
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
                    name = self.get_element_text(element.find_element(By.XPATH, ".//*[text()]"))
                    self.logger.debug(f"Found name in child element: '{name}'")

                if name and url:
                    subcategory = {
                        'name': name.strip(),
                        'url': url if url.startswith('http') else f"https://www.zalando.co.uk{url}"
                    }
                    subcategories.append(subcategory)
                    self.logger.info(f"Added subcategory: {subcategory['name']} ({subcategory['url']})")

                    # Recursively get nested subcategories if needed
                    if current_depth < max_depth:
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
                self.logger.debug(f"Element outer HTML: {element.get_attribute('outerHTML')}")

        self.logger.info(f"Found {len(subcategories)} subcategories at depth {current_depth}")
        return subcategories
    
    def scrape_product_links(self, category_url: str) -> List[str]:
        """Extract all product links from category pages."""
        links = []
        page_count = 0
        
        if not self.navigate_to_url(category_url):
            return links

        while True:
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
        
        product_elements = self.get_elements(config['item_selector'])
        
        for el in product_elements:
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
                    links.append(product_url)
            except Exception as e:
                self.logger.warning(f"Failed to extract link: {e}")
                
        return links[:self.max_products] if self.max_products is not None else links

    def _should_stop_scraping(self, page_count: int, links: List[str]) -> bool:
        """Check if we've reached page or product limit."""
        if (self.max_pages_per_category is not None and 
            page_count >= self.max_pages_per_category):
            self.logger.info(f"Reached max pages: {self.max_pages_per_category}")
            return True
            
        if (self.max_products is not None and 
            len(links) >= self.max_products):
            self.logger.info(f"Reached max products: {self.max_products}")
            return True
            
        return False

    def _handle_pagination(self) -> bool:
        """Handle pagination (next page or infinite scroll)."""
        pagination = self.config['pagination']
        
        if pagination['type'] == 'next_button':
            return self._go_to_next_page(pagination)
        elif pagination['type'] == 'infinite_scroll':
            return self._handle_infinite_scroll()
        return False

    def _go_to_next_page(self, config: Dict) -> bool:
        """Navigate to next page if available."""
        next_button = self.wait_for_element(config['selector'])
        if next_button and next_button.is_enabled():
            next_url = self.get_element_attribute(next_button, 'href')
            return self.navigate_to_url(next_url)
        return False

    def _handle_infinite_scroll(self) -> bool:
        """Scroll to load more items."""
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(2)
        return True

    def scrape_product_details(self, product_url: str) -> Dict:
        """Extract detailed product information with improved error handling."""
        product_data = {
            'url': product_url,
            'created_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # Add current date and time
        }
    
        if not self.navigate_to_url(product_url):
            return product_data
    
        # Check if we need to click a button to display product details or variants
        if 'details_button' in self.config['product_details']:
            self._click_product_button(self.config['product_details']['details_button'], "details")
        
        self._get_basic_product_info_with_fallbacks(product_data)
    
        if 'variants' in self.config['product_details']:
            try:
                # Check if we need to click a button to show variants
                if 'variants_button' in self.config['product_details']:
                    self._click_product_button(self.config['product_details']['variants_button'], "variants")
                
                product_data['variants'] = self._get_product_variants()
            except Exception as e:
                self.logger.warning(f"Failed to get variants: {e}")
    
        if 'reviews' in self.config:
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
        for field, selector in self.config['product_details'].items():
            if field == 'variants':
                continue

            element = self.wait_for_element(selector)

            if element:
                product_data[field] = self.get_element_text(element)
                self.logger.info(f"Scraped {field}: {product_data[field]}")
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
                            self.logger.info(f"Scraped {field} via JS: {product_data[field]}")
                    except Exception as e:
                        self.logger.warning(f"JS fallback for {field} failed: {e}")
                        product_data[field] = None
                else:
                    product_data[field] = None

        # Handle final_price conditionally - remove it if null/empty
        if 'final_price' in product_data and (product_data['final_price'] is None or product_data['final_price'] == ""):
            self.logger.info("Final price is empty, removing from product data")
            del product_data['final_price']

    def _get_product_variants(self) -> List[Dict]:
        """Extract variant information if available."""
        variants = []
        config = self.config['product_details']['variants']
        
        if 'variant_trigger' in config:
            self._activate_variants(config)
            
        for variant in self.get_elements(config['variant_selector']):
            variants.append(self._process_variant(variant, config))
            
        return variants

    def _activate_variants(self, config: Dict):
        """Click variant trigger if needed."""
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
        
        if config.get('click_variant', False):
            try:
                variant.click()
                time.sleep(1)
            except Exception as e:
                self.logger.error(f"Variant click failed: {e}")
                return variant_data
                
        for attr, selector in config['attributes'].items():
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
        """Collect all reviews with pagination handling."""
        reviews = []
        max_reviews = config.get('max_reviews', float('inf'))
        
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
            if i >= max_reviews:
                break
            review_data = self._extract_review_data(review_element, config['fields'])
            if review_data:
                reviews.append(review_data)
        
        # Check if pagination configuration exists and if type is infinite_scroll
        if ('pagination' in config and 
            config['pagination'].get('type') == 'infinite_scroll' and 
            len(reviews) < max_reviews and
            len(current_reviews) > 0):
            
            attempts = 0
            max_attempts = 20
            
            while len(reviews) < max_reviews and attempts < max_attempts:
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
                    if i >= max_reviews:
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
                    self.driver.execute_script("window.scrollBy(0, 500);")
                else:
                    attempts = 0
        
        return reviews[:max_reviews]
    
    def _extract_review_data(self, element, field_config: Dict) -> Dict:
        """Extract all fields from a review element."""
        review = {}
        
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

    def save_to_csv(self, output_path: str = 'scraped_data.csv') -> None:
        """Save scraped data to CSV file, handling final_price field."""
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

    def save_to_json(self, output_path: str = 'scraped_data.json') -> None:
        """Save scraped data to JSON file, handling final_price field."""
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
        description='Zalando Web Scraper with configurable limits and proxy support'
    )
    
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default='curry.json',
        help='Path to configuration file (default: curry.json)'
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
    
    # Proxy arguments (optional - will override default proxy if provided)
    parser.add_argument(
        '--proxy-host', 
        type=str,
        help='Proxy host address (default: geo.iproyal.com)'
    )
    
    parser.add_argument(
        '--proxy-port', 
        type=str,
        help='Proxy port number (default: 12321)'
    )
    
    parser.add_argument(
        '--proxy-username', 
        type=str,
        help='Proxy username (default: zIcheVvYu6FdvRof)'
    )
    
    parser.add_argument(
        '--proxy-password', 
        type=str,
        help='Proxy password (default: Test123_)'
    )
    
    parser.add_argument(
        '--no-proxy', 
        action='store_true',
        help='Disable proxy usage'
    )
    
    args = parser.parse_args()
    
    if not args.csv and not args.json:
        args.csv = True
        args.json = True
    
    # Setup proxy configuration
    proxy_config = None
    if not args.no_proxy:
        # Use default proxy configuration unless overridden
        proxy_config = {
            'host': 'geo.iproyal.com',
            'port': '12321',
            'username': 'zIcheVvYu6FdvRof',
            'password': '9XIAm6YOCZhkgA66_country-gb'
        }
        print(f"Using proxy: {proxy_config['host']}:{proxy_config['port']}")
    else:
        print("Proxy disabled")
    
    try:
        scraper = WebScraper(
            args.config, 
            max_pages_per_category=args.pages,
            max_products=args.max_products,
            max_categories=args.max_categories,
            proxy_config=proxy_config
        )
        
        if args.debug:
            scraper.get_page_source(scraper.config['homepage_url'], 'homepage.html')
        
        scraper.scrape_website()
        
        if args.csv:
            scraper.save_to_csv(f"{args.output}.csv")
        
        if args.json:
            scraper.save_to_json(f"{args.output}.json")
            
        print(f"Scraping completed successfully. Found {len(scraper.data)} products.")
        
        return 0
        
    except Exception as e:
        logging.error(f"Script failed: {e}", exc_info=True)
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    exit(main())