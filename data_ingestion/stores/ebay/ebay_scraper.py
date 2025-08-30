#!/usr/bin/env python3
"""
eBay Product Scraper
Scrapes quantity and sales data from eBay product pages using BeautifulSoup and requests
"""

import json
import time
import csv
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import logging
from typing import Dict, List, Optional, Tuple
import random
from dataclasses import dataclass

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('ebay_scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class ScrapedData:
    """Data class for scraped product information"""
    item_id: str
    title: str
    price: str
    currency: str
    seller: str
    url: str
    quantity: str
    sales: str
    success: bool
    error: Optional[str] = None

class EbayScraper:
    """eBay product scraper class"""
    
    def __init__(self):
        # Selectors from your configuration
        self.selectors = {
            'quantity': '.x-quantity__availability span.ux-textspans--SECONDARY',
            'sales': '#qtyAvailability span.ux-textspans:nth-of-type(2)'
        }
        
        # Headers to mimic a real browser
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        
        # Create session for connection pooling
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        # Rate limiting settings
        self.min_delay = 2  # Minimum delay between requests (seconds)
        self.max_delay = 4  # Maximum delay between requests (seconds)
    
    def _get_random_delay(self) -> float:
        """Get random delay between min and max delay"""
        return random.uniform(self.min_delay, self.max_delay)
    
    def _extract_text_by_selector(self, soup: BeautifulSoup, selector: str) -> str:
        """Extract text content using CSS selector"""
        try:
            element = soup.select_one(selector)
            if element:
                return element.get_text(strip=True)
            return "Not found"
        except Exception as e:
            logger.warning(f"Error extracting text with selector '{selector}': {e}")
            return "Error"
    
    def scrape_product_page(self, url: str) -> Tuple[str, str]:
        """
        Scrape quantity and sales data from a single eBay product page
        
        Args:
            url (str): eBay product URL
            
        Returns:
            Tuple[str, str]: (quantity, sales)
        """
        try:
            logger.info(f"Scraping: {url}")
            
            # Make request with retry logic
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    response = self.session.get(url, timeout=30)
                    response.raise_for_status()
                    break
                except requests.RequestException as e:
                    if attempt == max_retries - 1:
                        raise e
                    logger.warning(f"Attempt {attempt + 1} failed, retrying...")
                    time.sleep(2)
            
            # Parse HTML
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract quantity using your selector
            quantity = self._extract_text_by_selector(soup, self.selectors['quantity'])
            
            # Extract sales using your selector
            sales = self._extract_text_by_selector(soup, self.selectors['sales'])
            
            logger.info(f"Successfully scraped - Quantity: {quantity}, Sales: {sales}")
            return quantity, sales
            
        except requests.RequestException as e:
            logger.error(f"Request error for {url}: {e}")
            return "Request Error", "Request Error"
        except Exception as e:
            logger.error(f"Unexpected error for {url}: {e}")
            return "Error", "Error"
    
    def scrape_products_from_json(self, json_file_path: str) -> List[ScrapedData]:
        """
        Scrape all products from JSON file containing eBay API data
        
        Args:
            json_file_path (str): Path to JSON file with product data
            
        Returns:
            List[ScrapedData]: List of scraped product data
        """
        try:
            # Load JSON data
            with open(json_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            items = data.get('items', [])
            logger.info(f"Found {len(items)} products to scrape")
            
            results = []
            
            for i, item in enumerate(items, 1):
                logger.info(f"Processing product {i}/{len(items)}")
                
                # Extract product information
                item_id = item.get('item_id', 'Unknown')
                title = item.get('title', 'Unknown')
                price = str(item.get('price', 'Unknown'))
                currency = item.get('currency', 'Unknown')
                seller = item.get('seller', {}).get('username', 'Unknown')
                url = item.get('item_web_url')
                
                if not url:
                    logger.warning(f"No URL found for item {item_id}")
                    results.append(ScrapedData(
                        item_id=item_id,
                        title=title,
                        price=price,
                        currency=currency,
                        seller=seller,
                        url="No URL",
                        quantity="No URL",
                        sales="No URL",
                        success=False,
                        error="No URL provided"
                    ))
                    continue
                
                # Scrape the product page
                try:
                    quantity, sales = self.scrape_product_page(url)
                    
                    results.append(ScrapedData(
                        item_id=item_id,
                        title=title,
                        price=price,
                        currency=currency,
                        seller=seller,
                        url=url,
                        quantity=quantity,
                        sales=sales,
                        success=True
                    ))
                    
                except Exception as e:
                    logger.error(f"Failed to scrape {url}: {e}")
                    results.append(ScrapedData(
                        item_id=item_id,
                        title=title,
                        price=price,
                        currency=currency,
                        seller=seller,
                        url=url,
                        quantity="Error",
                        sales="Error",
                        success=False,
                        error=str(e)
                    ))
                
                # Add delay between requests
                if i < len(items):
                    delay = self._get_random_delay()
                    logger.info(f"Waiting {delay:.2f} seconds before next request...")
                    time.sleep(delay)
            
            return results
            
        except FileNotFoundError:
            logger.error(f"JSON file not found: {json_file_path}")
            return []
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON file: {e}")
            return []
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            return []
    
    def scrape_products_from_dict(self, data: Dict) -> List[ScrapedData]:
        """
        Scrape all products from dictionary containing eBay API data
        
        Args:
            data (Dict): Dictionary with product data
            
        Returns:
            List[ScrapedData]: List of scraped product data
        """
        items = data.get('items', [])
        logger.info(f"Found {len(items)} products to scrape")
        
        results = []
        
        for i, item in enumerate(items, 1):
            logger.info(f"Processing product {i}/{len(items)}")
            
            # Extract product information
            item_id = item.get('item_id', 'Unknown')
            title = item.get('title', 'Unknown')
            price = str(item.get('price', 'Unknown'))
            currency = item.get('currency', 'Unknown')
            seller = item.get('seller', {}).get('username', 'Unknown')
            url = item.get('item_web_url')
            
            if not url:
                logger.warning(f"No URL found for item {item_id}")
                results.append(ScrapedData(
                    item_id=item_id,
                    title=title,
                    price=price,
                    currency=currency,
                    seller=seller,
                    url="No URL",
                    quantity="No URL",
                    sales="No URL",
                    success=False,
                    error="No URL provided"
                ))
                continue
            
            # Scrape the product page
            try:
                quantity, sales = self.scrape_product_page(url)
                
                results.append(ScrapedData(
                    item_id=item_id,
                    title=title,
                    price=price,
                    currency=currency,
                    seller=seller,
                    url=url,
                    quantity=quantity,
                    sales=sales,
                    success=True
                ))
                
            except Exception as e:
                logger.error(f"Failed to scrape {url}: {e}")
                results.append(ScrapedData(
                    item_id=item_id,
                    title=title,
                    price=price,
                    currency=currency,
                    seller=seller,
                    url=url,
                    quantity="Error",
                    sales="Error",
                    success=False,
                    error=str(e)
                ))
            
            # Add delay between requests
            if i < len(items):
                delay = self._get_random_delay()
                logger.info(f"Waiting {delay:.2f} seconds before next request...")
                time.sleep(delay)
        
        return results
    
    def save_to_csv(self, results: List[ScrapedData], filename: str = 'ebay_scraped_data.csv'):
        """
        Save scraping results to CSV file
        
        Args:
            results (List[ScrapedData]): List of scraped data
            filename (str): Output CSV filename
        """
        try:
            with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = [
                    'item_id', 'title', 'price', 'currency', 'seller',
                    'quantity', 'sales', 'success', 'error', 'url'
                ]
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                
                writer.writeheader()
                for result in results:
                    writer.writerow({
                        'item_id': result.item_id,
                        'title': result.title,
                        'price': result.price,
                        'currency': result.currency,
                        'seller': result.seller,
                        'quantity': result.quantity,
                        'sales': result.sales,
                        'success': result.success,
                        'error': result.error or '',
                        'url': result.url
                    })
            
            logger.info(f"Results saved to {filename}")
            
        except Exception as e:
            logger.error(f"Error saving to CSV: {e}")
    
    def save_to_json(self, results: List[ScrapedData], filename: str = 'ebay_scraped_data.json'):
        """
        Save scraping results to JSON file
        
        Args:
            results (List[ScrapedData]): List of scraped data
            filename (str): Output JSON filename
        """
        try:
            # Convert dataclass objects to dictionaries
            data = []
            for result in results:
                data.append({
                    'item_id': result.item_id,
                    'title': result.title,
                    'price': result.price,
                    'currency': result.currency,
                    'seller': result.seller,
                    'quantity': result.quantity,
                    'sales': result.sales,
                    'success': result.success,
                    'error': result.error,
                    'url': result.url
                })
            
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Results saved to {filename}")
            
        except Exception as e:
            logger.error(f"Error saving to JSON: {e}")
    
    def print_results(self, results: List[ScrapedData]):
        """Print scraping results in a formatted way"""
        print("\n" + "="*80)
        print("SCRAPING RESULTS")
        print("="*80)
        
        successful = sum(1 for r in results if r.success)
        failed = len(results) - successful
        
        print(f"Total products: {len(results)}")
        print(f"Successful: {successful}")
        print(f"Failed: {failed}")
        print("-"*80)
        
        for i, result in enumerate(results, 1):
            print(f"\nProduct {i}:")
            print(f"  Title: {result.title[:60]}{'...' if len(result.title) > 60 else ''}")
            print(f"  Price: {result.price} {result.currency}")
            print(f"  Seller: {result.seller}")
            print(f"  Quantity: {result.quantity}")
            print(f"  Sales: {result.sales}")
            print(f"  Status: {'✓ Success' if result.success else '✗ Failed'}")
            if not result.success and result.error:
                print(f"  Error: {result.error}")
            print(f"  URL: {result.url}")


def extract_urls_from_json(json_file_path: str) -> List[str]:
    """
    Extract all product URLs from JSON file
    
    Args:
        json_file_path (str): Path to JSON file
        
    Returns:
        List[str]: List of product URLs
    """
    try:
        with open(json_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        items = data.get('items', [])
        urls = []
        
        for item in items:
            url = item.get('item_web_url')
            if url:
                urls.append(url)
        
        logger.info(f"Extracted {len(urls)} URLs from {json_file_path}")
        return urls
        
    except FileNotFoundError:
        logger.error(f"JSON file not found: {json_file_path}")
        return []
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON file: {e}")
        return []
    except Exception as e:
        logger.error(f"Error reading JSON file: {e}")
        return []


def scrape_urls_only(urls: List[str], output_file: str = None) -> List[Dict]:
    """
    Scrape quantity and sales from a list of URLs
    
    Args:
        urls (List[str]): List of eBay product URLs
        output_file (str): Optional output file path
        
    Returns:
        List[Dict]: List of scraped results
    """
    scraper = EbayScraper()
    results = []
    
    logger.info(f"Starting to scrape {len(urls)} URLs...")
    
    for i, url in enumerate(urls, 1):
        logger.info(f"Scraping URL {i}/{len(urls)}: {url}")
        
        try:
            quantity, sales = scraper.scrape_product_page(url)
            
            result = {
                'url': url,
                'quantity': quantity,
                'sales': sales,
                'success': True,
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
            }
            
            results.append(result)
            logger.info(f"✓ Success - Quantity: {quantity}, Sales: {sales}")
            
        except Exception as e:
            logger.error(f"✗ Failed to scrape {url}: {e}")
            result = {
                'url': url,
                'quantity': 'Error',
                'sales': 'Error',
                'success': False,
                'error': str(e),
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
            }
            results.append(result)
        
        # Add delay between requests
        if i < len(urls):
            delay = scraper._get_random_delay()
            logger.info(f"Waiting {delay:.2f} seconds before next request...")
            time.sleep(delay)
    
    # Save results if output file specified
    if output_file:
        try:
            if output_file.endswith('.json'):
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(results, f, indent=2, ensure_ascii=False)
            elif output_file.endswith('.csv'):
                with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
                    fieldnames = ['url', 'quantity', 'sales', 'success', 'error', 'timestamp']
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writeheader()
                    for result in results:
                        writer.writerow(result)
            
            logger.info(f"Results saved to {output_file}")
        except Exception as e:
            logger.error(f"Error saving results: {e}")
    
    return results


def enrich_json_with_scraped_data(json_file_path: str, output_file_path: str = None) -> bool:
    """
    Read JSON file, scrape quantity and sales for each product, 
    and add the scraped data back to the original JSON structure
    
    Args:
        json_file_path (str): Path to input JSON file
        output_file_path (str): Path to save enriched JSON (optional)
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # Read original JSON file
        with open(json_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        items = data.get('items', [])
        if not items:
            logger.warning("No items found in JSON file")
            return False
        
        logger.info(f"Found {len(items)} items to enrich with scraped data")
        
        # Initialize scraper
        scraper = EbayScraper()
        
        # Process each item
        for i, item in enumerate(items, 1):
            logger.info(f"Processing item {i}/{len(items)}")
            
            url = item.get('item_web_url')
            if not url:
                logger.warning(f"No URL found for item {i}, skipping...")
                item['scraped_quantity'] = 'No URL'
                item['scraped_sales'] = 'No URL'
                item['scraping_success'] = False
                item['scraping_error'] = 'No URL provided'
                continue
            
            try:
                # Scrape the product page
                quantity, sales = scraper.scrape_product_page(url)
                
                # Add scraped data to the item
                item['scraped_quantity'] = quantity
                item['scraped_sales'] = sales
                item['scraping_success'] = True
                item['scraping_timestamp'] = time.strftime('%Y-%m-%d %H:%M:%S')
                
                logger.info(f"✓ Item {i} - Quantity: {quantity}, Sales: {sales}")
                
            except Exception as e:
                logger.error(f"✗ Failed to scrape item {i}: {e}")
                item['scraped_quantity'] = 'Error'
                item['scraped_sales'] = 'Error'
                item['scraping_success'] = False
                item['scraping_error'] = str(e)
                item['scraping_timestamp'] = time.strftime('%Y-%m-%d %H:%M:%S')
            
            # Add delay between requests (except for last item)
            if i < len(items):
                delay = scraper._get_random_delay()
                logger.info(f"Waiting {delay:.2f} seconds before next request...")
                time.sleep(delay)
        
        # Determine output file path
        if not output_file_path:
            # Create output filename based on input filename
            base_name = json_file_path.rsplit('.', 1)[0]
            output_file_path = f"{base_name}_enriched.json"
        
        # Save enriched JSON
        with open(output_file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Enriched JSON saved to: {output_file_path}")
        
        # Print summary
        successful = sum(1 for item in items if item.get('scraping_success', False))
        failed = len(items) - successful
        
        print(f"\n{'='*60}")
        print("ENRICHMENT SUMMARY")
        print(f"{'='*60}")
        print(f"Total items processed: {len(items)}")
        print(f"Successfully scraped: {successful}")
        print(f"Failed to scrape: {failed}")
        print(f"Output file: {output_file_path}")
        print(f"{'='*60}")
        
        return True
        
    except FileNotFoundError:
        logger.error(f"JSON file not found: {json_file_path}")
        return False
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON file: {e}")
        return False
    except Exception as e:
        logger.error(f"Error enriching JSON: {e}")
        return False


def preview_enriched_data(json_file_path: str):
    """
    Preview the enriched JSON data in a readable format
    
    Args:
        json_file_path (str): Path to enriched JSON file
    """
    try:
        with open(json_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        items = data.get('items', [])
        
        print(f"\n{'='*80}")
        print("ENRICHED DATA PREVIEW")
        print(f"{'='*80}")
        
        for i, item in enumerate(items, 1):
            print(f"\nProduct {i}:")
            print(f"  Title: {item.get('title', 'Unknown')[:60]}{'...' if len(item.get('title', '')) > 60 else ''}")
            print(f"  Price: {item.get('price', 'Unknown')} {item.get('currency', '')}")
            print(f"  Original Quantity (API): {item.get('estimated_availabilities', [{}])[0].get('estimatedRemainingQuantity', 'N/A') if item.get('estimated_availabilities') else 'N/A'}")
            print(f"  Scraped Quantity: {item.get('scraped_quantity', 'Not scraped')}")
            print(f"  Scraped Sales: {item.get('scraped_sales', 'Not scraped')}")
            print(f"  Scraping Status: {'✓ Success' if item.get('scraping_success', False) else '✗ Failed'}")
            if not item.get('scraping_success', False) and item.get('scraping_error'):
                print(f"  Error: {item.get('scraping_error')}")
            print(f"  Timestamp: {item.get('scraping_timestamp', 'N/A')}")
            print(f"  URL: {item.get('item_web_url', 'No URL')}")
            print("-" * 80)
        
    except Exception as e:
        logger.error(f"Error previewing data: {e}")


def create_comparison_csv(enriched_json_path: str, csv_output_path: str = None):
    """
    Create a CSV file comparing API data vs scraped data
    
    Args:
        enriched_json_path (str): Path to enriched JSON file
        csv_output_path (str): Path for CSV output
    """
    try:
        with open(enriched_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        items = data.get('items', [])
        
        if not csv_output_path:
            base_name = enriched_json_path.rsplit('.', 1)[0]
            csv_output_path = f"{base_name}_comparison.csv"
        
        with open(csv_output_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                'item_id', 'title', 'price', 'currency', 'seller',
                'api_estimated_quantity', 'api_sold_quantity', 
                'scraped_quantity', 'scraped_sales',
                'scraping_success', 'scraping_error', 'url'
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for item in items:
                # Extract API quantities
                api_remaining = 'N/A'
                api_sold = 'N/A'
                if item.get('estimated_availabilities'):
                    availability = item['estimated_availabilities'][0]
                    api_remaining = availability.get('estimatedRemainingQuantity', 'N/A')
                    api_sold = availability.get('estimatedSoldQuantity', 'N/A')
                elif item.get('detailed_review_info', {}).get('estimated_availabilities'):
                    availability = item['detailed_review_info']['estimated_availabilities'][0]
                    api_remaining = availability.get('estimatedRemainingQuantity', 'N/A')
                    api_sold = availability.get('estimatedSoldQuantity', 'N/A')
                
                writer.writerow({
                    'item_id': item.get('item_id', ''),
                    'title': item.get('title', ''),
                    'price': item.get('price', ''),
                    'currency': item.get('currency', ''),
                    'seller': item.get('seller', {}).get('username', ''),
                    'api_estimated_quantity': api_remaining,
                    'api_sold_quantity': api_sold,
                    'scraped_quantity': item.get('scraped_quantity', ''),
                    'scraped_sales': item.get('scraped_sales', ''),
                    'scraping_success': item.get('scraping_success', False),
                    'scraping_error': item.get('scraping_error', ''),
                    'url': item.get('item_web_url', '')
                })
        
        logger.info(f"Comparison CSV saved to: {csv_output_path}")
        print(f"Comparison CSV saved to: {csv_output_path}")
        
    except Exception as e:
        logger.error(f"Error creating comparison CSV: {e}")


def main():
    """Main function to demonstrate usage"""
    
    # Initialize scraper
    scraper = EbayScraper()
    
    print("eBay Product Scraper")
    print("===================")
    print("\nChoose an option:")
    print("1. Scrape from JSON file (full product data)")
    print("2. Extract URLs from JSON and scrape (URLs only)")
    print("3. Enrich JSON file with scraped data (add to original JSON)")
    print("4. Preview enriched JSON data")
    print("5. Create comparison CSV (API vs Scraped data)")
    print("6. Scrape single URL")
    print("7. Scrape list of URLs from text file")
    
    choice = input("\nEnter your choice (1-7): ").strip()
    
    if choice == "1":
        filename = input("Enter JSON file path: ").strip()
        if not filename:
            print("No file path provided!")
            return
            
        results = scraper.scrape_products_from_json(filename)
        
        # Display results
        scraper.print_results(results)
        
        # Save results
        if results:
            save_csv = input("\nSave results to CSV? (y/n): ").strip().lower()
            if save_csv == 'y':
                scraper.save_to_csv(results)
            
            save_json = input("Save results to JSON? (y/n): ").strip().lower()
            if save_json == 'y':
                scraper.save_to_json(results)
    
    elif choice == "2":
        filename = input("Enter JSON file path: ").strip()
        if not filename:
            print("No file path provided!")
            return
            
        # Extract URLs from JSON
        urls = extract_urls_from_json(filename)
        
        if not urls:
            print("No URLs found in the JSON file!")
            return
        
        print(f"\nFound {len(urls)} URLs in the JSON file:")
        for i, url in enumerate(urls, 1):
            print(f"{i}. {url}")
        
        proceed = input(f"\nProceed to scrape these {len(urls)} URLs? (y/n): ").strip().lower()
        if proceed != 'y':
            print("Scraping cancelled.")
            return
        
        # Ask for output file
        output_file = input("Enter output filename (with .csv or .json extension, or press Enter for no file): ").strip()
        if not output_file:
            output_file = None
        
        # Scrape the URLs
        results = scrape_urls_only(urls, output_file)
        
        # Display summary
        print(f"\n{'='*60}")
        print("SCRAPING SUMMARY")
        print(f"{'='*60}")
        
        successful = sum(1 for r in results if r.get('success', False))
        failed = len(results) - successful
        
        print(f"Total URLs scraped: {len(results)}")
        print(f"Successful: {successful}")
        print(f"Failed: {failed}")
        print(f"{'='*60}")
        
        for i, result in enumerate(results, 1):
            status = "✓" if result.get('success', False) else "✗"
            print(f"{i}. {status} Quantity: {result['quantity']}, Sales: {result['sales']}")
            print(f"   URL: {result['url']}")
            if not result.get('success', False) and result.get('error'):
                print(f"   Error: {result['error']}")
            print()
    
    elif choice == "3":
        filename = input("Enter JSON file path: ").strip()
        if not filename:
            print("No file path provided!")
            return
        
        output_file = input("Enter output filename (or press Enter for auto-naming): ").strip()
        if not output_file:
            output_file = None
        
        print(f"\nStarting to enrich JSON file: {filename}")
        print("This will add 'scraped_quantity' and 'scraped_sales' fields to each item...")
        
        success = enrich_json_with_scraped_data(filename, output_file)
        
        if success:
            print("\n✓ JSON enrichment completed successfully!")
            
            # Ask if user wants to preview the results
            preview = input("\nPreview enriched data? (y/n): ").strip().lower()
            if preview == 'y':
                output_path = output_file if output_file else f"{filename.rsplit('.', 1)[0]}_enriched.json"
                preview_enriched_data(output_path)
            
            # Ask if user wants to create comparison CSV
            create_csv = input("\nCreate comparison CSV (API vs Scraped)? (y/n): ").strip().lower()
            if create_csv == 'y':
                output_path = output_file if output_file else f"{filename.rsplit('.', 1)[0]}_enriched.json"
                create_comparison_csv(output_path)
        else:
            print("\n✗ JSON enrichment failed!")
    
    elif choice == "4":
        filename = input("Enter enriched JSON file path: ").strip()
        if not filename:
            print("No file path provided!")
            return
        
        preview_enriched_data(filename)
    
    elif choice == "5":
        filename = input("Enter enriched JSON file path: ").strip()
        if not filename:
            print("No file path provided!")
            return
        
        csv_output = input("Enter CSV output filename (or press Enter for auto-naming): ").strip()
        if not csv_output:
            csv_output = None
        
        create_comparison_csv(filename, csv_output)
    
    elif choice == "6":
        url = input("Enter eBay product URL: ").strip()
        if not url:
            print("No URL provided!")
            return
            
        quantity, sales = scraper.scrape_product_page(url)
        print(f"\nResults for: {url}")
        print(f"Quantity: {quantity}")
        print(f"Sales: {sales}")
    
    elif choice == "7":
        filename = input("Enter text file path (one URL per line): ").strip()
        if not filename:
            print("No file path provided!")
            return
            
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                urls = [line.strip() for line in f if line.strip()]
            
            print(f"\nFound {len(urls)} URLs in the text file.")
            
            if not urls:
                print("No URLs found in the file!")
                return
            
            # Ask for output file
            output_file = input("Enter output filename (with .csv or .json extension, or press Enter for no file): ").strip()
            if not output_file:
                output_file = None
            
            # Scrape the URLs
            results = scrape_urls_only(urls, output_file)
            
            # Display summary
            print(f"\n{'='*60}")
            print("SCRAPING SUMMARY")
            print(f"{'='*60}")
            
            successful = sum(1 for r in results if r.get('success', False))
            failed = len(results) - successful
            
            print(f"Total URLs scraped: {len(results)}")
            print(f"Successful: {successful}")
            print(f"Failed: {failed}")
            
        except FileNotFoundError:
            print(f"File not found: {filename}")
        except Exception as e:
            print(f"Error reading file: {e}")
    
    else:
        print("Invalid choice!")
        return


if __name__ == "__main__":
    main()