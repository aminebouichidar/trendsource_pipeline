import json
import os
import re
from typing import Dict, List, Any, Optional
from datetime import datetime
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ProductDataNormalizer:
    def __init__(self):
        self.normalized_schema = {
            'id': None,
            'title': None,
            'brand': None,
            'price': None,
            'original_price': None,
            'currency': None,
            'discount_percentage': None,
            'description': None,
            'category': None,
            'subcategory': None,
            'rating': None,
            'rating_count': None,
            'reviews': [],
            'images': [],
            'url': None,
            'availability': None,
            'sku': None,
            'seller': None,
            'shipping_info': None,
            'specifications': {},
            'source_website': None,
            'scraped_at': None,
            'normalized_at': None
        }
        
        # Website-specific field mappings
        self.field_mappings = {
            'amazon': {
                'id': ['asin'],
                'title': ['title'],
                'price': ['price'],
                'rating': ['rating'],
                'rating_count': ['rating_count'],
                'images': ['image_url'],
                'url': ['product_url'],
                'category': ['category'],
                'scraped_at': ['scraped_at', 'createdAt']
            },
            'aliexpress': {
                'title': ['title'],
                'price': ['price'],
                'rating': ['rating'],
                'rating_count': ['evaluationCount'],
                'seller': ['store'],
                'description': ['description'],
                'url': ['link'],
                'scraped_at': ['timestamp']
            },
            'alibaba': {
                'title': ['title'],
                'rating': ['rates'],
                'description': ['product_description_table'],
                'url': ['url'],
                'price': ['prices']
            },
            'argos': {
                'title': ['title'],
                'price': ['price'],
                'description': ['description'],
                'images': ['image'],
                'rating': ['reviews.rating'],
                'url': ['url']
            },
            'bq': {
                'title': ['title'],
                'price': ['price'],
                'original_price': ['oldPrice'],
                'description': ['description'],
                'brand': ['Brand'],
                'rating': ['rating'],
                'reviews': ['comments'],
                'url': ['url'],
                'sku': ['Product code'],
                'availability': ['stock'],
                'specifications': ['productDetails&Care']
            },
            'beautybay': {
                'title': ['title'],
                'brand': ['brand'],
                'description': ['description'],
                'rating': ['rating'],
                'reviews': ['reviews'],
                'category': ['category'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'boohoo': {
                'title': ['title'],
                'price': ['price'],
                'description': ['description'],
                'images': ['image'],
                'url': ['url']
            },
            'debenhams': {
                'title': ['title'],
                'price': ['price'],
                'original_price': ['oldPrice'],
                'description': ['description'],
                'category': ['category'],
                'images': ['images'],
                'sku': ['sku'],
                'url': ['url'],
                'scraped_at': ['timestamp']
            },
            'ebay': {
                'id': ['legacy_item_id', 'item_id'],
                'title': ['title'],
                'price': ['price'],
                'currency': ['currency'],
                'description': ['short_description'],
                'category': ['categories'],
                'images': ['additional_images', 'image', 'thumbnail_images'],
                'url': ['item_web_url'],
                'seller': ['seller.username'],
                'availability': ['condition'],
                'shipping_info': ['shipping_options']
            },
            'farfetch': {
                'title': ['title'],
                'price': ['price'],
                'original_price': ['regular_price'],
                'description': ['description'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'gymshark': {
                'title': ['title'],
                'price': ['final_price'],
                'rating': ['rating'],
                'reviews': ['reviews'],
                'availability': ['status'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'made': {
                'title': ['title'],
                'price': ['final_price'],
                'description': ['description'],
                'rating': ['rating'],
                'availability': ['status'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'next': {
                'title': ['title'],
                'price': ['price'],
                'description': ['description'],
                'rating': ['rating'],
                'reviews': ['reviews'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'very': {
                'title': ['title'],
                'price': ['final_price'],
                'brand': ['brand'],
                'description': ['description'],
                'rating': ['rating'],
                'reviews': ['reviews'],
                'category': ['category'],
                'subcategory': ['subcategory'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'zalando': {
                'title': ['title'],
                'price': ['price'],
                'rating': ['rating'],
                'reviews': ['reviews'],
                'specifications': ['details'],
                'url': ['url'],
                'scraped_at': ['created_at']
            },
            'shopify': {
                'id': ['id'],
                'title': ['title', 'name'],
                'price': ['price', 'variants.0.price'],
                'description': ['description', 'body_html'],
                'images': ['images', 'image'],
                'url': ['url', 'handle'],
                'brand': ['vendor'],
                'category': ['product_type'],
                'availability': ['available'],
                'scraped_at': ['created_at']
            }
        }

    def clean_price(self, price_str: str) -> Dict[str, Any]:
        """Extract price and currency from price string"""
        if not price_str or price_str == 'N/A':
            return {'price': None, 'currency': None}
        
        # Remove common prefixes like "From", "Starting at", etc.
        price_str = re.sub(r'^(from|starting at|à partir de)\s*', '', price_str.lower())
        
        # Extract currency and numeric value
        currency_patterns = {
            '£': 'GBP',
            '$': 'USD',
            '€': 'EUR',
            'mad': 'MAD'
        }
        
        for symbol, currency in currency_patterns.items():
            if symbol.lower() in price_str.lower():
                # Extract numeric value
                numeric_match = re.search(r'[\d,]+\.?\d*', price_str)
                if numeric_match:
                    price_value = float(numeric_match.group().replace(',', ''))
                    return {'price': price_value, 'currency': currency}
        
        return {'price': None, 'currency': None}

    def clean_rating(self, rating_str: str) -> Optional[float]:
        """Extract numeric rating from rating string"""
        if not rating_str or rating_str == 'N/A':
            return None
        
        # Extract first numeric value (handles "4.7 out of 5 stars" format)
        match = re.search(r'(\d+\.?\d*)', str(rating_str))
        if match:
            return float(match.group(1))
        return None

    def clean_rating_count(self, count_str: str) -> Optional[int]:
        """Extract numeric rating count"""
        if not count_str or count_str == 'N/A':
            return None
        
        # Remove commas and extract numbers
        count_str = str(count_str).replace(',', '')
        match = re.search(r'(\d+)', count_str)
        if match:
            return int(match.group(1))
        return None

    def get_nested_value(self, data: Dict, key_path: str) -> Any:
        """Get value from nested dictionary using dot notation"""
        keys = key_path.split('.')
        value = data
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None
        return value

    def normalize_images(self, images_data: Any) -> List[str]:
        """Normalize image data to list of URLs"""
        if not images_data:
            return []
        
        if isinstance(images_data, str):
            return [images_data]
        elif isinstance(images_data, list):
            image_urls = []
            for img in images_data:
                if isinstance(img, str):
                    image_urls.append(img)
                elif isinstance(img, dict):
                    if 'imageUrl' in img:
                        image_urls.append(img['imageUrl'])
                    elif 'url' in img:
                        image_urls.append(img['url'])
            return image_urls
        elif isinstance(images_data, dict):
            if 'imageUrl' in images_data:
                return [images_data['imageUrl']]
        
        return []

    def normalize_reviews(self, reviews_data: Any) -> List[Dict]:
        """Normalize reviews data to consistent format"""
        if not reviews_data:
            return []
        
        if not isinstance(reviews_data, list):
            return []
        
        normalized_reviews = []
        for review in reviews_data:
            if isinstance(review, dict):
                normalized_review = {
                    'author': review.get('author') or review.get('user'),
                    'rating': self.clean_rating(review.get('rating')),
                    'title': review.get('title'),
                    'text': review.get('text') or review.get('content'),
                    'date': review.get('date')
                }
                normalized_reviews.append(normalized_review)
            elif isinstance(review, str):
                # Handle case where reviews are just text
                normalized_reviews.append({
                    'author': None,
                    'rating': None,
                    'title': None,
                    'text': review,
                    'date': None
                })
        
        return normalized_reviews

    def detect_website(self, data: Dict, file_path: str) -> str:
        """Detect which website the data comes from"""
        file_name = os.path.basename(file_path).lower()
        
        # Check file name for website indicators
        website_indicators = {
            'amazon': ['amazon'],
            'aliexpress': ['aliexpress'],
            'alibaba': ['alibaba'],
            'argos': ['argos'],
            'bq': ['bq', 'b&q'],
            'beautybay': ['beautybay', 'bautybay'],
            'boohoo': ['boohoo', 'boho'],
            'debenhams': ['debenhams'],
            'ebay': ['ebay'],
            'farfetch': ['farfetch'],
            'gymshark': ['gymshark'],
            'made': ['made'],
            'next': ['next'],
            'very': ['very'],
            'zalando': ['zalando'],
            'shopify': ['shopify', 'shop.', '.com', '.co.uk', '.org']
        }
        
        for website, indicators in website_indicators.items():
            for indicator in indicators:
                if indicator in file_name:
                    return website
        
        # Check data structure for website-specific fields
        if 'asin' in data:
            return 'amazon'
        elif 'legacy_item_id' in data or 'item_id' in data:
            return 'ebay'
        elif 'store' in data and ('aliexpress' in str(data.get('link', '')) or 'aliexpress' in str(data.get('url', ''))):
            return 'aliexpress'
        elif 'product_description_table' in data:
            return 'alibaba'
        elif 'handle' in data or 'vendor' in data or 'product_type' in data:
            return 'shopify'
        
        return 'unknown'

    def normalize_product(self, data: Dict, website: str) -> Dict:
        """Normalize a single product's data"""
        normalized = self.normalized_schema.copy()
        normalized['source_website'] = website
        normalized['normalized_at'] = datetime.now().isoformat()
        
        if website not in self.field_mappings:
            logger.warning(f"No mapping found for website: {website}")
            return normalized
        
        mapping = self.field_mappings[website]
        
        # Map fields based on website-specific mapping
        for target_field, source_fields in mapping.items():
            for source_field in source_fields:
                value = self.get_nested_value(data, source_field)
                if value:
                    normalized[target_field] = value
                    break
        
        # Apply data cleaning and transformation
        if normalized['price']:
            price_data = self.clean_price(str(normalized['price']))
            normalized['price'] = price_data['price']
            if not normalized['currency']:
                normalized['currency'] = price_data['currency']
        
        if normalized['original_price']:
            original_price_data = self.clean_price(str(normalized['original_price']))
            normalized['original_price'] = original_price_data['price']
        
        # Calculate discount percentage
        if normalized['price'] and normalized['original_price']:
            try:
                discount = ((normalized['original_price'] - normalized['price']) / normalized['original_price']) * 100
                normalized['discount_percentage'] = round(discount, 2)
            except (TypeError, ZeroDivisionError):
                pass
        
        # Clean rating
        if normalized['rating']:
            normalized['rating'] = self.clean_rating(normalized['rating'])
        
        # Clean rating count
        if normalized['rating_count']:
            normalized['rating_count'] = self.clean_rating_count(normalized['rating_count'])
        
        # Normalize images
        if normalized['images']:
            normalized['images'] = self.normalize_images(normalized['images'])
        
        # Normalize reviews
        if normalized['reviews']:
            normalized['reviews'] = self.normalize_reviews(normalized['reviews'])
        
        # Handle category (can be string or list)
        if normalized['category'] and isinstance(normalized['category'], list):
            if len(normalized['category']) > 0:
                normalized['category'] = normalized['category'][0]
                if len(normalized['category']) > 1:
                    normalized['subcategory'] = normalized['category'][1]
        
        # Clean up None values and empty strings
        for key, value in normalized.items():
            if value == 'N/A' or value == '' or value == []:
                normalized[key] = None
        
        return normalized

    def process_file(self, file_path: str) -> List[Dict]:
        """Process a single JSON file"""
        try:
            logger.info(f"Attempting to process file: {file_path}")
            
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            logger.info(f"Loaded data type: {type(data)}")
            
            # Handle different data structures
            products_data = []
            if isinstance(data, list):
                products_data = data
            elif isinstance(data, dict):
                # Check for common nested structures
                if 'products' in data:
                    # Shopify structure: {"products": [...]}
                    products_data = data['products']
                elif 'items' in data:
                    # eBay structure: {"items": [...]}
                    products_data = data['items']
                elif any(key in data for key in ['title', 'name', 'product_name', 'asin']):
                    # Single product
                    products_data = [data]
                else:
                    # Look for nested arrays that might contain products
                    for key, value in data.items():
                        if isinstance(value, list) and value and isinstance(value[0], dict):
                            # Check if the first item looks like a product
                            first_item = value[0]
                            if any(field in first_item for field in ['title', 'name', 'asin', 'product_name']):
                                products_data.extend(value)
                    
                    # If still no products found, treat as single product
                    if not products_data:
                        products_data = [data]
            
            if not products_data:
                logger.warning(f"No valid product data found in {file_path}")
                return []
            
            # Skip if this looks like already normalized data
            if products_data and isinstance(products_data[0], dict) and 'normalized_at' in products_data[0]:
                logger.info(f"Skipping already normalized file: {file_path}")
                return []
            
            website = self.detect_website(products_data[0] if products_data else {}, file_path)
            logger.info(f"Processing {len(products_data)} products from {website} ({file_path})")
            
            normalized_products = []
            for i, product in enumerate(products_data):
                if isinstance(product, dict):
                    try:
                        normalized_product = self.normalize_product(product, website)
                        normalized_products.append(normalized_product)
                    except Exception as e:
                        logger.warning(f"Error normalizing product {i+1} in {file_path}: {str(e)}")
                        continue
            
            logger.info(f"Successfully normalized {len(normalized_products)} products from {file_path}")
            return normalized_products
            
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error in file {file_path}: {str(e)}")
            return []
        except Exception as e:
            logger.error(f"Error processing file {file_path}: {str(e)}")
            return []

    def process_directory(self, input_dir: str, output_file: str):
        """Process all JSON files in a directory"""
        all_normalized_products = []
        files_processed = 0
        
        logger.info(f"Starting to process directory: {os.path.abspath(input_dir)}")
        
        if not os.path.exists(input_dir):
            logger.error(f"Input directory does not exist: {input_dir}")
            return
        
        # Walk through all subdirectories
        for root, dirs, files in os.walk(input_dir):
            logger.info(f"Checking directory: {root}")
            for file in files:
                if file.endswith('.json'):
                    file_path = os.path.join(root, file)
                    logger.info(f"Found JSON file: {file_path}")
                    normalized_products = self.process_file(file_path)
                    all_normalized_products.extend(normalized_products)
                    files_processed += 1
        
        logger.info(f"Processed {files_processed} JSON files")
        
        if not all_normalized_products:
            logger.warning("No products were normalized. Check if JSON files exist and contain valid data.")
        
        # Save normalized data
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(all_normalized_products, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Normalized {len(all_normalized_products)} products saved to {output_file}")
        
        # Generate summary report
        self.generate_summary_report(all_normalized_products, output_file.replace('.json', '_summary.txt'))

    def generate_summary_report(self, products: List[Dict], output_file: str):
        """Generate a summary report of the normalized data"""
        websites = {}
        total_products = len(products)
        
        for product in products:
            website = product.get('source_website', 'unknown')
            if website not in websites:
                websites[website] = {
                    'count': 0,
                    'with_price': 0,
                    'with_rating': 0,
                    'with_images': 0,
                    'with_reviews': 0
                }
            
            websites[website]['count'] += 1
            if product.get('price'):
                websites[website]['with_price'] += 1
            if product.get('rating'):
                websites[website]['with_rating'] += 1
            if product.get('images'):
                websites[website]['with_images'] += 1
            if product.get('reviews'):
                websites[website]['with_reviews'] += 1
        
        with open(output_file, 'w') as f:
            f.write(f"Product Data Normalization Summary\n")
            f.write(f"{'='*50}\n\n")
            f.write(f"Total Products Processed: {total_products}\n\n")
            
            for website, stats in websites.items():
                f.write(f"{website.upper()}:\n")
                f.write(f"  Total Products: {stats['count']}\n")
                f.write(f"  With Price: {stats['with_price']} ({stats['with_price']/stats['count']*100:.1f}%)\n")
                f.write(f"  With Rating: {stats['with_rating']} ({stats['with_rating']/stats['count']*100:.1f}%)\n")
                f.write(f"  With Images: {stats['with_images']} ({stats['with_images']/stats['count']*100:.1f}%)\n")
                f.write(f"  With Reviews: {stats['with_reviews']} ({stats['with_reviews']/stats['count']*100:.1f}%)\n\n")

def main():
    """Main function to run the normalization process"""
    # Configuration - try multiple possible paths
    possible_paths = [
        "gitData/products_data",
        "products_data", 
        ".",  # current directory
        "gitData"
    ]
    
    INPUT_DIRECTORY = None
    for path in possible_paths:
        if os.path.exists(path):
            # Check if it contains JSON files
            json_files = []
            for root, dirs, files in os.walk(path):
                json_files.extend([f for f in files if f.endswith('.json')])
            
            if json_files:
                INPUT_DIRECTORY = path
                print(f"📁 Found {len(json_files)} JSON files in: {os.path.abspath(path)}")
                break
    
    if not INPUT_DIRECTORY:
        print("❌ No directory with JSON files found. Please check your file structure.")
        print("Looking for directories with these patterns:")
        for path in possible_paths:
            print(f"  - {os.path.abspath(path)} {'✅' if os.path.exists(path) else '❌'}")
        return
    
    OUTPUT_FILE = "normalized_data/all_products_normalized.json"
    
    # Initialize normalizer
    normalizer = ProductDataNormalizer()
    
    # Process all files
    normalizer.process_directory(INPUT_DIRECTORY, OUTPUT_FILE)
    
    print(f"✅ Data normalization complete!")
    print(f"📊 Normalized data saved to: {OUTPUT_FILE}")
    print(f"📋 Summary report saved to: {OUTPUT_FILE.replace('.json', '_summary.txt')}")

if __name__ == "__main__":
    main()