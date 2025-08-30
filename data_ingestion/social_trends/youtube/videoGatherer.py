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
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException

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

def scroll_and_load_videos(driver):
    """Fait défiler la page pour charger plus de vidéos"""
    try:
        logger.info("Défilement de la page pour charger plus de vidéos...")

        last_height = driver.execute_script("return document.documentElement.scrollHeight")
        scroll_attempts = 0
        max_scroll_attempts = 5

        while scroll_attempts < max_scroll_attempts:
            # Défiler vers le bas
            driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight);")
            time.sleep(2)

            # Calculer la nouvelle hauteur de défilement
            new_height = driver.execute_script("return document.documentElement.scrollHeight")

            if new_height == last_height:
                scroll_attempts += 1
                logger.info(f"Aucun nouveau contenu chargé (tentative {scroll_attempts}/{max_scroll_attempts})")
            else:
                scroll_attempts = 0  # Reset si nouveau contenu trouvé
                logger.info("Nouveau contenu chargé")

            last_height = new_height

    except Exception as e:
        logger.error(f"Erreur lors du défilement: {e}")

def getIntoElement(driver):
    videoLinks = []
    scroll_and_load_videos(driver)
    time.sleep(10)
    divElement = WebDriverWait(driver, 10).until(
        EC.presence_of_all_elements_located((By.CSS_SELECTOR, "ytd-video-renderer"))
    )
    for i, video_element in enumerate(divElement):
        time.sleep(.9)
        try:
            hover_element = video_element
            actions = ActionChains(driver)
            actions.move_to_element(hover_element).perform()

            try:
                selectors = ["a#video-title", "a[id='video-title']", "h3 a", "a[href*='/watch?v=']"]
                    
                for selector in selectors:
                    try:
                        link_element = video_element.find_element(By.CSS_SELECTOR, selector)
                        break
                    except NoSuchElementException:
                        continue
                
                if link_element:
                    video_url = link_element.get_attribute("href")
                    
                    if video_url and video_url not in videoLinks and "/watch?v=" in video_url:
                        videoLinks.append(video_url)
                        logger.info(f"Lien {len(videoLinks)} extrait: {video_url}")
                else:
                    logger.warning(f"Aucun lien trouvé pour la vidéo {i+1}")
            except Exception as e:
                logger.error("error while working on this stuff")

        except Exception as e:
            logger.error("Error while gathering links, can you verify this errors : {e}")
        time.sleep(.9)

def main():
    driver = setup_driver()
    driver.get("https://www.youtube.com/results?search_query=smart+watch")
    getIntoElement(driver)
    driver.quit()

if __name__ == "__main__":
    main()