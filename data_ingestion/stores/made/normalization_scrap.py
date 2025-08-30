#!/usr/bin/env python3
"""
E-commerce Data Normalization Script
====================================
Normalizes scraped product data from multiple websites into a unified schema.
Handles data cleaning, validation, and batch processing.
"""

import json
import re
import os
import csv
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, asdict
from urllib.parse import urlparse
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class NormalizedProduct:
    """Standardized product schema"""
    # Core identifiers
    id: Optional[str] = None
    sku: Optional[str] = None
    asin: Optional[str] = None
    
    # Basic info
    title: str = ""
    description: str = ""
    brand: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    
    # Pricing
    current_price: Optional[float] = None
    original_price: Optional[float] = None
    currency: str = "GBP"
    discount_percentage: Optional[float] = None
    
    # Reviews & ratings
    rating: Optional[float] = None
    rating_count: Optional[int] = None
    review_count: Optional[int] = None
    
    # Availability
    stock_status: Optional[str] = None
    availability: Optional[str] = None
    
    # Media
    main_image_url: Optional[str] = None
    additional_images: List[str] = None
    
    # URLs
    product_url: str = ""
    source_website: str = ""
    
    # Metadata
    scraped_at: Optional[str] = None
    normalized_at: str = ""
    
    # Raw data preservation
    raw_attributes: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.additional_images is None:
            self.additional_images = []
        if self.raw_attributes is None:
            self.raw_attributes = {}
        if not self.normalized_at:
            self.normalized_at = datetime.now(timezone.utc).isoformat()


class DataNormalizer:
    """Main class for normalizing e-commerce data from different sources"""
    
    def __init__(self):
        self.website_mappings = {
            'amazon': self._normalize_amazon,
            'alibaba': self._normalize_alibaba,
            'aliexpress': self._normalize_aliexpress,
            'argos': self._normalize_argos,
            'diy.com': self._normalize_bq,
            'beautybay': self._normalize_beautybay,
            'boohoo': self._normalize_boohoo,
            'debenhams': self._normalize_debenhams,
            'ebay': self._normalize_ebay,
            'farfetch': self._normalize_farfetch,
            'gymshark': self._normalize_gymshark,
            'made': self._normalize_made,
            'next': self._normalize_next,
            'very': self._normalize_very,
            'zalando': self._normalize_zalando,
            'shopify': self._normalize_shopify
        }
    
    # =============================================================================
    # MAIN PROCESSING METHODS
    # =============================================================================
    
    def normalize_batch(self, input_files: List[str], output_file: str = None) -> List[Dict]:
        """Normalize multiple JSON files and return standardized data"""
        all_normalized_products = []
        
        for file_path in input_files:
            try:
                logger.info(f"Processing file: {file_path}")
                products = self._load_json_file(file_path)
                website = self._detect_website(file_path, products)
                
                if website in self.website_mappings:
                    normalized = self._normalize_products(products, website)
                    all_normalized_products.extend(normalized)
                    logger.info(f"Normalized {len(normalized)} products from {website}")
                else:
                    logger.warning(f"No mapping found for website: {website}")
                    
            except Exception as e:
                logger.error(f"Error processing {file_path}: {str(e)}")
                continue
        
        # Save to files if specified
        if output_file:
            # Save JSON
            self._save_to_json(all_normalized_products, output_file)
            
            # Save CSV
            csv_file = output_file.replace('.json', '.csv')
            self._save_to_csv(all_normalized_products, csv_file)
            
        return all_normalized_products
    
    def _load_json_file(self, file_path: str) -> Union[List[Dict], Dict]:
        """Load JSON data from file"""
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Handle both single objects and arrays
        if isinstance(data, dict):
            return [data]
        return data
    
    def _normalize_products(self, products: List[Dict], website: str) -> List[Dict]:
        """Normalize a list of products for a specific website"""
        normalized_products = []
        
        for product in products:
            try:
                normalized = self.website_mappings[website](product)
                
                # Apply final cleaning pass
                cleaned_normalized = self._clean_product_data(normalized)
                
                # Only include products with meaningful data
                if cleaned_normalized.title.strip():  # Must have a title
                    normalized_products.append(asdict(cleaned_normalized))
                else:
                    logger.warning(f"Skipping product with empty title from {website}")
                    
            except Exception as e:
                logger.error(f"Error normalizing product from {website}: {str(e)}")
                continue
                
        return normalized_products
    
    def _save_to_json(self, data: List[Dict], output_file: str):
        """Save normalized data to JSON file"""
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved {len(data)} normalized products to {output_file}")
        except Exception as e:
            logger.error(f"Error saving to JSON file: {str(e)}")
    
    def _save_to_csv(self, data: List[Dict], output_file: str):
        """Save normalized data to CSV file"""
        if not data:
            logger.warning("No data to save to CSV")
            return
        
        try:
            # Define CSV columns (excluding complex fields)
            csv_columns = [
                'id', 'sku', 'asin', 'title', 'description', 'brand', 'category', 'subcategory',
                'current_price', 'original_price', 'currency', 'discount_percentage',
                'rating', 'rating_count', 'review_count', 'stock_status', 'availability',
                'main_image_url', 'product_url', 'source_website', 'scraped_at', 'normalized_at'
            ]
            
            with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=csv_columns)
                writer.writeheader()
                
                for product in data:
                    # Create a flattened row for CSV (exclude complex fields like raw_attributes and additional_images)
                    csv_row = {}
                    for col in csv_columns:
                        value = product.get(col)
                        
                        # Handle special formatting for CSV
                        if isinstance(value, list):
                            # Convert lists to pipe-separated strings
                            csv_row[col] = '|'.join(str(item) for item in value) if value else ''
                        elif value is None:
                            csv_row[col] = ''
                        else:
                            csv_row[col] = str(value)
                    
                    writer.writerow(csv_row)
            
            logger.info(f"Saved {len(data)} normalized products to {output_file}")
            
        except Exception as e:
            logger.error(f"Error saving to CSV file: {str(e)}")
    
    def _save_to_excel(self, data: List[Dict], output_file: str):
        """Save normalized data to Excel file with multiple sheets"""
        try:
            import pandas as pd
            
            # Main products sheet
            main_df = self._prepare_dataframe_for_export(data)
            
            # Create Excel writer
            with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
                # Main products sheet
                main_df.to_excel(writer, sheet_name='Products', index=False)
                
                # Summary sheet
                summary_df = self._create_summary_dataframe(data)
                summary_df.to_excel(writer, sheet_name='Summary', index=False)
                
                # Website breakdown sheet
                website_df = self._create_website_breakdown_dataframe(data)
                website_df.to_excel(writer, sheet_name='By_Website', index=False)
            
            logger.info(f"Saved {len(data)} normalized products to {output_file}")
            
        except ImportError:
            logger.warning("pandas not installed. Skipping Excel export. Install with: pip install pandas openpyxl")
        except Exception as e:
            logger.error(f"Error saving to Excel file: {str(e)}")
    
    def _prepare_dataframe_for_export(self, data: List[Dict]) -> 'pd.DataFrame':
        """Prepare data for export by flattening complex fields"""
        import pandas as pd
        
        export_data = []
        for product in data:
            row = product.copy()
            
            # Flatten additional_images to pipe-separated string
            if 'additional_images' in row and isinstance(row['additional_images'], list):
                row['additional_images'] = '|'.join(row['additional_images']) if row['additional_images'] else ''
            
            # Remove raw_attributes for cleaner export
            if 'raw_attributes' in row:
                del row['raw_attributes']
            
            export_data.append(row)
        
        return pd.DataFrame(export_data)
    
    def _create_summary_dataframe(self, data: List[Dict]) -> 'pd.DataFrame':
        """Create summary statistics dataframe"""
        import pandas as pd
        
        summary_stats = {
            'Total Products': len(data),
            'Products with Prices': len([p for p in data if p.get('current_price')]),
            'Products with Ratings': len([p for p in data if p.get('rating')]),
            'Products with Reviews': len([p for p in data if p.get('review_count', 0) > 0]),
            'Products with Images': len([p for p in data if p.get('main_image_url')]),
            'Average Price (GBP)': round(sum(p.get('current_price', 0) for p in data if p.get('current_price') and p.get('currency') == 'GBP') / max(len([p for p in data if p.get('current_price') and p.get('currency') == 'GBP']), 1), 2),
            'Average Rating': round(sum(p.get('rating', 0) for p in data if p.get('rating')) / max(len([p for p in data if p.get('rating')]), 1), 2)
        }
        
        return pd.DataFrame(list(summary_stats.items()), columns=['Metric', 'Value'])
    
    def _create_website_breakdown_dataframe(self, data: List[Dict]) -> 'pd.DataFrame':
        """Create website breakdown dataframe"""
        import pandas as pd
        
        websites = {}
        for product in data:
            website = product.get('source_website', 'unknown')
            if website not in websites:
                websites[website] = {
                    'website': website,
                    'product_count': 0,
                    'avg_price': 0,
                    'avg_rating': 0,
                    'products_with_reviews': 0
                }
            
            websites[website]['product_count'] += 1
            
            if product.get('current_price'):
                websites[website]['avg_price'] += product['current_price']
            
            if product.get('rating'):
                websites[website]['avg_rating'] += product['rating']
            
            if product.get('review_count', 0) > 0:
                websites[website]['products_with_reviews'] += 1
        
        # Calculate averages
        for website_data in websites.values():
            count = website_data['product_count']
            if count > 0:
                website_data['avg_price'] = round(website_data['avg_price'] / count, 2)
                website_data['avg_rating'] = round(website_data['avg_rating'] / count, 2)
        
        return pd.DataFrame(list(websites.values()))
    
    # =============================================================================
    # WEBSITE DETECTION
    # =============================================================================
    
    def _detect_website(self, file_path: str, products: List[Dict]) -> str:
        """Detect website from file path or product data"""
        file_name = os.path.basename(file_path).lower()
        directory_name = os.path.basename(os.path.dirname(file_path)).lower()
        
        # Check both file name and directory patterns
        website_patterns = {
            'amazon': ['amazon'],
            'alibaba': ['alibaba'],
            'aliexpress': ['aliexpress'],
            'argos': ['argos'],
            'diy.com': ['bq', 'b&q'],
            'beautybay': ['beautybay', 'beauty_bay'],
            'boohoo': ['boohoo', 'boho'],
            'debenhams': ['debenhams'],
            'ebay': ['ebay'],
            'farfetch': ['farfetch'],
            'gymshark': ['gymshark'],
            'made': ['made'],
            'next': ['next'],
            'very': ['very'],
            'zalando': ['zalando'],
            'shopify': ['shopify']
        }
        
        for website, patterns in website_patterns.items():
            if any(pattern in file_name for pattern in patterns) or any(pattern in directory_name for pattern in patterns):
                return website
        
        # Try to detect from product URLs
        if products and isinstance(products, list) and len(products) > 0:
            sample_product = products[0]
            url_fields = ['product_url', 'url', 'item_web_url']
            
            for field in url_fields:
                if field in sample_product and sample_product[field]:
                    domain = urlparse(sample_product[field]).netloc.lower()
                    if 'amazon' in domain:
                        return 'amazon'
                    elif 'alibaba' in domain:
                        return 'alibaba'
                    elif 'aliexpress' in domain:
                        return 'aliexpress'
                    elif 'argos' in domain:
                        return 'argos'
                    elif 'diy.com' in domain:
                        return 'diy.com'
                    elif 'beautybay' in domain:
                        return 'beautybay'
                    elif 'boohoo' in domain:
                        return 'boohoo'
                    elif 'debenhams' in domain:
                        return 'debenhams'
                    elif 'ebay' in domain:
                        return 'ebay'
                    elif 'farfetch' in domain:
                        return 'farfetch'
                    elif 'gymshark' in domain:
                        return 'gymshark'
                    elif 'made.com' in domain:
                        return 'made'
                    elif 'next.co.uk' in domain:
                        return 'next'
                    elif 'very.co.uk' in domain:
                        return 'very'
                    elif 'zalando' in domain:
                        return 'zalando'
        
        return 'unknown'
    
    # =============================================================================
    # DATA CLEANING UTILITIES
    # =============================================================================
    
    def _clean_string(self, text: Union[str, None]) -> Optional[str]:
        """Clean and validate string fields"""
        if not text or text == 'N/A' or text == 'null' or text == 'None':
            return None
        
        # Convert to string and strip whitespace
        clean_text = str(text).strip()
        
        # Return None if empty after cleaning
        if not clean_text or clean_text.lower() in ['n/a', 'null', 'none', 'undefined']:
            return None
            
        return clean_text
    
    def _clean_price(self, price_str: Union[str, float, int]) -> Optional[float]:
        """Extract numeric price from various price formats"""
        if not price_str:
            return None
        
        if isinstance(price_str, (int, float)):
            return float(price_str)
        
        # Remove currency symbols and extract numbers
        clean_str = re.sub(r'[^\d.,]', '', str(price_str))
        
        # Handle different decimal separators
        if ',' in clean_str and '.' in clean_str:
            # Assume comma is thousands separator
            clean_str = clean_str.replace(',', '')
        elif ',' in clean_str:
            # Could be decimal separator (European format)
            parts = clean_str.split(',')
            if len(parts) == 2 and len(parts[1]) <= 2:
                clean_str = clean_str.replace(',', '.')
            else:
                clean_str = clean_str.replace(',', '')
        
        try:
            return float(clean_str)
        except ValueError:
            return None
    
    def _clean_rating(self, rating_str: Union[str, float, int]) -> Optional[float]:
        """Extract numeric rating from various rating formats"""
        if not rating_str or rating_str == 'N/A':
            return None
        
        if isinstance(rating_str, (int, float)):
            return float(rating_str)
        
        # Extract rating from strings like "4.5 out of 5 stars"
        rating_match = re.search(r'(\d+\.?\d*)', str(rating_str))
        if rating_match:
            return float(rating_match.group(1))
        
        return None
    
    def _clean_rating_count(self, count_str: Union[str, int]) -> Optional[int]:
        """Extract numeric count from various count formats"""
        if not count_str:
            return None
        
        if isinstance(count_str, int):
            return count_str
        
        # Remove commas and extract numbers
        clean_str = re.sub(r'[^\d]', '', str(count_str))
        
        try:
            return int(clean_str) if clean_str else None
        except ValueError:
            return None
    
    def _clean_reviews(self, reviews: Union[List[Dict], None]) -> List[Dict]:
        """Clean review data by removing null/empty reviews"""
        if not reviews or not isinstance(reviews, list):
            return []
        
        cleaned_reviews = []
        for review in reviews:
            if not isinstance(review, dict):
                continue
                
            # Clean individual review fields
            cleaned_review = {}
            
            # Clean review text/content
            text_fields = ['text', 'content', 'comment', 'review', 'body']
            review_text = None
            for field in text_fields:
                if field in review and review[field]:
                    review_text = self._clean_string(review[field])
                    if review_text:
                        break
            
            # Clean review title
            title = self._clean_string(review.get('title'))
            
            # Clean author
            author = self._clean_string(review.get('author') or review.get('user') or review.get('reviewer'))
            
            # Clean date
            date = self._clean_string(review.get('date') or review.get('created_at'))
            
            # Clean rating
            rating = self._clean_rating(review.get('rating') or review.get('score'))
            
            # Only include review if it has MEANINGFUL content
            # Must have either text content, title, or valid rating
            has_content = bool(review_text) or bool(title)
            has_rating = rating is not None and rating > 0
            
            if has_content or has_rating:
                cleaned_review = {
                    'text': review_text,
                    'title': title,
                    'author': author,
                    'date': date,
                    'rating': rating
                }
                
                # Remove None values from the review
                cleaned_review = {k: v for k, v in cleaned_review.items() if v is not None}
                
                # Only add if there's actual meaningful content
                if len(cleaned_review) > 0:
                    cleaned_reviews.append(cleaned_review)
        
        return cleaned_reviews
    
    def _clean_images(self, images: Union[List[str], str, None]) -> List[str]:
        """Clean image URLs by removing null/empty/invalid URLs"""
        if not images:
            return []
        
        if isinstance(images, str):
            clean_url = self._clean_string(images)
            return [clean_url] if clean_url and self._is_valid_url(clean_url) else []
        
        if isinstance(images, list):
            cleaned_images = []
            for img in images:
                if isinstance(img, dict) and 'imageUrl' in img:
                    img_url = self._clean_string(img['imageUrl'])
                elif isinstance(img, str):
                    img_url = self._clean_string(img)
                else:
                    continue
                    
                if img_url and self._is_valid_url(img_url):
                    cleaned_images.append(img_url)
            
            return cleaned_images
        
        return []
    
    def _is_valid_url(self, url: str) -> bool:
        """Check if URL is valid"""
        if not url:
            return False
        
        # Basic URL validation
        url_pattern = re.compile(
            r'^https?://'  # http:// or https://
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
            r'localhost|'  # localhost...
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
            r'(?::\d+)?'  # optional port
            r'(?:/?|[/?]\S+)$', re.IGNORECASE)
        
        return bool(url_pattern.match(url))
    
    def _extract_images(self, image_data: Any) -> tuple:
        """Extract main image and additional images from various formats"""
        main_image = None
        additional_images = []
        
        if isinstance(image_data, str):
            clean_url = self._clean_string(image_data)
            if clean_url and self._is_valid_url(clean_url):
                main_image = clean_url
        elif isinstance(image_data, list):
            cleaned_images = self._clean_images(image_data)
            if cleaned_images:
                main_image = cleaned_images[0]
                additional_images = cleaned_images[1:] if len(cleaned_images) > 1 else []
        elif isinstance(image_data, dict):
            if 'imageUrl' in image_data:
                clean_url = self._clean_string(image_data['imageUrl'])
                if clean_url and self._is_valid_url(clean_url):
                    main_image = clean_url
        
        return main_image, additional_images
    
    def _clean_product_data(self, product: NormalizedProduct) -> NormalizedProduct:
        """Final cleaning pass for the normalized product"""
        # Clean string fields
        product.title = self._clean_string(product.title) or ""
        product.description = self._clean_string(product.description) or ""
        product.brand = self._clean_string(product.brand)
        product.category = self._clean_string(product.category)
        product.subcategory = self._clean_string(product.subcategory)
        product.stock_status = self._clean_string(product.stock_status)
        product.availability = self._clean_string(product.availability)
        product.main_image_url = self._clean_string(product.main_image_url)
        product.product_url = self._clean_string(product.product_url) or ""
        product.source_website = self._clean_string(product.source_website) or ""
        
        # Validate main image URL
        if product.main_image_url and not self._is_valid_url(product.main_image_url):
            product.main_image_url = None
        
        # Clean additional images
        product.additional_images = self._clean_images(product.additional_images)
        
        # Validate numeric fields
        if product.current_price is not None and product.current_price <= 0:
            product.current_price = None
        
        if product.original_price is not None and product.original_price <= 0:
            product.original_price = None
        
        if product.rating is not None and (product.rating < 0 or product.rating > 5):
            product.rating = None
        
        if product.rating_count is not None and product.rating_count < 0:
            product.rating_count = None
        
        if product.review_count is not None and product.review_count < 0:
            product.review_count = None
        
        # Calculate discount if both prices available
        if product.current_price and product.original_price and product.original_price > product.current_price:
            product.discount_percentage = round(
                ((product.original_price - product.current_price) / product.original_price) * 100, 2
            )
        
        # Clean raw_attributes to remove null/empty data pollution
        if product.raw_attributes:
            product.raw_attributes = self._clean_raw_attributes(product.raw_attributes)
        
        return product
    
    def _clean_raw_attributes(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Clean raw attributes by removing or simplifying null/empty data"""
        cleaned_raw = {}
        
        for key, value in raw_data.items():
            if key == 'reviews':
                # Clean reviews in raw data
                cleaned_reviews = self._clean_reviews(value)
                if cleaned_reviews:
                    cleaned_raw[key] = cleaned_reviews
                else:
                    cleaned_raw[key] = None  # Set to null instead of empty array
            elif key == 'images' and isinstance(value, list):
                # Clean image arrays
                cleaned_images = self._clean_images(value)
                if cleaned_images:
                    cleaned_raw[key] = cleaned_images
                else:
                    cleaned_raw[key] = None
            elif isinstance(value, list) and all(self._is_empty_object(item) for item in value):
                # Handle other arrays of empty objects
                cleaned_raw[key] = None
            elif not self._is_empty_value(value):
                # Keep non-empty values
                cleaned_raw[key] = value
            # Skip completely empty/null values
        
        return cleaned_raw
    
    def _is_empty_object(self, obj: Any) -> bool:
        """Check if an object is empty (all values are null/empty)"""
        if not isinstance(obj, dict):
            return False
        
        for value in obj.values():
            if not self._is_empty_value(value):
                return False
        
        return True
    
    def _is_empty_value(self, value: Any) -> bool:
        """Check if a value is considered empty/null"""
        if value is None:
            return True
        if isinstance(value, str) and (not value.strip() or value.lower() in ['null', 'none', 'n/a', 'undefined']):
            return True
        if isinstance(value, list) and len(value) == 0:
            return True
        if isinstance(value, dict) and len(value) == 0:
            return True
        
        return False
    
    def _extract_description_from_table(self, table: Dict) -> str:
        """Extract description from product description table"""
        if not table:
            return ""
        
        description_parts = []
        for key, value in table.items():
            if key and value:
                description_parts.append(f"{key}: {value}")
        
        return "; ".join(description_parts)
    
    # =============================================================================
    # WEBSITE-SPECIFIC NORMALIZATION METHODS
    # =============================================================================
    
    def _normalize_amazon(self, product: Dict) -> NormalizedProduct:
        """Normalize Amazon product data"""
        main_image, additional_images = self._extract_images(product.get('image_url'))
        
        return NormalizedProduct(
            id=product.get('asin'),
            asin=product.get('asin'),
            title=product.get('title', ''),
            description=product.get('description', ''),
            category=product.get('category'),
            current_price=self._clean_price(product.get('price')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            rating_count=self._clean_rating_count(product.get('rating_count')),
            main_image_url=main_image,
            additional_images=additional_images,
            product_url=product.get('product_url', ''),
            source_website='amazon',
            scraped_at=product.get('scraped_at'),
            raw_attributes=product
        )
    
    def _normalize_alibaba(self, product: Dict) -> NormalizedProduct:
        """Normalize Alibaba product data"""
        return NormalizedProduct(
            title=product.get('title', ''),
            description=self._extract_description_from_table(product.get('product_description_table', {})),
            rating=self._clean_rating(product.get('rates')),
            product_url=product.get('url', ''),
            source_website='alibaba',
            raw_attributes=product
        )
    
    def _normalize_aliexpress(self, product: Dict) -> NormalizedProduct:
        """Normalize AliExpress product data"""
        return NormalizedProduct(
            title=product.get('title', ''),
            description=product.get('description', ''),
            current_price=self._clean_price(product.get('price')),
            currency='MAD',
            rating=self._clean_rating(product.get('rating')),
            rating_count=self._clean_rating_count(product.get('evaluationCount')),
            stock_status=product.get('itemSold'),
            product_url=product.get('link', ''),
            source_website='aliexpress',
            scraped_at=product.get('timestamp'),
            raw_attributes=product
        )
    
    def _normalize_argos(self, product: Dict) -> NormalizedProduct:
        """Normalize Argos product data"""
        main_image, additional_images = self._extract_images(product.get('image'))
        
        return NormalizedProduct(
            title=product.get('title', ''),
            description=product.get('description', ''),
            current_price=self._clean_price(product.get('price')),
            currency='GBP',
            rating=self._clean_rating(product.get('reviews', {}).get('rating')),
            main_image_url=main_image,
            additional_images=additional_images,
            product_url=product.get('url', ''),
            source_website='argos',
            raw_attributes=product
        )
    
    def _normalize_bq(self, product: Dict) -> NormalizedProduct:
        """Normalize B&Q product data"""
        main_image, additional_images = self._extract_images(product.get('images'))
        
        return NormalizedProduct(
            sku=product.get('sku'),
            title=product.get('title', ''),
            description=product.get('description', ''),
            brand=product.get('Brand'),
            category=product.get('category'),
            current_price=self._clean_price(product.get('price')),
            original_price=self._clean_price(product.get('oldPrice')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            stock_status=product.get('stock'),
            main_image_url=main_image,
            additional_images=additional_images,
            product_url=product.get('url', ''),
            source_website='diy.com',
            scraped_at=product.get('timestamp'),
            raw_attributes=product
        )
    
    def _normalize_beautybay(self, product: Dict) -> NormalizedProduct:
        """Normalize Beauty Bay product data"""
        cleaned_reviews = self._clean_reviews(product.get('reviews', []))
        
        return NormalizedProduct(
            title=self._clean_string(product.get('title', '')),
            description=self._clean_string(product.get('description', '')),
            brand=self._clean_string(product.get('brand')),
            category=self._clean_string(product.get('category')),
            rating=self._clean_rating(product.get('rating')),
            review_count=len(cleaned_reviews),
            product_url=self._clean_string(product.get('url', '')),
            source_website='beautybay',
            scraped_at=self._clean_string(product.get('created_at')),
            raw_attributes=product
        )
    
    def _normalize_boohoo(self, product: Dict) -> NormalizedProduct:
        """Normalize Boohoo product data"""
        main_image, additional_images = self._extract_images(product.get('image'))
        
        return NormalizedProduct(
            title=product.get('title', ''),
            description=product.get('description', ''),
            current_price=self._clean_price(product.get('price')),
            currency='EUR',
            main_image_url=main_image,
            additional_images=additional_images,
            product_url=product.get('url', ''),
            source_website='boohoo',
            raw_attributes=product
        )
    
    def _normalize_debenhams(self, product: Dict) -> NormalizedProduct:
        """Normalize Debenhams product data"""
        main_image, additional_images = self._extract_images(product.get('images'))
        
        return NormalizedProduct(
            sku=product.get('sku'),
            title=product.get('title', ''),
            description=product.get('description', ''),
            category=product.get('category'),
            current_price=self._clean_price(product.get('price')),
            original_price=self._clean_price(product.get('oldPrice')),
            currency='GBP',
            main_image_url=main_image,
            additional_images=additional_images,
            product_url=product.get('url', ''),
            source_website='debenhams',
            scraped_at=product.get('timestamp'),
            raw_attributes=product
        )
    
    def _normalize_ebay(self, product: Dict) -> NormalizedProduct:
        """Normalize eBay product data"""
        main_image, additional_images = self._extract_images(product.get('image'))
        if not additional_images:
            additional_images = [img.get('imageUrl', '') for img in product.get('additional_images', [])]
        
        return NormalizedProduct(
            id=product.get('item_id'),
            title=product.get('title', ''),
            description=product.get('short_description', ''),
            category=', '.join([cat.get('categoryName', '') for cat in product.get('categories', [])]),
            current_price=self._clean_price(product.get('price')),
            currency=product.get('currency', 'GBP'),
            stock_status=product.get('condition'),
            main_image_url=main_image,
            additional_images=additional_images,
            product_url=product.get('item_web_url', ''),
            source_website='ebay',
            scraped_at=product.get('item_creation_date'),
            raw_attributes=product
        )
    
    def _normalize_farfetch(self, product: Dict) -> NormalizedProduct:
        """Normalize Farfetch product data"""
        return NormalizedProduct(
            title=product.get('title', ''),
            description=product.get('description', ''),
            current_price=self._clean_price(product.get('price')),
            original_price=self._clean_price(product.get('regular_price')),
            currency='GBP',
            product_url=product.get('url', ''),
            source_website='farfetch',
            scraped_at=product.get('created_at'),
            raw_attributes=product
        )
    
    def _normalize_gymshark(self, product: Dict) -> NormalizedProduct:
        """Normalize Gymshark product data"""
        cleaned_reviews = self._clean_reviews(product.get('reviews', []))
        
        return NormalizedProduct(
            title=self._clean_string(product.get('title', '')),
            description=self._clean_string(product.get('description', '')),
            current_price=self._clean_price(product.get('final_price')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            review_count=len(cleaned_reviews),
            stock_status=self._clean_string(product.get('status')),
            product_url=self._clean_string(product.get('url', '')),
            source_website='gymshark',
            scraped_at=self._clean_string(product.get('created_at')),
            raw_attributes=product
        )
    
    def _normalize_made(self, product: Dict) -> NormalizedProduct:
        """Normalize Made.com product data"""
        return NormalizedProduct(
            title=product.get('title', ''),
            description=product.get('description', ''),
            current_price=self._clean_price(product.get('final_price')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            stock_status=product.get('status'),
            product_url=product.get('url', ''),
            source_website='made',
            scraped_at=product.get('created_at'),
            raw_attributes=product
        )
    
    def _normalize_next(self, product: Dict) -> NormalizedProduct:
        """Normalize Next product data"""
        cleaned_reviews = self._clean_reviews(product.get('reviews', []))
        
        return NormalizedProduct(
            title=self._clean_string(product.get('title', '')),
            description=self._clean_string(product.get('description', '')),
            current_price=self._clean_price(product.get('price')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            review_count=len(cleaned_reviews),  # Now uses cleaned reviews count
            product_url=self._clean_string(product.get('url', '')),
            source_website='next',
            scraped_at=self._clean_string(product.get('created_at')),
            raw_attributes=product
        )
    
    def _normalize_very(self, product: Dict) -> NormalizedProduct:
        """Normalize Very product data"""
        cleaned_reviews = self._clean_reviews(product.get('reviews', []))
        
        return NormalizedProduct(
            title=self._clean_string(product.get('title', '')),
            description=self._clean_string(product.get('description', '')),
            brand=self._clean_string(product.get('brand')),
            category=self._clean_string(product.get('category')),
            subcategory=self._clean_string(product.get('subcategory')),
            current_price=self._clean_price(product.get('final_price')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            review_count=len(cleaned_reviews),
            product_url=self._clean_string(product.get('url', '')),
            source_website='very',
            scraped_at=self._clean_string(product.get('created_at')),
            raw_attributes=product
        )
    
    def _normalize_zalando(self, product: Dict) -> NormalizedProduct:
        """Normalize Zalando product data"""
        cleaned_reviews = self._clean_reviews(product.get('reviews', []))
        
        return NormalizedProduct(
            title=self._clean_string(product.get('title', '')),
            description=self._clean_string(product.get('details', '')),
            current_price=self._clean_price(product.get('price')),
            currency='GBP',
            rating=self._clean_rating(product.get('rating')),
            review_count=len(cleaned_reviews),
            product_url=self._clean_string(product.get('url', '')),
            source_website='zalando',
            scraped_at=self._clean_string(product.get('created_at')),
            raw_attributes=product
        )
    
    def _normalize_shopify(self, product: Dict) -> NormalizedProduct:
        """Normalize Shopify product data"""
        return NormalizedProduct(
            title=product.get('title', ''),
            description=product.get('description', ''),
            current_price=self._clean_price(product.get('price')),
            currency='USD',  # Default, can be updated based on actual data
            product_url=product.get('url', ''),
            source_website='shopify',
            scraped_at=product.get('created_at'),
            raw_attributes=product
        )


# =============================================================================
# MAIN EXECUTION
# =============================================================================

def main():
    """Main function to run the normalization script"""
    import glob
    
    # Initialize normalizer
    normalizer = DataNormalizer()
    
    # Find all JSON files recursively in current directory and subdirectories
    json_files = glob.glob("**/*.json", recursive=True)
    
    if not json_files:
        logger.warning("No JSON files found in current directory or subdirectories")
        return
    
    logger.info(f"Found {len(json_files)} JSON files to process:")
    for file in json_files:
        logger.info(f"  - {file}")
    
    # Process all files
    normalized_data = normalizer.normalize_batch(
        input_files=json_files,
        output_file="normalized_products.json"
    )
    
    # Create Excel file if pandas is available
    try:
        normalizer._save_to_excel(normalized_data, "normalized_products.xlsx")
    except Exception as e:
        logger.info("Excel export not available. Install pandas and openpyxl for Excel support.")
    
    # Print summary
    websites = {}
    for product in normalized_data:
        website = product.get('source_website', 'unknown')
        websites[website] = websites.get(website, 0) + 1
    
    logger.info("Normalization Summary:")
    logger.info(f"Total products normalized: {len(normalized_data)}")
    logger.info("Files created:")
    logger.info("  - normalized_products.json (JSON format)")
    logger.info("  - normalized_products.csv (CSV format)")
    logger.info("  - normalized_products.xlsx (Excel format, if pandas available)")
    
    for website, count in websites.items():
        logger.info(f"  {website}: {count} products")


if __name__ == "__main__":
    main()