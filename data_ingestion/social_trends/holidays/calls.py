import requests
import time
import json
import logging

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


def get_public_holidays(year, country_code):
    """
    Fetches public holidays for a given year and country code from the Nager.Date API.

    Args:
        year (int): The year for which to fetch public holidays.
        country_code (str): The country code (ISO 3166-1 alpha-2) for which to fetch public holidays.

    Returns:
        list: A list of public holidays if the request is successful.
        None: If the request fails.
    """
    url = f"https://date.nager.at/api/v3/publicholidays/{year}/{country_code}"
    try:
        response = requests.get(url)
        response.raise_for_status()  # Raise an HTTPError for bad responses (4xx and 5xx)
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"An error occurred: {e}")
        return None

def saveJson(object, filename):
    """Save object to a JSON file."""
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(object, f, ensure_ascii=False, indent=4)
        logger.info(f"Data successfully saved to {filename}")
    except Exception as e:
        logger.error(f"Error saving data to {filename}: {str(e)}")  

def main():
    years = [2020, 2021, 2022, 2023, 2024, 2025]
    holidays = {}
    for year in years:
        holidays[year] = get_public_holidays(year, "GB")
        time.sleep(0.5)
    saveJson(holidays, "../../../data/holidays.json")

if __name__ == "__main__":
    main()