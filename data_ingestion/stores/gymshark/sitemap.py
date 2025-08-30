#!/usr/bin/env python3
# Gymshark Product URL Scraper in Python
# This script scrapes product URLs from Gymshark sitemaps and saves them to a JSON file

import requests
import re
import json
from datetime import datetime
import time

def fetch_sitemap_xml(url):
    """Fetch XML content from a sitemap URL"""
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()  # Raise exception for 4XX/5XX responses
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return None

def extract_sitemap_urls(xml_content):
    """Extract product sitemap URLs from the main sitemap index"""
    sitemap_url_pattern = r'<loc>(https://uk\.checkout\.gymshark\.com/sitemap_products[^<]+)</loc>'
    return re.findall(sitemap_url_pattern, xml_content)

def extract_product_urls(xml_content):
    """Extract product URLs from a sitemap"""
    product_url_pattern = r'<loc>(https://uk\.checkout\.gymshark\.com/products/[^<]+)</loc>'
    return re.findall(product_url_pattern, xml_content)

def urls_to_json(urls):
    """Convert URLs to a structured JSON object"""
    products = []
    
    for url in urls:
        # Extract product slug from URL
        product_slug = url.split('/products/')[1]
        
        products.append({
            "url": url,
            "product_slug": product_slug
        })
    
    return {
        "scrape_date": datetime.now().isoformat(),
        "product_count": len(products),
        "products": products
    }

def scrape_gymshark_products():
    """Main function to scrape all product URLs from Gymshark sitemaps"""
    print("Starting Gymshark product URL scraper...")
    
    # Step 1: Fetch the main sitemap index
    main_sitemap_url = "https://uk.checkout.gymshark.com/sitemap.xml"
    print(f"Fetching main sitemap from {main_sitemap_url}...")
    main_sitemap_xml = fetch_sitemap_xml(main_sitemap_url)
    
    if not main_sitemap_xml:
        print("Failed to fetch main sitemap. Exiting.")
        return None
    
    # Step 2: Extract product sitemap URLs
    product_sitemap_urls = extract_sitemap_urls(main_sitemap_xml)
    print(f"Found {len(product_sitemap_urls)} product sitemap URLs.")
    
    # Step 3: Fetch and process each product sitemap
    all_product_urls = []
    
    for i, sitemap_url in enumerate(product_sitemap_urls):
        print(f"Fetching product sitemap {i+1}/{len(product_sitemap_urls)}: {sitemap_url}")
        
        # Add a small delay to avoid overwhelming the server
        if i > 0:
            time.sleep(1)
        
        sitemap_xml = fetch_sitemap_xml(sitemap_url)
        
        if sitemap_xml:
            product_urls = extract_product_urls(sitemap_xml)
            print(f"Found {len(product_urls)} product URLs in sitemap {i+1}")
            all_product_urls.extend(product_urls)
    
    print(f"Total products found: {len(all_product_urls)}")
    
    # Step 4: Convert to JSON structure
    json_output = urls_to_json(all_product_urls)
    
    return json_output

def save_to_json_file(data, filename=None):
    """Save data to a JSON file with date in the filename"""
    if filename is None:
        # Generate a filename with current date if not provided
        current_date = datetime.now().strftime("%Y%m%d")
        filename = f"products_{current_date}.json"
    
    with open(filename, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
    print(f"Data saved to {filename}")

if __name__ == "__main__":
    import argparse
    
    # Generate default filename with current date
    current_date = datetime.now().strftime("%Y%m%d")
    default_filename = f"products_{current_date}.json"
    
    parser = argparse.ArgumentParser(description="Scrape product URLs from Gymshark sitemap")
    parser.add_argument("--output", type=str, default=None, 
                        help="Output JSON filename (default: products_YYYYMMDD.json)")
    
    args = parser.parse_args()
    
    json_data = scrape_gymshark_products()
    
    if json_data:
        save_to_json_file(json_data, args.output)