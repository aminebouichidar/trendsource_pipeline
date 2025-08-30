import os
import time
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
import json
from selenium.webdriver.common.action_chains import ActionChains
import random

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

def setup_driver():
    """Configure et initialise le driver Chrome avec des options appropriées"""
    options = Options()
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--start-maximized")
    # options.add_argument("--headless")  # Décommenter pour exécution sans interface graphique

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver

def readJson(filename):
    """
    Ouvre un fichier JSON et extrait la liste des mots-clés sous "tiktok"->"keywords".

    Args:
        filename (str): Chemin du fichier JSON à ouvrir

    Returns:
        list: Liste des mots-clés (strings)
    """
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            content = json.load(f)
            keywords = content.get("tiktok", {}).get("keywords", [])
            return keywords
    except Exception as e:
        logger.error(f"Erreur lors de la lecture du fichier JSON: {e}")
        return []

def scrapData(driver, keyword):
    """
    Scrape data from TikTok trend page
    
    Args:
        driver: Selenium WebDriver instance
        keyword: The keyword being scraped
    
    Returns:
        dict: Dictionary containing trend data
    """
    try:
        trendTitle = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "#main-content-challenge [data-e2e='challenge-title']"))
        )

        trendCount = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "#main-content-challenge [data-e2e='challenge-vvcount']"))
        )
        
        result = {
            "keyword": keyword,
            "trend": trendTitle.text,
            "count": trendCount.text,
            "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        
        logger.info(f"Successfully scraped data for keyword: {keyword}")
        return result
    
    except (TimeoutException, NoSuchElementException) as e:
        logger.error(f"Error scraping data for keyword '{keyword}': {str(e)}")
        return {
            "keyword": keyword,
            "trend": "Error",
            "count": "Error",
            "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "error": str(e)
        }

def loadExistingResults(filename):
    """
    Load existing results from JSON file if it exists
    
    Args:
        filename (str): Path to the JSON file
        
    Returns:
        list: List of existing results or empty list if file doesn't exist
    """
    if os.path.exists(filename):
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading existing results from {filename}: {str(e)}")
            return []
    return []

def saveJson(data, filename):
    """
    Save data to a JSON file.
    
    Args:
        data: Data to save (list or dict)
        filename (str): Path to the JSON file
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        logger.info(f"Data successfully saved to {filename}")
    except Exception as e:
        logger.error(f"Error saving data to {filename}: {str(e)}")

def main():
    driver = setup_driver()
    
    try:
        # Load existing results
        all_results = loadExistingResults("result.json")
        
        # Read keywords
        keywords = readJson("keywords.json")
        
        if not keywords:
            logger.warning("No keywords found in keywords.json")
            return
        
        logger.info(f"Found {len(keywords)} keywords to process")
        
        # Process each keyword
        for i, keyword in enumerate(keywords, 1):
            logger.info(f"Processing keyword {i}/{len(keywords)}: {keyword}")
            
            url = 'https://www.tiktok.com/tag/' + keyword
            driver.get(url)
            
            # Scrape data for this keyword
            result = scrapData(driver, keyword)
            
            # Add to results list
            all_results.append(result)
            
            # Save after each scrape (in case of interruption)
            saveJson(all_results, "result.json")
            
            # Random delay between requests
            if i < len(keywords):  # Don't sleep after the last keyword
                timeSleep = random.randint(5, 10)
                logger.info(f"Waiting {timeSleep} seconds before next request...")
                time.sleep(timeSleep)
        
        logger.info(f"Scraping completed. Total results: {len(all_results)}")
        
    except Exception as e:
        logger.error(f"An error occurred during scraping: {str(e)}")
    
    finally:
        driver.quit()

if __name__ == "__main__":
    main()

