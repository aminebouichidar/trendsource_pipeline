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
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
    # options.add_argument("--headless")  # Décommenter pour exécution sans interface graphique

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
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

def extractJsonFromPage(driver, keyword):
    """
    Extract JSON content from the TikTok API page
    
    Args:
        driver: Selenium WebDriver instance
        keyword (str): The keyword being processed
        
    Returns:
        dict: Extracted JSON data or None if extraction fails
    """
    try:
        # Wait for the page to load
        WebDriverWait(driver, 10).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        
        # Get the page source and try to extract JSON
        page_source = driver.page_source
        
        # Method 1: Try to find JSON in <pre> tag (common for API responses)
        try:
            pre_element = driver.find_element(By.TAG_NAME, "pre")
            json_text = pre_element.text
            json_data = json.loads(json_text)
            logger.info(f"Successfully extracted JSON for keyword: {keyword}")
            return json_data
        except (NoSuchElementException, json.JSONDecodeError):
            pass
        
        # Method 2: Try to get JSON from page source directly
        try:
            # Look for JSON pattern in page source
            if page_source.strip().startswith('{') and page_source.strip().endswith('}'):
                # Clean the page source (remove HTML tags if any)
                clean_text = page_source.strip()
                # Remove any HTML tags
                import re
                clean_text = re.sub(r'<[^>]+>', '', clean_text)
                json_data = json.loads(clean_text)
                logger.info(f"Successfully extracted JSON from page source for keyword: {keyword}")
                return json_data
        except json.JSONDecodeError:
            pass
        
        # Method 3: Try to extract from body text
        try:
            body_element = driver.find_element(By.TAG_NAME, "body")
            body_text = body_element.text.strip()
            if body_text.startswith('{') and body_text.endswith('}'):
                json_data = json.loads(body_text)
                logger.info(f"Successfully extracted JSON from body for keyword: {keyword}")
                return json_data
        except (NoSuchElementException, json.JSONDecodeError):
            pass
        
        logger.warning(f"Could not extract JSON for keyword: {keyword}")
        return None
        
    except Exception as e:
        logger.error(f"Error extracting JSON for keyword {keyword}: {str(e)}")
        return None

def processKeywordData(json_data, keyword):
    """
    Process and structure the extracted JSON data
    
    Args:
        json_data (dict): Raw JSON data from TikTok API
        keyword (str): The keyword being processed
        
    Returns:
        dict: Processed data structure
    """
    try:
        result = {
            "keyword": keyword,
            "extraction_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "data": {}
        }
        
        if json_data and "challengeInfo" in json_data:
            challenge_info = json_data["challengeInfo"]
            
            # Extract challenge details
            if "challenge" in challenge_info:
                challenge = challenge_info["challenge"]
                result["data"]["challenge"] = {
                    "id": challenge.get("id", ""),
                    "title": challenge.get("title", ""),
                    "desc": challenge.get("desc", ""),
                    "isCommerce": challenge.get("isCommerce", False)
                }
                
                # Extract stats
                if "stats" in challenge:
                    result["data"]["stats"] = challenge["stats"]
            
            # Extract statsV2 if available
            if "statsV2" in challenge_info:
                result["data"]["statsV2"] = challenge_info["statsV2"]
            
            # Extract share meta
            if "shareMeta" in json_data:
                result["data"]["shareMeta"] = json_data["shareMeta"]
        
        # Store raw data as well
        result["raw_data"] = json_data
        
        return result
        
    except Exception as e:
        logger.error(f"Error processing data for keyword {keyword}: {str(e)}")
        return {
            "keyword": keyword,
            "extraction_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "error": str(e),
            "raw_data": json_data
        }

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
            
            url = 'https://www.tiktok.com/api/challenge/detail/?WebIdLastTime=1747772691&abTestVersion=%5Bobject%20Object%5D&aid=1988&appType=m&app_language=fr&app_name=tiktok_web&browser_language=fr-FR&browser_name=Mozilla&browser_online=true&browser_platform=Win32&browser_version=5.0%20%28Linux%3B%20Android%206.0%3B%20Nexus%205%20Build%2FMRA58N%29%20AppleWebKit%2F537.36%20%28KHTML%2C%20like%20Gecko%29%20Chrome%2F138.0.0.0%20Mobile%20Safari%2F537.36&challengeName='+keyword+'&channel=tiktok_web&cookie_enabled=true&data_collection_enabled=true&device_id=7506626520300586552&device_platform=web_mobile&focus_state=true&from_page=hashtag&history_len=1&is_fullscreen=false&is_page_visible=true&language=fr&os=android&priority_region=MA&referer=&region=MA&screen_height=857&screen_width=1124&tz_name=Europe%2FParis&user=%5Bobject%20Object%5D&user_is_login=true&verifyFp=verify_md0nh6tq_K7PVUFec_hKX8_4JWH_BWHg_1LwHF2Jxq8J6&webcast_language=fr&msToken=iXCSDvjG_s4TSF0mFqb6kgR8Ti_yYXA_-mOjV-AJUlim09eFUCmyee68ZdryB1nXCkSrzLlVQyVZqTsjGIvcEVjCOu9c74_GgaVeM_8bTaNpohduD5OsiGGJXQUlwtbSZuAXSkPid5l8oz29I3Evn0gak7E=&X-Bogus=DFSzKwVOp/kANrYYCS2CreSscjGY&X-Gnarly=MCPW/OszzICVaf/0bOURTJ6LxiNQVLnVxE8-7JO6E9eDzWx1uvLQr2jHdKnibCCK7b73WocgEr8Mtu/CuR25R6O0z5T6TEK38AFtTr9z9MvHJaQM3ihs14orJF/ELOcYGFY3inA1oHE7QsO9IbX3A1hG3daz-HF2KSpaRrgdEIZKbzBdpT5yyPl4asw-x28QeQ-wSJPqOOV5QpmDKDJlRPHwLc/68wZc/xAfXkWh7QapVFgX/wL1H4MHNLFG5609DFfILl7Hl3fd0YPtoWcpADP6eYfBMq1tWoHOAS33cciZ'
            
            try:
                driver.get(url)
                
                # Extract JSON from the page
                json_data = extractJsonFromPage(driver, keyword)
                
                if json_data:
                    # Process the data
                    processed_data = processKeywordData(json_data, keyword)
                    all_results.append(processed_data)
                    
                    logger.info(f"Successfully processed keyword: {keyword}")
                else:
                    logger.warning(f"No data extracted for keyword: {keyword}")
                    # Still add an entry to track failed attempts
                    all_results.append({
                        "keyword": keyword,
                        "extraction_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "error": "No JSON data found on page"
                    })
                
            except Exception as e:
                logger.error(f"Error processing keyword {keyword}: {str(e)}")
                all_results.append({
                    "keyword": keyword,
                    "extraction_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "error": str(e)
                })
            
            # Save after each scrape (in case of interruption)
            saveJson(all_results, "result.json")
            
            # Random delay between requests
            if i < len(keywords):  # Don't sleep after the last keyword
                timeSleep = random.randint(5, 10)
                logger.info(f"Waiting {timeSleep} seconds before next request...")
                time.sleep(timeSleep)
        
        logger.info(f"Scraping completed. Total results: {len(all_results)}")
        
        # Save final results
        saveJson(all_results, "result.json")
        
        # Create a summary report
        successful_extractions = [r for r in all_results if "error" not in r]
        failed_extractions = [r for r in all_results if "error" in r]
        
        summary = {
            "total_keywords": len(keywords),
            "successful_extractions": len(successful_extractions),
            "failed_extractions": len(failed_extractions),
            "success_rate": f"{(len(successful_extractions)/len(keywords)*100):.1f}%",
            "extraction_time": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        
        saveJson(summary, "summary.json")
        logger.info(f"Summary: {summary}")
        
    except Exception as e:
        logger.error(f"An error occurred during scraping: {str(e)}")
    
    finally:
        driver.quit()

if __name__ == "__main__":
    main()