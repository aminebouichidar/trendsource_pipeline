import os
import time
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
import pandas as pd
from selenium.webdriver.common.keys import Keys

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

def setup_driver(download_path=None):
    """Configure et initialise le driver Chrome avec des options appropriées"""
    options = Options()
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-web-security")
    options.add_argument("--disable-features=VizDisplayCompositor")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    # Configuration de l'emplacement de téléchargement personnalisé
    if download_path is None:
        download_path = os.path.join(os.getcwd(), "downloads")  # Dossier "downloads" dans le répertoire courant
    
    # Créer le dossier s'il n'existe pas
    if not os.path.exists(download_path):
        os.makedirs(download_path)
        logger.info(f"Dossier de téléchargement créé : {download_path}")
    
    prefs = {
        "download.default_directory": download_path,
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True
    }
    options.add_experimental_option("prefs", prefs)
    
    # options.add_argument("--headless")  # Décommenter pour exécution sans interface graphique

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        
        # Masquer le fait que c'est un navigateur automatisé
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        logger.info(f"Driver initialisé avec téléchargements vers : {download_path}")
        return driver
    except Exception as e:
        logger.error(f"Erreur lors de l'initialisation du driver: {e}")
        return None

def fetch_google_trends_data(geo='GB', timeframe='now 7-d', download_path=None):
    """
    Récupère les données de tendances Google
    
    Args:
        geo (str): Code géographique (ex: 'GB', 'FR', 'US')
        timeframe (str): Période de temps pour les tendances
        download_path (str): Chemin de téléchargement personnalisé
        
    Returns:
        list: Liste des tendances ou None en cas d'erreur
    """
    driver = setup_driver(download_path)
    
    if driver is None:
        return None

    try:
        driver.get(f"https://trends.google.com/trending?geo={geo}")

        # Attendre que les éléments de la page se chargent
        try:

            timeframe_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "#yDmH0d > c-wiz > div.T4LgNb > div.EwGhMd > div:nth-child(1) > c-wiz > div > div.OWJQkc > div.SJyhnc.m0z4mf > div > div:nth-child(2) > div > div:nth-child(1) > div > button"))
            )
            timeframe_element.click()
            time.sleep(2)
        except Exception as e:
            logger.error(f"Erreur lors de la sélection de la période: {e}")
            return None

        try:
            date_selector = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "ul[aria-label='Début de la tendance'] > li > ul > li:nth-of-type(4)"))
            )
            date_selector.click()
            time.sleep(2)
        except Exception as e:
            logger.error(f"Erreur lors de la sélection de la date: {e}")
            return None
        time.sleep(5)  # Attendre que les tendances se chargent
        
        try:
        # Extraire les données des tendances
            export_button = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//*[@id='yDmH0d']/c-wiz/div[1]/div[5]/div[1]/c-wiz/div/div[1]/div[3]/div[2]/div[2]/div/div[1]/div/button"))
            )

            export_button.click()
            time.sleep(2)
        except Exception as e:
            logger.error(f"Erreur lors du clic sur le bouton d'exportation: {e}")
            return None
        
        try:
            download_button = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//*[@id='yDmH0d']/c-wiz/div[1]/div[5]/div[1]/c-wiz/div/div[1]/div[3]/div[2]/div[2]/div/div[2]/div/div/ul/li[1]"))
            )
            download_button.click()
            time.sleep(5)  # Augmenter le délai pour laisser le temps au téléchargement
        except Exception as e:
            logger.error(f"Erreur lors du clic sur le bouton de téléchargement: {e}")
            return None
        
        trends = []
        trend_elements = driver.find_elements(By.CSS_SELECTOR, "h3")
        for element in trend_elements:
            trends.append(element.text)
            
        return trends
        
    except TimeoutException:
        logger.error("Le chargement de la page a expiré.")
        return None
    except NoSuchElementException:
        logger.error("Aucun élément de tendance trouvé.")
        return None
    except Exception as e:
        logger.error(f"Erreur inattendue: {e}")
        return None
    finally:
        if driver:
            driver.quit()

def wait_for_download(download_path, timeout=30):
    """
    Attendre qu'un fichier soit téléchargé complètement
    
    Args:
        download_path (str): Chemin du dossier de téléchargement
        timeout (int): Timeout en secondes
        
    Returns:
        str: Chemin du fichier téléchargé ou None
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        if not os.path.exists(download_path):
            time.sleep(1)
            continue
            
        files = os.listdir(download_path)
        # Chercher les fichiers qui ne sont pas en cours de téléchargement (pas de .crdownload)
        complete_files = [f for f in files if not f.endswith('.crdownload')]
        if complete_files:
            latest_file = max([os.path.join(download_path, f) for f in complete_files], 
                            key=os.path.getctime)
            logger.info(f"Fichier téléchargé : {latest_file}")
            return latest_file
        time.sleep(1)
    
    logger.warning("Timeout: Le téléchargement n'a pas pu être confirmé")
    return None

def run_trends_scraper(geo='GB', timeframe='now 7-d', download_path=None):
    """
    Fonction principale pour exécuter le scraper de tendances
    
    Args:
        geo (str): Code géographique
        timeframe (str): Période de temps
        download_path (str): Chemin de téléchargement
        
    Returns:
        dict: Dictionnaire avec les tendances et le fichier téléchargé
    """
    if download_path is None:
        download_path = r"C:\Users\root\Desktop\dev\trendsource_ai\data_ingestion\trends\google"
    
    trends = fetch_google_trends_data(geo=geo, timeframe=timeframe, download_path=download_path)
    
    result = {
        'trends': trends,
        'downloaded_file': None,
        'success': trends is not None
    }
    
    if trends:
        logger.info(f"Tendances actuelles: {trends}")
        
        # Attendre et vérifier le fichier téléchargé
        downloaded_file = wait_for_download(download_path)
        if downloaded_file:
            logger.info(f"Fichier sauvegardé dans : {downloaded_file}")
            result['downloaded_file'] = downloaded_file
    else:
        logger.info("Aucune tendance trouvée.")
    
    return result

# Point d'entrée principal - ne s'exécute que si le script est lancé directement
if __name__ == "__main__":
    # Configuration par défaut pour l'exécution directe
    custom_download_path = r"C:\Users\root\Desktop\dev\trendsource_ai\data_ingestion\trends\google"
    
    # Exécuter le scraper
    result = run_trends_scraper(
        geo='GB',
        timeframe='now 7-d',
        download_path=custom_download_path
    )
    
    # Afficher les résultats
    if result['success']:
        print(f"✅ Scraping réussi!")
        print(f"📊 Tendances trouvées: {len(result['trends'])}")
        if result['downloaded_file']:
            print(f"📁 Fichier téléchargé: {result['downloaded_file']}")
    else:
        print("❌ Échec du scraping")