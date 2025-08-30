#!/usr/bin/env python3
# Modified Scraper for Gymshark - Optimized to use existing product URLs

import json
import os
import time
import logging
import re
import argparse
from datetime import datetime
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


class ProductScraper:
    """Product scraper for Gymshark using existing product URLs."""
    
    def __init__(self, config_path: str, product_urls_path: str, max_products: int = None):
        """
        Initialize the ProductScraper with configuration.
        
        Args:
            config_path: Path to JSON config file with CSS selectors
            product_urls_path: Path to JSON file with product URLs
            max_products: Limit number of products to scrape (None for all)
        """
        self.logger = self._setup_logger()
        self.config = self._load_config(config_path)
        self.product_urls = self._load_product_urls(product_urls_path)
        self.driver = self._setup_driver()
        self.data = []
        self.max_products = max_products

    def _setup_logger(self) -> logging.Logger:
        """Configure logging for the scraper."""
        logger = logging.getLogger('gymshark_scraper')
        logger.setLevel(logging.INFO)
        
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        ch = logging.StreamHandler()
        ch.setFormatter(formatter)
        logger.addHandler(ch)
        
        fh = logging.FileHandler('product_scraper.log')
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

    def _load_product_urls(self, product_urls_path: str) -> List[str]:
        """Load product URLs from the JSON file."""
        try:
            with open(product_urls_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            urls = [product['url'] for product in data.get('products', [])]
            self.logger.info(f"Loaded {len(urls)} product URLs from {product_urls_path}")
            return urls
        except Exception as e:
            self.logger.error(f"Product URLs loading failed: {e}")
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
                }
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

    def scrape_products(self) -> List[Dict]:
        """Main scraping workflow for product details."""
        try:
            total_urls = len(self.product_urls)
            limit = self.max_products if self.max_products else total_urls
            
            self.logger.info(f"Starting to scrape {min(limit, total_urls)} products out of {total_urls}")
            
            for i, product_url in enumerate(self.product_urls[:limit]):
                self.logger.info(f"Processing product {i+1}/{min(limit, total_urls)}: {product_url}")
                
                try:
                    product_data = self.scrape_product_details(product_url)
                    self.data.append(product_data)
                    
                    # Add delay between requests
                    if i < limit - 1:  # No need to delay after the last product
                        sleep_time = self.config.get('delay_between_requests', 3)
                        self.logger.debug(f"Sleeping for {sleep_time} seconds")
                        time.sleep(sleep_time)
                        
                except Exception as e:
                    self.logger.error(f"Failed to scrape product {product_url}: {e}")
                    
                # Log progress every 10 products
                if (i + 1) % 10 == 0:
                    self.logger.info(f"Progress: {i+1}/{min(limit, total_urls)} products scraped")
                    
            self.logger.info(f"Scraping complete. Products scraped: {len(self.data)}")
            return self.data
            
        except Exception as e:
            self.logger.error(f"Scraping failed: {e}")
            return self.data
        finally:
            self.driver.quit()

    def scrape_product_details(self, product_url: str) -> Dict:
        """Extract detailed product information."""
        product_data = {
            'url': product_url,
            'product_slug': product_url.split('/products/')[1] if '/products/' in product_url else '',
            'created_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    
        if not self.navigate_to_url(product_url):
            return product_data
    
        # Check if we need to click a button to display product details or variants
        if 'details_button' in self.config['product_details']:
            self._click_product_button(self.config['product_details']['details_button'], "details")
        
        self._get_basic_product_info(product_data)
    
        if 'variants' in self.config['product_details']:
            try:
                # Check if we need to click a button to show variants
                if 'variants_button' in self.config['product_details']:
                    self._click_product_button(self.config['product_details']['variants_button'], "variants")
                
                product_data['variants'] = self._get_product_variants()
            except Exception as e:
                self.logger.warning(f"Failed to get variants: {e}")
                product_data['variants'] = []
    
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

    def _get_basic_product_info(self, product_data: Dict) -> None:
        """Extract basic product fields."""
        for field, selector in self.config['product_details'].items():
            if field in ['variants', 'variants_button', 'details_button']:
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
        """Extract ratings and reviews for current product."""
        result = {
            'reviews': []
        }
        
        try:
            config = self.config['reviews']
            
            # If there's a pop-up button that needs to be clicked
            if 'pop_up' in config:
                self._click_reviews_button(config['pop_up'])
            
            # Try to scroll to reviews section
            self._scroll_to_reviews_section(config)
            
            # Attempt to collect reviews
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
        """Ensure reviews section is visible."""
        # Check for reviews section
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
        except Exception as e:
            self.logger.warning(f"JS scroll fallback failed: {e}")

        # Return True anyway to continue with the review extraction attempt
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
            
        if len(current_reviews) == 0:
            self.logger.warning("No reviews found.")
            return reviews
        
        for i, review_element in enumerate(current_reviews):
            if i >= max_reviews:
                break
            review_data = self._extract_review_data(review_element, config['fields'])
            if review_data:
                reviews.append(review_data)
        
        # Handle pagination if configured
        if 'pagination' in config:
            pagination_type = config['pagination']['type']
            
            if pagination_type == 'load_more_button':
                while len(reviews) < max_reviews:
                    button = self.wait_for_element(config['pagination']['selector'], timeout=5)
                    if not button:
                        break
                        
                    try:
                        self.driver.execute_script("arguments[0].click();", button)
                        self.logger.info("Clicked load more button")
                        time.sleep(config['pagination'].get('scroll_delay', 1.5))
                        
                        # Get new reviews
                        current_reviews = []
                        for selector in selectors:
                            selector = selector.strip()
                            elements = self.get_elements(selector)
                            if elements and len(elements) > len(reviews):
                                current_reviews = elements
                                break
                                
                        # Process new reviews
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
                                
                    except Exception as e:
                        self.logger.warning(f"Failed to click load more button: {e}")
                        break
                        
            elif pagination_type == 'infinite_scroll':
                attempts = 0
                max_attempts = 5
                
                while len(reviews) < max_reviews and attempts < max_attempts:
                    prev_len = len(reviews)
                    
                    try:
                        # Scroll to bottom of reviews container
                        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                        time.sleep(config['pagination'].get('scroll_delay', 1.5))
                        
                        # Get new reviews
                        for selector in selectors:
                            selector = selector.strip()
                            elements = self.get_elements(selector)
                            if elements and len(elements) > len(current_reviews):
                                current_reviews = elements
                                break
                                
                        # Process new reviews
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
                                
                        if len(reviews) == prev_len:
                            attempts += 1
                        else:
                            attempts = 0
                            
                    except Exception as e:
                        self.logger.warning(f"Failed during infinite scroll: {e}")
                        attempts += 1
        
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

    def save_to_csv(self, output_path: str = 'scraped_products.csv') -> None:
        """Save scraped data to CSV file."""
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

    def save_to_json(self, output_path: str = 'scraped_products.json') -> None:
        """Save scraped data to JSON file."""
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
                json.dump(processed_data, f, ensure_ascii=False, indent=2)
            self.logger.info(f"Data saved to {output_path}")

        except Exception as e:
            self.logger.error(f"JSON save failed: {e}")


def main():
    """Handle command-line arguments and run the scraper."""
    parser = argparse.ArgumentParser(
        description='Gymshark Product Details Scraper'
    )
    
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default='config.json',
        help='Path to configuration file (default: config.json)'
    )
    
    parser.add_argument(
        '-u', '--urls', 
        type=str, 
        required=True,
        help='Path to JSON file with product URLs'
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
        default=None,
        help='Base filename for output (default: products_YYYYMMDD)'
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
    
    args = parser.parse_args()
    
    if not args.csv and not args.json:
        args.csv = True
        args.json = True
    
    # Generate default filename with current date if not specified
    if not args.output:
        current_date = datetime.now().strftime("%Y%m%d")
        args.output = f"products_{current_date}"
    
    try:
        scraper = ProductScraper(
            args.config,
            args.urls,
            max_products=args.max_products
        )
        
        scraper.scrape_products()
        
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

# cmd to run script with the json url products
# python3 scraper.py -c gymshark-config.json -u products_20250719.json -n 5 -o gymshark_products    