import time
import logging
import json
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options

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
    # options.add_argument("--headless")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver

def changeLocale(driver, locale):
    """Changer local"""
    try:
        locale_element = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "CategoryFilterRegion"))
        )
        locale_element.click()
        time.sleep(2)
        input_field = driver.find_element(By.CSS_SELECTOR, "input[placeholder='Please enter']")
        input_field.clear()
        input_field.send_keys(locale)
        time.sleep(2)
        try:
            locale_option = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div[data-option-id='SelectOption66']"))
            )
            locale_option.click()
            time.sleep(2)
        except Exception as e:
            logger.error("erreur lors de cliquer sur le local option")
    except Exception as e:
        logger.error(f"Erreur lors du changement de locale: {e}")

def changeTime(driver):
    """Changer le temps"""
    try:
        time_element = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CLASS_NAME, "CcDateCascader_selectLabel__RQRd1"))
        )
        time_element.click()
        # time.sleep(2)
        try:
            month_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//*[contains(text(), 'Month')]"))
            )
            month_element.click()
            # time.sleep(3)
            print("clicked")
        except Exception as e:
            logger.error("erreur lors de cliquer sur le button month")
        
        try:
            january_option = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, f"//*[contains(text(), 'January')]"))
            )
            january_option.click()
            print("cliquons sur Janvvier")
        except Exception as e:
            logger.error("nous n'avons pas pu cliquer sur le button Janvier")

    except Exception as e:
        logger.error(f"Erreur lors du changement de time: {e}")

def gather_links(driver):
    """Récupérer les liens des tendances"""
    try:
        links = []
        details_links = WebDriverWait(driver, 10).until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "td > a"))
        )
        for element in details_links:
            link = element.get_attribute("href")
            links.append(link)
        # logger.info(f"Liens récupérés : {links}")
        return links
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des liens : {e}")
        return []

def save_links_to_file(links, file_path="links.txt"):
    """Savgarder les liens dans un fichier"""
    if not links:
            logger.warning("Aucun lien à sauvegarder.")
            return
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            for link in links:
                f.write(f"{link}\n")
        logger.info(f"Liens sauvegardés dans {file_path}")
    except Exception as e:
            logger.error(f"Erreur lors de la sauvegarde des liens: {e}")

def pagesNbr(driver):
    try:
        pagination_element = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CLASS_NAME, "CategoryTrendListTable_counter__DfGhq"))
        )
        text = pagination_element.text
        
        if '/' in text:
            number_str = text.split('/')[-1].strip()
            formatted_number = int(number_str.lstrip('0') or '0')
            logger.info(f"Nombre extrait : {formatted_number}")
        else:
            logger.warning("Format de texte inattendu, '/' manquant.")

    except Exception as e:
        logger.error(f"Erreur lors de la récupération du chiffre de pagination : {e}")
    
    return formatted_number

def nextPage(driver):
    next_button = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CLASS_NAME, "PaginationButton_right__ryHTY"))
    )
    next_button.click()

def main():
    driver = setup_driver()
    driver.get("https://ads.tiktok.com/business/creativecenter/top-products/pc/en")
    time.sleep(5)
    changeLocale(driver, "United Kingdom")
    changeTime(driver)
    
    # Initialize links as a flat list, not a list of lists
    links = []
    
    # Get the number of pages - fixed variable name to match function call
    pageNbr = pagesNbr(driver)
    
    # Get links from the first page before pagination starts
    first_page_links = gather_links(driver)
    links.extend(first_page_links)
    
    # Loop through remaining pages (pageNbr-1 times since we already processed the first page)
    for i in range(pageNbr - 1):
        nextPage(driver)
        # Allow time for the page to load
        time.sleep(2)
        
        # Extend the links list with new links rather than appending a list to a list
        page_links = gather_links(driver)
        links.extend(page_links)
    
    # Save all collected links
    save_links_to_file(links, file_path="links.txt")
    
    # Cleanup
    time.sleep(3)  # Reduced from 15 seconds to 3 seconds, adjust as needed
    driver.quit()
if __name__ == "__main__":
    main()
