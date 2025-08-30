import json
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import pytz

def normalize_merged_data(merged_data):
    """
    Normalize the merged product data to ensure consistency and data quality
    """
    normalized_data = merged_data.copy()
    
    for product in normalized_data['products']:
        # 1. Normalize price fields
        normalize_prices(product)
        
        # 2. Clean and standardize text fields
        normalize_text_fields(product)
        
        # 3. Standardize date formats
        normalize_dates(product)
        
        # 4. Clean empty arrays and objects
        clean_empty_structures(product)
        
        # 5. Normalize ratings and counts
        normalize_ratings(product)
        
        # 6. Extract additional metadata
        extract_metadata(product)
        
        # 7. Standardize currency
        standardize_currency(product)
        
        # 8. Clean reviews array
        clean_reviews(product)
    
    return normalized_data

def normalize_prices(product):
    """Normalize all price-related fields"""
    price_fields = ['price', 'final_price', 'old_price', 'regular_price', 
                   'marketing_price', 'current_bid_price', 'unit_price']
    
    for field in price_fields:
        if product.get(field):
            # Extract numeric value and currency
            price_str = str(product[field])
            numeric_value = extract_numeric_value(price_str)
            currency = extract_currency(price_str)
            
            if numeric_value is not None:
                # Store normalized values
                product[f'{field}_numeric'] = float(numeric_value)
                product[f'{field}_currency'] = currency
                product[f'{field}_normalized'] = f"{currency} {numeric_value:.2f}"
                
                # Convert to base currency if needed (example: MAD to GBP)
                if currency and currency != 'GBP':
                    converted_value = convert_currency(numeric_value, currency, 'GBP')
                    if converted_value:
                        product[f'{field}_gbp'] = converted_value

def extract_numeric_value(price_str):
    """Extract numeric value from price string"""
    if not price_str:
        return None
    
    # Remove currency symbols and commas
    clean_str = re.sub(r'[^\d.,]', '', price_str)
    
    # Handle different decimal separators
    if ',' in clean_str and '.' in clean_str:
        # European format: 1.234,56 → 1234.56
        if clean_str.rfind(',') > clean_str.rfind('.'):
            clean_str = clean_str.replace('.', '').replace(',', '.')
        else:
            clean_str = clean_str.replace(',', '')
    elif ',' in clean_str:
        # European format with comma as decimal separator
        clean_str = clean_str.replace(',', '.')
    
    try:
        return float(clean_str)
    except (ValueError, TypeError):
        return None

def extract_currency(price_str):
    """Extract currency from price string"""
    if not price_str:
        return None
    
    currency_map = {
        '£': 'GBP',
        '€': 'EUR',
        '$': 'USD',
        'MAD': 'MAD',
        '¥': 'JPY',
        '₹': 'INR'
    }
    
    # Look for currency symbols
    for symbol, currency_code in currency_map.items():
        if symbol in price_str:
            return currency_code
    
    # Default to GBP if no currency found
    return 'GBP'

def convert_currency(amount, from_currency, to_currency):
    """Simple currency conversion (in real implementation, use current exchange rates)"""
    # This is a simplified version - in production, use a currency API
    conversion_rates = {
        'MAD': 0.078,  # Moroccan Dirham to GBP
        'EUR': 0.85,   # Euro to GBP
        'USD': 0.75,   # USD to GBP
        'GBP': 1.0     # Base currency
    }
    
    if from_currency in conversion_rates and to_currency in conversion_rates:
        return amount * conversion_rates[from_currency] / conversion_rates[to_currency]
    return None

def normalize_text_fields(product):
    """Clean and standardize text fields"""
    text_fields = ['title', 'brand', 'description', 'short_description', 
                  'subtitle', 'category', 'condition']
    
    for field in text_fields:
        if product.get(field):
            # Convert to string and handle None values
            field_value = str(product[field]) if product[field] is not None else ""
            # Remove extra whitespace and normalize case
            product[field] = ' '.join(field_value.split()).strip()
            
            # Title case for certain fields (only if not empty)
            if field in ['title', 'brand', 'category'] and product[field]:
                product[field] = product[field].title()

def normalize_dates(product):
    """Standardize date formats to ISO 8601"""
    date_fields = ['created_at', 'scraped_at', 'timestamp', 'item_creation_date',
                  'item_end_date', 'session_start', 'processed_at']
    
    for field in date_fields:
        if product.get(field):
            try:
                # Parse various date formats
                if isinstance(product[field], str):
                    # Try different date formats
                    for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', 
                               '%Y-%m-%dT%H:%M:%S.%f', '%Y-%m-%d']:
                        try:
                            dt = datetime.strptime(product[field], fmt)
                            product[field] = dt.isoformat()
                            break
                        except ValueError:
                            continue
            except (ValueError, TypeError):
                # If date parsing fails, keep original value
                pass

def clean_empty_structures(product):
    """Remove or clean empty arrays and objects"""
    # Clean empty arrays
    array_fields = ['images', 'additional_images', 'thumbnail_images', 
                   'reviews', 'comments', 'size_options', 'tailles',
                   'shipping_options', 'pickup_options', 'categories']
    
    for field in array_fields:
        if field in product and (product[field] is None or len(product[field]) == 0):
            product[field] = []
    
    # Clean empty objects
    object_fields = ['seller', 'item_location', 'specifications', 'detailed_review_info']
    for field in object_fields:
        if field in product and (product[field] is None or product[field] == {}):
            product[field] = {}

def normalize_ratings(product):
    """Normalize rating fields"""
    if product.get('rating'):
        try:
            # Ensure rating is float between 0-5
            rating = float(product['rating'])
            product['rating_normalized'] = max(0.0, min(5.0, rating))
        except (ValueError, TypeError):
            product['rating_normalized'] = None
    
    # Normalize rating counts
    count_fields = ['rating_count', 'evaluation_count', 'items_sold']
    for field in count_fields:
        if product.get(field):
            try:
                # Extract numeric value from strings like "19,875"
                count_str = str(product[field]).replace(',', '').replace('+', '')
                product[f'{field}_numeric'] = int(count_str)
            except (ValueError, TypeError):
                product[f'{field}_numeric'] = None

def extract_metadata(product):
    """Extract additional metadata from existing fields"""
    # Extract brand from title if brand field is empty
    if not product.get('brand') and product.get('title'):
        # Simple brand extraction (could be enhanced with brand dictionary)
        title = str(product['title']).lower() if product['title'] else ""
        known_brands = ['Nike', 'Adidas', 'Samsung', 'Apple', 'Sony', 'Columbia', 
                       'Ted Baker', 'Jordan', 'Massimo Dutti', 'Philipp Plein',
                       'Elie Saab', 'TOTEME', 'GoodHome', 'Amazon', 'BY BEAUTY BAY']
        
        for brand in known_brands:
            if brand.lower() in title:
                product['brand'] = brand
                break
    
    # Extract product type from category or description
    if not product.get('product_type'):
        product['product_type'] = infer_product_type(product)

def infer_product_type(product):
    """Infer product type from available data"""
    # Safely handle None values
    category = str(product.get('category', '')).lower() if product.get('category') else ""
    title = str(product.get('title', '')).lower() if product.get('title') else ""
    description = str(product.get('description', '')).lower() if product.get('description') else ""
    
    type_keywords = {
        'clothing': ['shirt', 'dress', 'jacket', 'trouser', 'jeans', 'blazer', 'coat', 'hoodie', 'jumper', 'romper', 'tracksuit', 'swimsuit'],
        'footwear': ['shoe', 'sneaker', 'trainer', 'boot', 'sandal'],
        'electronics': ['tv', 'tablet', 'phone', 'camera', 'laptop', 'device', 'kindle', 'fire tv', 'robot'],
        'home': ['furniture', 'sofa', 'table', 'chair', 'bed', 'home', 'garden', 'tile', 'shower', 'dining', 'mattress'],
        'beauty': ['makeup', 'cosmetic', 'palette', 'fragrance', 'beauty', 'skincare', 'pigment', 'resin'],
        'toys': ['toy', 'robot', 'game', 'play', 'baby gym', 'lego', 'activity mat'],
        'sports': ['sport', 'gym', 'fitness', 'outdoor', 'hike', 'training'],
        'baby': ['baby', 'toddler', 'newborn', 'infant', 'romper', 'bodysuit']
    }
    
    for product_type, keywords in type_keywords.items():
        for keyword in keywords:
            if (keyword in category or keyword in title or keyword in description):
                return product_type
    
    return 'other'

def clean_reviews(product):
    """Clean reviews array by removing empty entries"""
    if 'reviews' in product and product['reviews']:
        # Remove reviews with no content
        product['reviews'] = [
            review for review in product['reviews'] 
            if not (review.get('text') is None and review.get('author') is None and review.get('date') is None)
        ]
        
        # Add review count
        product['review_count'] = len(product['reviews'])

def standardize_currency(product):
    """Ensure all monetary values use consistent currency"""
    # If we have GBP conversions, use them as primary
    for field in ['price', 'final_price', 'old_price', 'regular_price']:
        gbp_field = f'{field}_gbp'
        if product.get(gbp_field):
            product[f'{field}_normalized'] = f"GBP {product[gbp_field]:.2f}"
            product[f'{field}_numeric'] = product[gbp_field]
            product[f'{field}_currency'] = 'GBP'

def save_normalized_data(normalized_data, filename):
    """Save normalized data to file"""
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(normalized_data, f, indent=2, ensure_ascii=False, default=str)

# Main execution
if __name__ == "__main__":
    # Load your merged data
    try:
        with open('unified_products_complete.json', 'r', encoding='utf-8') as f:
            merged_data = json.load(f)
    except FileNotFoundError:
        print("Error: unified_products_complete.json file not found.")
        print("Please make sure your merged data is saved as 'merged_products.json'")
        exit(1)
    
    # Normalize the data
    normalized_data = normalize_merged_data(merged_data)
    
    # Save normalized data
    save_normalized_data(normalized_data, 'normalized_products.json')
    
    print(f"Normalization complete. Processed {len(normalized_data['products'])} products.")
    print("Normalized data saved to 'normalized_products.json'")