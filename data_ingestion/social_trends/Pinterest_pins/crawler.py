import os
import time
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
import json
import platform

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
    options.add_argument("--disable-dev-shm-usage")  # Résout problèmes de mémoire partagée sur certains systèmes
    options.add_argument("--no-sandbox")  # Réduit les problèmes de sécurité qui peuvent causer des crashs
    options.add_argument("--disable-gpu")  # Désactive l'accélération GPU qui peut causer des problèmes
    options.add_experimental_option("excludeSwitches", ["enable-logging"])  # Réduit les logs excessifs
    options.add_experimental_option("detach", True)  # Empêche le driver de se fermer quand le script se termine
    # options.add_argument("--headless")  # Décommenter pour exécution sans interface graphique
    
    # Ne pas utiliser de profil utilisateur existant pour éviter les conflits
    # Cela crée un profil temporaire propre à chaque exécution
    logger.info("Utilisation d'un profil Chrome temporaire pour éviter les conflits")
    
    # Spécifier le chemin vers le binaire Chrome si nécessaire
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if os.path.exists(chrome_path):
        options.binary_location = chrome_path
        logger.info(f"Utilisation du binaire Chrome à: {chrome_path}")

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        return driver
    except Exception as e:
        logger.error(f"Erreur lors de l'initialisation du driver Chrome: {str(e)}")
        
        # Tentative avec un ChromeDriver spécifique si l'installation automatique échoue
        try:
            logger.info("Tentative avec un service ChromeDriver direct...")
            service = Service("chromedriver.exe")  # Assurez-vous que chromedriver.exe est dans votre PATH ou dossier actuel
            driver = webdriver.Chrome(service=service, options=options)
            return driver
        except Exception as e2:
            logger.error(f"Deuxième erreur d'initialisation: {str(e2)}")
            raise

def saveJson(object, filename):
    """Save object to a JSON file."""
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(object, f, ensure_ascii=False, indent=4)
        logger.info(f"Data successfully saved to {filename}")
    except Exception as e:
        logger.error(f"Error saving data to {filename}: {str(e)}")

def connectGoogleServices(driver):
    email = "root7405@gmail.com"
    pwd = "Google@2001@@"
    driver.get("https://trends.pinterest.com/")

    connexionBTN = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "a[href='https://analytics.pinterest.com/login/?next=https://trends.pinterest.com/']"))
    )

    connexionBTN.click()
    emailInput = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "email"))
    )
    emailInput.send_keys(email)

    password = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "password"))
    )
    password.send_keys(pwd)

    nextBTN = driver.find_element(By.CSS_SELECTOR, "[data-test-id='registerFormSubmitButton'] button")
    nextBTN.click()

    time.sleep(5)

    countryInput = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.ID, "combobox-Région"))
    )

    countryInput.click()

    option_GB = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "span[title='Grand-Bretagne et Irlande (GB, IE)']"))
    )
    option_GB.click()

def crawlTable(driver):
    # Initialize table data structures
    headers = []
    table_elements = []
    
    # Wait for the table headers to be present
    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.TAG_NAME, "th"))
    )
    
    # Extract header texts
    header_elements = driver.find_elements(By.TAG_NAME, "th")
    for header in header_elements:
        headers.append(header.text)
    
    # Add a header for links if it doesn't exist
    if "links" not in headers:
        headers.append("links")
    
    # Wait for table rows to be present
    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.TAG_NAME, "tr"))
    )
    
    # Get all table rows (excluding the header row)
    rows = driver.find_elements(By.TAG_NAME, "tr")
    
    # Skip the header row if it exists
    start_index = 1 if len(header_elements) > 0 else 0
    
    # Process each row
    for i in range(start_index, len(rows)):
        row = rows[i]
        row_elements = row.find_elements(By.TAG_NAME, "td")
        
        # Skip empty rows
        if not row_elements:
            continue
        
        # Create a dict for the row data
        row_data = {}
        
        # Extract cell data and map to headers
        for j in range(len(headers) - 1):  # Exclude the links header
            if j < len(row_elements):
                row_data[headers[j]] = row_elements[j].text
            else:
                row_data[headers[j]] = ""  # Handle missing cells
        
        # Try to find link in the row
        try:
            links = row.find_elements(By.TAG_NAME, "a")
            if links:
                # Get all links as a list
                row_data["links"] = [link.get_attribute("href") for link in links]
            else:
                row_data["links"] = []
        except Exception:
            row_data["links"] = []
        
        # Add the processed row to the table
        table_elements.append(row_data)
    
    return table_elements

def topProduct(driver):
    # Initialize a list to store cards
    cards = []
    
    try:
        # Wait for the carousel to be present
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div[data-test-id='top-trends-carousel']"))
        )
        # Find the top product carousel
        topProductCarousel = driver.find_element(By.CSS_SELECTOR, "div[data-test-id='top-trends-carousel']")
        
        # Find all product cards within the carousel
        topProductCards = topProductCarousel.find_elements(By.CSS_SELECTOR, "div[data-test-id='trends-top-trends-card']")
        
        # Process each product card
        for i, productCard in enumerate(topProductCards):
            try:
                # Create a new dictionary for this card
                tempCard = {}
                
                # Extract the title text
                title = productCard.find_element(By.CSS_SELECTOR, "[data-test-id='trends-top-trends-card-text']")
                tempCard["title"] = title.text
                
                # Extract the link
                link = productCard.find_element(By.CSS_SELECTOR, "a").get_attribute("href")
                tempCard["link"] = link
                
                # Add this card to our list
                cards.append(tempCard)
            except Exception as e:
                print(f"Error processing card {i}: {str(e)}")
                continue
    except Exception as e:
        print(f"Error finding carousel: {str(e)}")
    
    return cards

def main():
    driver = setup_driver()
    connectGoogleServices(driver)
    cards = []
    time.sleep(5)
    table = crawlTable(driver)
    try:
        cards.append(topProduct(driver))
        logger.info("step 1")
        # count how many paginnation exists : 
        try:
            index = WebDriverWait(driver, 10).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, "[data-test-id='top-trends-carousel'] [data-test-id='page-indicator']"))
            )
            indexCounter = len(index) - 1
            logger.info("step 2")
        except Exception as e:
            logger.error("error while trying to get the number of index indicators")

        count = 0
        while indexCounter> count:
            nexBtn = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "[data-test-id='top-trends-carousel'] [aria-label='arrow-forward']"))
            )
            nexBtn.click()
            time.sleep(10)
            cards.append(topProduct(driver))
            count += 1

    except Exception as e:
        logger.error(f"Error while getting the data from the cards: {str(e)}")

    # print(cards)
    saveJson(cards, "analyses.json")
    saveJson(table, "analyseOne.json")
    driver.quit()

if __name__ == "__main__":
    main()