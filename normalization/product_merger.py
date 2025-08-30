#!/usr/bin/env python3
"""
Complete E-commerce Product Data Merger Script
Includes ALL websites and comprehensive field mapping
"""

import json
import os
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
import re

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('product_merger_complete.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class CompleteProductDataMerger:
    def __init__(self):
        self.unified_products = []
        self.stats = {
            'total_processed': 0,
            'successful_merges': 0,
            'errors': 0,
            'websites_processed': {},
            'files_found': 0,
            'files_processed': 0
        }
        
        # Complete website-specific field mappings
        self.field_mappings = {
            'bq': self._map_bq_fields,
            'b&q': self._map_bq_fields,
            'alibaba': self._map_alibaba_fields,
            'aliexpress': self._map_aliexpress_fields,
            'amazon': self._map_amazon_fields,
            'argos': self._map_argos_fields,
            'beautybay': self._map_beautybay_fields,
            'beauty': self._map_beautybay_fields,
            'boohoo': self._map_boohoo_fields,
            'boho': self._map_boohoo_fields,
            'debenhams': self._map_debenhams_fields,
            'ebay': self._map_ebay_fields,
            'farfetch': self._map_farfetch_fields,
            'gymshark': self._map_gymshark_fields,
            'made': self._map_made_fields,
            'next': self._map_next_fields,
            'very': self._map_very_fields,
            'zalando': self._map_zalando_fields
        }
    
    def get_unified_product_template(self) -> Dict[str, Any]:
        """Returns comprehensive unified product template"""
        return {
            # Core Identity
            'title': None,
            'brand': None,
            'sku': None,
            'product_code': None,
            'asin': None,
            'item_id': None,
            'legacy_item_id': None,
            'product_slug': None,
            'epid': None,
            
            # Pricing
            'price': None,
            'final_price': None,
            'old_price': None,
            'regular_price': None,
            'price_savings': None,
            'currency': None,
            'unit_price': None,
            'unit_pricing_measure': None,
            'marketing_price': None,
            'current_bid_price': None,
            
            # URLs and Navigation
            'url': None,
            'link': None,
            'product_url': None,
            'item_web_url': None,
            'item_href': None,
            'item_group_href': None,
            'category_url': None,
            'section_url': None,
            
            # Visual Content
            'image': None,
            'image_url': None,
            'images': [],
            'additional_images': [],
            'thumbnail_images': [],
            
            # Descriptions
            'description': None,
            'short_description': None,
            'subtitle': None,
            'product_details': None,
            
            # Categorization
            'category': None,
            'categories': [],
            'subcategory': None,
            'category_id': None,
            'category_path': None,
            'item_group_type': None,
            
            # Social Proof
            'rating': None,
            'rating_count': None,
            'evaluation_count': None,
            'reviews': [],
            'comments': [],
            'recommendation_rate': None,
            'rates': None,
            
            # Inventory and Sales
            'stock': None,
            'items_sold': None,
            'item_sold': None,
            'wishlist_count': None,
            'watch_count': None,
            'quantity_limit_per_buyer': None,
            'estimated_availabilities': [],
            'lot_size': None,
            
            # Seller Information
            'store': None,
            'seller': {},
            'seller_feedback_score': None,
            'seller_feedback_percentage': None,
            'seller_username': None,
            'seller_account_type': None,
            'top_rated_seller': None,
            'seller_item_revision': None,
            
            # Logistics
            'delivery_info': None,
            'delivery_location': None,
            'shipping_options': [],
            'pickup_options': [],
            'distance_from_pickup_location': None,
            
            # Timestamps
            'created_at': None,
            'scraped_at': None,
            'timestamp': None,
            'item_creation_date': None,
            'item_end_date': None,
            'session_start': None,
            
            # Technical Metadata
            'page': None,
            'position_on_page': None,
            'extraction_method': None,
            'container_index': None,
            'data_reftag': None,
            'success': None,
            'errors': [],
            'status': None,
            
            # Technical Specifications
            'specifications': {},
            'color': None,
            'colour': None,
            'material': None,
            'size_options': [],
            'tailles': [],
            'details': None,
            
            # Marketplace Metadata
            'rank': None,
            'rank_change': None,
            'current_sales_rank': None,
            'twenty_four_hour_old_rank': None,
            'trending_section': None,
            'section_type': None,
            'listing_marketplace_id': None,
            'priority_listing': None,
            'top_rated_buying_experience': None,
            'honors': None,
            'certifications': [],
            'qualified_programs': [],
            'badges': [],
            
            # Product Attributes
            'condition': None,
            'condition_id': None,
            'condition_description': None,
            'adult_only': None,
            'age_group': None,
            'authenticity_guarantee': None,
            'authenticity_verification': None,
            'available_coupons': None,
            'energy_efficiency_class': None,
            
            # Transaction Options
            'buying_options': [],
            'bid_count': None,
            
            # Location Data
            'item_location': {},
            
            # eBay Specific
            'detailed_review_info': {},
            
            # Search Metadata
            'search_keyword': None,
            
            # Source tracking
            'source_website': None,
            'original_data': {}
        }
    
    def safe_extract(self, data: Dict, key: str, default: Any = None) -> Any:
        """Safely extract value from nested dictionary"""
        try:
            keys = key.split('.')
            value = data
            for k in keys:
                if isinstance(value, dict):
                    value = value.get(k, default)
                else:
                    return default
            return value if value not in [None, '', 'N/A', 'None'] else default
        except:
            return default
    
    def clean_price(self, price_str: str) -> Optional[str]:
        """Clean and standardize price strings"""
        if not price_str or price_str in ['N/A', 'None', '']:
            return None
        
        cleaned = re.sub(r'\s+', ' ', str(price_str).strip())
        if cleaned.lower().startswith('from'):
            cleaned = re.sub(r'^from\s+', '', cleaned, flags=re.IGNORECASE)
        
        return cleaned
    
    def extract_numeric_rating(self, rating_str: str) -> Optional[float]:
        """Extract numeric rating from various rating formats"""
        if not rating_str:
            return None
        
        try:
            rating_match = re.search(r'(\d+\.?\d*)', str(rating_str))
            if rating_match:
                return float(rating_match.group(1))
        except:
            pass
        return None
    
    def extract_images(self, product: Dict, *image_keys: str) -> List[str]:
        """Extract images from multiple possible keys"""
        images = []
        for key in image_keys:
            value = self.safe_extract(product, key)
            if value:
                if isinstance(value, list):
                    images.extend([img for img in value if img])
                elif isinstance(value, str):
                    images.append(value)
        return list(set(images))  # Remove duplicates
    
    # COMPLETE MAPPING FUNCTIONS FOR ALL WEBSITES
    
    def _map_bq_fields(self, product: Dict) -> Dict:
        """Complete B&Q product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'brand': self.safe_extract(product, 'Brand') or self.safe_extract(product, 'brand'),
            'sku': self.safe_extract(product, 'sku'),
            'product_code': self.safe_extract(product, 'Product code') or self.safe_extract(product, 'product_code'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'old_price': self.clean_price(self.safe_extract(product, 'oldPrice')),
            'price_savings': self.safe_extract(product, 'priceSavings'),
            'url': self.safe_extract(product, 'url'),
            'images': self.safe_extract(product, 'images', []),
            'description': self.safe_extract(product, 'description'),
            'product_details': self.safe_extract(product, 'productDetails&Care'),
            'category': self.safe_extract(product, 'category'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'comments': self.safe_extract(product, 'comments', []),
            'stock': self.safe_extract(product, 'stock'),
            'color': self.safe_extract(product, 'Colour'),
            'colour': self.safe_extract(product, 'Colour'),
            'material': self.safe_extract(product, 'Material'),
            'errors': self.safe_extract(product, 'errors', []),
            'specifications': {k: v for k, v in {
                'Range': self.safe_extract(product, 'Range'),
                'Concealed_pipework': self.safe_extract(product, 'Concealed pipework'),
                'Distance_between_mounting_points': self.safe_extract(product, 'Distance between mounting points'),
                'Handheld_shower_head_diameter': self.safe_extract(product, 'Handheld shower head diameter'),
                'Handle_type': self.safe_extract(product, 'Handle type'),
                'Hose_length': self.safe_extract(product, 'Hose length'),
                'Maximum_operating_pressure': self.safe_extract(product, 'Maximum operating pressure'),
                'Minimum_operating_pressure': self.safe_extract(product, 'Minimum operating pressure'),
                'Mixer_type': self.safe_extract(product, 'Mixer type'),
                'Number_of_shower_heads': self.safe_extract(product, 'Number of shower heads'),
                'Rail_length': self.safe_extract(product, 'Rail length'),
                'Product_depth': self.safe_extract(product, 'Product depth'),
                'Product_height': self.safe_extract(product, 'Product height'),
                'Product_width': self.safe_extract(product, 'Product width'),
                'Product_length': self.safe_extract(product, 'Product length'),
                'Product_thickness': self.safe_extract(product, 'Product thickness'),
                'Product_weight': self.safe_extract(product, 'Product weight'),
                'Product_shape': self.safe_extract(product, 'Product shape'),
                'Breaking_strength': self.safe_extract(product, 'Breaking strength'),
                'Coverage': self.safe_extract(product, 'Coverage'),
                'Finish': self.safe_extract(product, 'Finish'),
                'Location': self.safe_extract(product, 'Location'),
                'Made_in': self.safe_extract(product, 'Made in'),
                'Pack_quantity': self.safe_extract(product, 'Pack quantity'),
                'Standard': self.safe_extract(product, 'Standard'),
                'Texture': self.safe_extract(product, 'Texture'),
                'Tile_body_coloured': self.safe_extract(product, 'Tile body coloured'),
                'Room_use': self.safe_extract(product, 'Room use')
            }.items() if v is not None},
            'source_website': 'B&Q',
            'original_data': product
        })
        return unified
    
    def _map_alibaba_fields(self, product: Dict) -> Dict:
        """Complete Alibaba product mapping"""
        unified = self.get_unified_product_template()
        desc_table = self.safe_extract(product, 'product_description_table', {})
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'url': self.safe_extract(product, 'url'),
            'rates': self.safe_extract(product, 'rates'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rates')),
            'honors': self.safe_extract(product, 'honors'),
            'certifications': self.safe_extract(product, 'certifications', []),
            'specifications': desc_table,
            'source_website': 'Alibaba',
            'original_data': product
        })
        return unified
    
    def _map_aliexpress_fields(self, product: Dict) -> Dict:
        """Complete AliExpress product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'link': self.safe_extract(product, 'link'),
            'url': self.safe_extract(product, 'link'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'evaluation_count': self.safe_extract(product, 'evaluationCount'),
            'item_sold': self.safe_extract(product, 'itemSold'),
            'items_sold': self.safe_extract(product, 'itemSold'),
            'store': self.safe_extract(product, 'store'),
            'wishlist_count': self.safe_extract(product, 'wishListCount'),
            'description': self.safe_extract(product, 'description'),
            'timestamp': self.safe_extract(product, 'timestamp'),
            'success': self.safe_extract(product, 'success'),
            'source_website': 'AliExpress',
            'original_data': product
        })
        return unified
    
    def _map_amazon_fields(self, product: Dict) -> Dict:
        """Complete Amazon product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'asin': self.safe_extract(product, 'asin'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'product_url': self.safe_extract(product, 'product_url'),
            'image_url': self.safe_extract(product, 'image_url'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'rating_count': self.safe_extract(product, 'rating_count'),
            'category': self.safe_extract(product, 'category'),
            'rank': self.safe_extract(product, 'rank'),
            'rank_change': self.safe_extract(product, 'rank_change'),
            'current_sales_rank': self.safe_extract(product, 'current_sales_rank'),
            'twenty_four_hour_old_rank': self.safe_extract(product, 'twenty_four_hour_old_rank'),
            'trending_section': self.safe_extract(product, 'trending_section'),
            'section_type': self.safe_extract(product, 'section_type'),
            'section_url': self.safe_extract(product, 'section_url'),
            'badges': self.safe_extract(product, 'badges', '').split(', ') if self.safe_extract(product, 'badges') else [],
            'delivery_info': self.safe_extract(product, 'delivery_info'),
            'delivery_location': self.safe_extract(product, 'delivery_location'),
            'scraped_at': self.safe_extract(product, 'scraped_at'),
            'created_at': self.safe_extract(product, 'createdAt'),
            'session_start': self.safe_extract(product, 'session_start'),
            'page': self.safe_extract(product, 'page'),
            'position_on_page': self.safe_extract(product, 'position_on_page'),
            'extraction_method': self.safe_extract(product, 'extraction_method'),
            'container_index': self.safe_extract(product, 'container_index'),
            'data_reftag': self.safe_extract(product, 'data_reftag'),
            'search_keyword': self.safe_extract(product, 'search_keyword'),
            'source_website': 'Amazon',
            'original_data': product
        })
        return unified
    
    def _map_argos_fields(self, product: Dict) -> Dict:
        """Complete Argos product mapping"""
        unified = self.get_unified_product_template()
        reviews_data = self.safe_extract(product, 'reviews', {})
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'description': self.safe_extract(product, 'description'),
            'image': self.safe_extract(product, 'image'),
            'url': self.safe_extract(product, 'url'),
            'rating': self.extract_numeric_rating(reviews_data.get('rating') if isinstance(reviews_data, dict) else None),
            'recommendation_rate': reviews_data.get('recommendation_rate') if isinstance(reviews_data, dict) else None,
            'comments': reviews_data.get('comments', []) if isinstance(reviews_data, dict) else [],
            'reviews': reviews_data if isinstance(reviews_data, dict) else {},
            'errors': [self.safe_extract(product, 'error')] if self.safe_extract(product, 'error') else [],
            'source_website': 'Argos',
            'original_data': product
        })
        return unified
    
    def _map_beautybay_fields(self, product: Dict) -> Dict:
        """Complete Beauty Bay product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'brand': self.safe_extract(product, 'brand'),
            'description': self.safe_extract(product, 'description'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'reviews': self.safe_extract(product, 'reviews', []),
            'category': self.safe_extract(product, 'category'),
            'category_url': self.safe_extract(product, 'category_url'),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'source_website': 'Beauty Bay',
            'original_data': product
        })
        return unified
    
    def _map_boohoo_fields(self, product: Dict) -> Dict:
        """Complete Boohoo product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'description': self.safe_extract(product, 'description'),
            'images': self.safe_extract(product, 'image', []),
            'size_options': self.safe_extract(product, 'tailles', []),
            'tailles': self.safe_extract(product, 'tailles', []),
            'url': self.safe_extract(product, 'url'),
            'source_website': 'Boohoo',
            'original_data': product
        })
        return unified
    
    def _map_debenhams_fields(self, product: Dict) -> Dict:
        """Complete Debenhams product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'sku': self.safe_extract(product, 'sku'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'old_price': self.clean_price(self.safe_extract(product, 'oldPrice')),
            'price_savings': self.safe_extract(product, 'priceSavings'),
            'description': self.safe_extract(product, 'description'),
            'product_details': self.safe_extract(product, 'productDetails&Care'),
            'images': self.safe_extract(product, 'images', []),
            'url': self.safe_extract(product, 'url'),
            'category': self.safe_extract(product, 'category'),
            'timestamp': self.safe_extract(product, 'timestamp'),
            'errors': self.safe_extract(product, 'errors', []),
            'source_website': 'Debenhams',
            'original_data': product
        })
        return unified
    
    def _map_ebay_fields(self, product: Dict) -> Dict:
        """Complete eBay product mapping"""
        unified = self.get_unified_product_template()
        seller_info = self.safe_extract(product, 'seller', {})
        image_data = self.safe_extract(product, 'image', {})
        location_data = self.safe_extract(product, 'item_location', {})
        
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'item_id': self.safe_extract(product, 'item_id'),
            'legacy_item_id': self.safe_extract(product, 'legacy_item_id'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'currency': self.safe_extract(product, 'currency'),
            'image_url': image_data.get('imageUrl') if isinstance(image_data, dict) else None,
            'additional_images': [img.get('imageUrl') for img in self.safe_extract(product, 'additional_images', []) if isinstance(img, dict)],
            'thumbnail_images': [img.get('imageUrl') for img in self.safe_extract(product, 'thumbnail_images', []) if isinstance(img, dict)],
            'short_description': self.safe_extract(product, 'short_description'),
            'subtitle': self.safe_extract(product, 'subtitle'),
            'item_href': self.safe_extract(product, 'item_href'),
            'item_web_url': self.safe_extract(product, 'item_web_url'),
            'item_group_href': self.safe_extract(product, 'item_group_href'),
            'item_group_type': self.safe_extract(product, 'item_group_type'),
            'product_url': self.safe_extract(product, 'item_web_url'),
            'categories': [cat.get('categoryName') for cat in self.safe_extract(product, 'categories', []) if isinstance(cat, dict)],
            'category_id': self.safe_extract(product, 'category_id'),
            'category_path': self.safe_extract(product, 'category_path'),
            'condition': self.safe_extract(product, 'condition'),
            'condition_id': self.safe_extract(product, 'condition_id'),
            'condition_description': self.safe_extract(product, 'condition_description'),
            'adult_only': self.safe_extract(product, 'adult_only'),
            'age_group': self.safe_extract(product, 'age_group'),
            'authenticity_guarantee': self.safe_extract(product, 'authenticity_guarantee'),
            'authenticity_verification': self.safe_extract(product, 'authenticity_verification'),
            'available_coupons': self.safe_extract(product, 'available_coupons'),
            'buying_options': self.safe_extract(product, 'buying_options', []),
            'bid_count': self.safe_extract(product, 'bid_count'),
            'current_bid_price': self.safe_extract(product, 'current_bid_price'),
            'seller': {
                'username': seller_info.get('username'),
                'feedback_score': seller_info.get('feedbackScore'),
                'feedback_percentage': seller_info.get('feedbackPercentage'),
                'account_type': seller_info.get('sellerAccountType')
            } if isinstance(seller_info, dict) else {},
            'seller_feedback_score': self.safe_extract(product, 'seller_feedback_score'),
            'seller_feedback_percentage': self.safe_extract(product, 'seller_feedback_percentage'),
            'top_rated_seller': self.safe_extract(product, 'top_rated_seller'),
            'shipping_options': self.safe_extract(product, 'shipping_options', []),
            'pickup_options': self.safe_extract(product, 'pickup_options', []),
            'distance_from_pickup_location': self.safe_extract(product, 'distance_from_pickup_location'),
            'marketing_price': self.safe_extract(product, 'marketing_price'),
            'qualified_programs': self.safe_extract(product, 'qualified_programs', []),
            'quantity_limit_per_buyer': self.safe_extract(product, 'quantity_limit_per_buyer'),
            'unit_price': self.safe_extract(product, 'unit_price'),
            'unit_pricing_measure': self.safe_extract(product, 'unit_pricing_measure'),
            'watch_count': self.safe_extract(product, 'watch_count'),
            'item_creation_date': self.safe_extract(product, 'item_creation_date'),
            'item_end_date': self.safe_extract(product, 'item_end_date'),
            'listing_marketplace_id': self.safe_extract(product, 'listing_marketplace_id'),
            'priority_listing': self.safe_extract(product, 'priority_listing'),
            'top_rated_buying_experience': self.safe_extract(product, 'top_rated_buying_experience'),
            'energy_efficiency_class': self.safe_extract(product, 'energy_efficiency_class'),
            'epid': self.safe_extract(product, 'epid'),
            'lot_size': self.safe_extract(product, 'lot_size'),
            'item_location': location_data,
            'estimated_availabilities': self.safe_extract(product, 'estimated_availabilities', []),
            'detailed_review_info': self.safe_extract(product, 'detailed_review_info', {}),
            'created_at': self.safe_extract(product, 'item_creation_date'),
            'source_website': 'eBay',
            'original_data': product
        })
        return unified
    
    def _map_farfetch_fields(self, product: Dict) -> Dict:
        """Complete Farfetch product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'regular_price': self.clean_price(self.safe_extract(product, 'regular_price')),
            'description': self.safe_extract(product, 'description'),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'source_website': 'Farfetch',
            'original_data': product
        })
        return unified
    
    def _map_gymshark_fields(self, product: Dict) -> Dict:
        """Complete Gymshark product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'product_slug': self.safe_extract(product, 'product_slug'),
            'final_price': self.clean_price(self.safe_extract(product, 'final_price')),
            'description': self.safe_extract(product, 'description'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'reviews': self.safe_extract(product, 'reviews', []),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'stock': self.safe_extract(product, 'status'),
            'status': self.safe_extract(product, 'status'),
            'source_website': 'Gymshark',
            'original_data': product
        })
        return unified
    
    def _map_made_fields(self, product: Dict) -> Dict:
        """Complete Made.com product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'final_price': self.clean_price(self.safe_extract(product, 'final_price')),
            'description': self.safe_extract(product, 'description'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'product_code': self.safe_extract(product, 'status'),
            'status': self.safe_extract(product, 'status'),
            'source_website': 'Made.com',
            'original_data': product
        })
        return unified
    
    def _map_next_fields(self, product: Dict) -> Dict:
        """Complete Next product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'description': self.safe_extract(product, 'description'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'reviews': self.safe_extract(product, 'reviews', []),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'source_website': 'Next',
            'original_data': product
        })
        return unified
    
    def _map_very_fields(self, product: Dict) -> Dict:
        """Complete Very product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'brand': self.safe_extract(product, 'brand'),
            'final_price': self.clean_price(self.safe_extract(product, 'final_price')),
            'description': self.safe_extract(product, 'description'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'reviews': self.safe_extract(product, 'reviews', []),
            'category': self.safe_extract(product, 'category'),
            'subcategory': self.safe_extract(product, 'subcategory'),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'source_website': 'Very',
            'original_data': product
        })
        return unified
    
    def _map_zalando_fields(self, product: Dict) -> Dict:
        """Complete Zalando product mapping"""
        unified = self.get_unified_product_template()
        unified.update({
            'title': self.safe_extract(product, 'title'),
            'price': self.clean_price(self.safe_extract(product, 'price')),
            'details': self.safe_extract(product, 'details'),
            'product_details': self.safe_extract(product, 'details'),
            'rating': self.extract_numeric_rating(self.safe_extract(product, 'rating')),
            'reviews': self.safe_extract(product, 'reviews', []),
            'url': self.safe_extract(product, 'url'),
            'created_at': self.safe_extract(product, 'created_at'),
            'source_website': 'Zalando',
            'original_data': product
        })
        return unified
    
    def detect_website_from_filename(self, filename: str) -> str:
        """Detect website from filename with comprehensive patterns"""
        filename_lower = filename.lower()
        
        website_patterns = {
            'bq': ['bq', 'b&q', 'products_bq'],
            'alibaba': ['alibaba'],
            'aliexpress': ['aliexpress', 'all_product_details'],
            'amazon': ['amazon'],
            'argos': ['argos'],
            'beautybay': ['beautybay', 'beauty', 'bautybay_data'],
            'boohoo': ['boohoo', 'boho', 'products_boohoo'],
            'debenhams': ['debenhams'],
            'ebay': ['ebay'],
            'farfetch': ['farfetch'],
            'gymshark': ['gymshark'],
            'made': ['made', 'scraped_made'],
            'next': ['next', 'scraped_data_next'],
            'very': ['very', 'scraped_data_very'],
            'zalando': ['zalando', 'scraped_data_zalaaando']
        }
        
        for website, patterns in website_patterns.items():
            for pattern in patterns:
                if pattern in filename_lower:
                    return website
        
        logger.warning(f"Could not detect website from filename: {filename}")
        return 'unknown'
    
    def discover_files(self, base_directory: str = ".") -> List[str]:
        """Discover all JSON files in the directory structure"""
        json_files = []
        
        logger.info(f"Scanning for JSON files in: {os.path.abspath(base_directory)}")
        
        if not os.path.exists(base_directory):
            logger.error(f"Directory does not exist: {base_directory}")
            return []
        
        for root, dirs, files in os.walk(base_directory):
            for file in files:
                if file.endswith('.json'):
                    filepath = os.path.join(root, file)
                    json_files.append(filepath)
                    logger.debug(f"Found JSON file: {filepath}")
        
        logger.info(f"Total JSON files found: {len(json_files)}")
        self.stats['files_found'] = len(json_files)
        return json_files
    
    def process_file(self, filepath: str) -> None:
        """Process a single JSON file with comprehensive mapping"""
        try:
            logger.info(f"Processing file: {os.path.basename(filepath)}")
            
            with open(filepath, 'r', encoding='utf-8') as file:
                data = json.load(file)
            
            website = self.detect_website_from_filename(os.path.basename(filepath))
            logger.debug(f"Detected website: {website}")
            
            # Handle different data structures
            products = []
            if isinstance(data, list):
                products = data
            elif isinstance(data, dict):
                if 'items' in data:
                    products = data['items']
                elif 'products' in data:
                    products = data['products']
                elif any(key in data for key in ['title', 'name', 'product_name', 'asin']):
                    products = [data]
                else:
                    products = [data]
            
            # Map products using appropriate mapper
            mapper_func = self.field_mappings.get(website)
            if not mapper_func:
                logger.error(f"No mapper found for website: {website}")
                return
            
            processed_count = 0
            for i, product in enumerate(products):
                if not isinstance(product, dict):
                    continue
                
                try:
                    unified_product = mapper_func(product)
                    
                    if unified_product is None:
                        continue
                    
                    # Add processing metadata
                    unified_product['processed_at'] = datetime.now().isoformat()
                    unified_product['source_file'] = os.path.basename(filepath)
                    
                    self.unified_products.append(unified_product)
                    processed_count += 1
                    self.stats['successful_merges'] += 1
                    
                except Exception as e:
                    logger.error(f"Error processing product {i} from {filepath}: {str(e)}")
                    self.stats['errors'] += 1
            
            self.stats['websites_processed'][website] = self.stats['websites_processed'].get(website, 0) + processed_count
            self.stats['total_processed'] += processed_count
            self.stats['files_processed'] += 1
            logger.info(f"Successfully processed {processed_count} products from {website}")
            
        except Exception as e:
            logger.error(f"Fatal error processing file {filepath}: {str(e)}")
            self.stats['errors'] += 1
    
    def merge_all_files(self, data_directory: str = "products_data") -> None:
        """Process all JSON files with comprehensive mapping"""
        logger.info("Starting complete merge process...")
        
        json_files = self.discover_files(data_directory)
        
        if not json_files:
            logger.info("Trying current directory...")
            json_files = self.discover_files(".")
        
        if not json_files:
            logger.error("No JSON files found. Please check your file paths.")
            return
        
        for filepath in json_files:
            self.process_file(filepath)
    
    def save_merged_data(self, output_file: str = 'unified_products_complete.json') -> None:
        """Save merged data to JSON file"""
        try:
            output_data = {
                'metadata': {
                    'total_products': len(self.unified_products),
                    'processed_at': datetime.now().isoformat(),
                    'stats': self.stats,
                    'schema_version': '2.0',
                    'improvements': [
                        'Complete field mapping for all websites',
                        'Comprehensive data extraction from all sources',
                        'Enhanced schema with 80+ unified fields',
                        'Better handling of all data structures',
                        'Complete preservation of original data',
                        'Improved website detection and mapping'
                    ]
                },
                'products': self.unified_products
            }
            
            with open(output_file, 'w', encoding='utf-8') as file:
                json.dump(output_data, file, indent=2, ensure_ascii=False)
            
            logger.info(f"Complete merged data saved to: {output_file}")
            logger.info(f"Total products: {len(self.unified_products)}")
            
        except Exception as e:
            logger.error(f"Error saving merged data: {str(e)}")
    
    def generate_summary_report(self) -> str:
        """Generate comprehensive summary report"""
        report = f"""
=== COMPLETE PRODUCT DATA MERGE SUMMARY ===
Files Found: {self.stats['files_found']}
Files Processed: {self.stats['files_processed']}
Total Products Processed: {self.stats['total_processed']}
Successful Merges: {self.stats['successful_merges']}
Errors: {self.stats['errors']}
Success Rate: {(self.stats['successful_merges']/max(self.stats['total_processed'], 1)*100):.2f}%

PRODUCTS BY WEBSITE:
"""
        for website, count in sorted(self.stats['websites_processed'].items()):
            report += f"  {website.title()}: {count} products\n"
        
        if self.unified_products:
            # Calculate field completion statistics
            total_fields = len(self.get_unified_product_template())
            avg_completion = 0
            
            for product in self.unified_products:
                filled_fields = sum(1 for v in product.values() 
                                  if v not in [None, [], {}, ''] and v != 'processed_at' and v != 'source_file')
                avg_completion += filled_fields
            
            avg_completion = avg_completion / len(self.unified_products) / total_fields * 100
            
            report += f"\nDATA QUALITY ANALYSIS:"
            report += f"\n  Total unified fields available: {total_fields}"
            report += f"\n  Average field completion: {avg_completion:.1f}%"
        
        return report
    
    def validate_comprehensive_mapping(self) -> Dict[str, Any]:
        """Comprehensive validation of data mapping quality"""
        validation_results = {
            'total_products': len(self.unified_products),
            'website_analysis': {},
            'field_coverage_analysis': {},
            'mapping_efficiency': {}
        }
        
        # Analyze each website's mapping efficiency
        for product in self.unified_products:
            original = product.get('original_data', {})
            website = product.get('source_website', 'unknown')
            
            if website not in validation_results['website_analysis']:
                validation_results['website_analysis'][website] = {
                    'count': 0,
                    'total_unified_fields': 0,
                    'total_original_fields': 0,
                    'mapping_ratio': 0
                }
            
            # Count non-null unified fields (excluding metadata)
            unified_fields = sum(1 for key, value in product.items() 
                               if key not in ['original_data', 'processed_at', 'source_file', 'source_website'] 
                               and value not in [None, [], {}, ''])
            
            original_fields = len(original) if isinstance(original, dict) else 0
            
            validation_results['website_analysis'][website]['count'] += 1
            validation_results['website_analysis'][website]['total_unified_fields'] += unified_fields
            validation_results['website_analysis'][website]['total_original_fields'] += original_fields
        
        # Calculate averages and ratios
        for website, data in validation_results['website_analysis'].items():
            if data['count'] > 0:
                data['avg_unified_fields'] = data['total_unified_fields'] / data['count']
                data['avg_original_fields'] = data['total_original_fields'] / data['count']
                data['mapping_ratio'] = (data['avg_unified_fields'] / max(data['avg_original_fields'], 1)) * 100
        
        return validation_results

def main():
    """Main execution with complete website coverage"""
    merger = CompleteProductDataMerger()
    
    # Configuration
    data_directory = "products_data"
    output_file = "unified_products_complete.json"
    
    try:
        logger.info("=== STARTING COMPLETE PRODUCT DATA MERGER ===")
        logger.info("This version includes ALL websites and comprehensive field mapping")
        
        if os.path.exists(data_directory):
            logger.info(f"Data directory found: {data_directory}")
        else:
            logger.info("Will search in current directory")
            data_directory = "."
        
        # Process all files
        merger.merge_all_files(data_directory)
        
        # Comprehensive validation
        validation = merger.validate_comprehensive_mapping()
        
        # Save merged data
        merger.save_merged_data(output_file)
        
        # Print summary
        print(merger.generate_summary_report())
        
        # Print detailed validation results
        print("\n=== COMPREHENSIVE DATA MAPPING VALIDATION ===")
        for website, data in validation.get('website_analysis', {}).items():
            mapping_ratio = data.get('mapping_ratio', 0)
            avg_unified = data.get('avg_unified_fields', 0)
            avg_original = data.get('avg_original_fields', 0)
            print(f"{website:<12}: {avg_unified:.1f} unified fields from {avg_original:.1f} original fields ({mapping_ratio:.1f}% coverage)")
        
        if merger.stats['successful_merges'] > 0:
            logger.info("Complete product merge finished successfully!")
            logger.info("All websites and comprehensive field mapping included")
        else:
            logger.warning("No products were successfully merged.")
        
    except Exception as e:
        logger.error(f"Fatal error during merge process: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        raise

if __name__ == "__main__":
    main()