import os
import pandas as pd
from normalization import normalize_product_data # the normalization function
# scrapping products code
from product_scraper import scrape_products
# news scrapper 
from news_scraper import scrape_news

def scrape_and_save_products():
    # start the scripts to scrape products
    scraped_data = scrape_products()
    # verify if is the process started and finished successfully
    if scraped_data is not None:
        # Save the scraped data to a CSV file
        print(f"Scraped {len(scraped_data)} products and saved.")
    else:
        print("Scraping failed or no new products found.")
        return None

def detect_new_products_and_normalize(data_path, normalized_data):
    # Read all data saved
    all_data = pd.read_csv(data_path)
    # Read the timestamp of the last normalized data
    last_normalized_timestamp = pd.read_csv(normalized_data)['timestamp'].max()

    # Verify the timestamps and detect new products
    new_products = all_data[all_data['timestamp'] > last_normalized_timestamp]
    if not new_products.empty:
        normalize_product_data(new_products)
        print(f"Normalized {len(new_products)} new products.")
        new_products.to_csv(normalized_data, mode='a', header=False, index=False)
    else:
        print("No new products to normalize.")
        return None
    return new_products

def scrape_news():
    # Start the news scraping process
    news_data = scrape_news()
    if news_data is not None:
        print(f"Scraped {len(news_data)} news articles.")
    else:
        print("News scraping failed or no new articles found.")
        return None

def main():
    data_path = 'products.csv'
    normalized_data = 'normalized_products.csv'

    # Step 1: Scrape and save products
    scrape_and_save_products()

    # Step 2: Detect new products and normalize them
    detect_new_products_and_normalize(data_path, normalized_data)

if __name__ == "__main__":
    main()