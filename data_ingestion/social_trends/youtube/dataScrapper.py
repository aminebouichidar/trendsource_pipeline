import os
import time
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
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
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_experimental_option("detach", True)
    options.add_argument("--headless")  # Décommenter pour exécution sans interface graphique
    
    # User-Agent pour éviter la détection
    options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    logger.info("Utilisation d'un profil Chrome temporaire pour éviter les conflits")
    
    # Spécifier le chemin vers le binaire Chrome si nécessaire (optionnel)
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if os.path.exists(chrome_path):
        options.binary_location = chrome_path
        logger.info(f"Utilisation du binaire Chrome à: {chrome_path}")

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        
        # Désactiver la détection de WebDriver
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        return driver
    except Exception as e:
        logger.error(f"Erreur lors de l'initialisation du driver Chrome: {str(e)}")
        
        # Tentative avec un ChromeDriver spécifique si l'installation automatique échoue
        try:
            logger.info("Tentative avec un service ChromeDriver direct...")
            service = Service("chromedriver.exe")
            driver = webdriver.Chrome(service=service, options=options)
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            return driver
        except Exception as e2:
            logger.error(f"Deuxième erreur d'initialisation: {str(e2)}")
            raise

def openTextFile(file_path):
    """Lit les liens YouTube depuis un fichier texte"""
    links = []
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            for line in file:
                # Supprimer les espaces et retours à la ligne
                link = line.strip()
                # Ajouter le lien s'il n'est pas vide
                if link:
                    links.append(link)
    
    except FileNotFoundError:
        logger.error(f"Erreur : Le fichier '{file_path}' n'a pas été trouvé.")
        return []
    
    except IOError:
        logger.error(f"Erreur : Impossible de lire le fichier '{file_path}'.")
        return []
    
    logger.info(f"{len(links)} liens trouvés dans le fichier")
    return links

def scroll_to_load_comments(driver, max_scrolls=100):
    """Fait défiler la page pour charger les commentaires"""
    logger.info("Chargement des commentaires...")
    
    # Attendre que la section commentaires soit visible
    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "#comments"))
        )
    except TimeoutException:
        logger.warning("Section commentaires non trouvée")
        return
    
    # Faire défiler pour charger plus de commentaires
    last_height = driver.execute_script("return document.documentElement.scrollHeight")
    scrolls = 0
    
    while scrolls < max_scrolls:
        # Défiler vers le bas
        driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight);")
        time.sleep(2)
        
        # Calculer la nouvelle hauteur de défilement
        new_height = driver.execute_script("return document.documentElement.scrollHeight")
        
        if new_height == last_height:
            break
            
        last_height = new_height
        scrolls += 1
    
    # Remonter un peu pour voir les commentaires
    driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight * 0.7);")
    time.sleep(1)

def gatherData(driver, url):
    """Collecte les données d'une vidéo YouTube"""
    try:
        logger.info(f"Traitement de: {url}")
        
        # Attendre que la page se charge complètement
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "h1.ytd-watch-metadata"))
        )
        
        # Récupérer le titre
        title_element = driver.find_element(By.CSS_SELECTOR, "h1.ytd-watch-metadata")
        title = title_element.text
        
        # Cliquer sur la description pour l'étendre
        try:
            description_box = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "#description-inline-expander"))
            )
            driver.execute_script("arguments[0].click();", description_box)
            logger.info("Description étendue")
            time.sleep(2)
        except (TimeoutException, NoSuchElementException):
            logger.warning("Impossible d'étendre la description")
        
        # Récupérer les vues et la date de publication
        try:
            views_element = driver.find_element(By.CSS_SELECTOR, "#info span:nth-child(1)")
            views = views_element.text
        except NoSuchElementException:
            try:
                # Sélecteur alternatif pour les vues
                views_element = driver.find_element(By.CSS_SELECTOR, ".view-count")
                views = views_element.text
            except NoSuchElementException:
                views = "Non disponible"
        
        try:
            date_element = driver.find_element(By.CSS_SELECTOR, "#info span:nth-child(3)")
            publishing_date = date_element.text
        except NoSuchElementException:
            publishing_date = "Non disponible"
        
        # Récupérer la description complète
        try:
            description_element = driver.find_element(By.CSS_SELECTOR, "#description-inline-expander")
            description = description_element.text
        except NoSuchElementException:
            try:
                # Sélecteur alternatif pour la description
                description_element = driver.find_element(By.CSS_SELECTOR, "#description")
                description = description_element.text
            except NoSuchElementException:
                description = "Non disponible"
        
        # Charger et récupérer les commentaires
        scroll_to_load_comments(driver)
        
        comments_data = []
        try:
            comment_elements = driver.find_elements(By.CSS_SELECTOR, "ytd-comment-thread-renderer")
            logger.info(f"Trouvé {len(comment_elements)} commentaires")
            
            for i, comment in enumerate(comment_elements):  # Limiter à 10 commentaires
                try:
                    author_element = comment.find_element(By.CSS_SELECTOR, "#author-text")
                    content_element = comment.find_element(By.CSS_SELECTOR, "#content-text")
                    comment_date = comment.find_element(By.CSS_SELECTOR, "#published-time-text")
                    
                    comment_data = {
                        "author": author_element.text.strip(),
                        "content": content_element.text.strip(),
                        "comment date": comment_date.text.strip(),
                    }
                    comments_data.append(comment_data)
                    
                except NoSuchElementException as e:
                    logger.warning(f"Erreur lors de la récupération du commentaire {i+1}: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des commentaires: {str(e)}")
        
        # Compiler toutes les données
        video_data = {
            "url": url,
            "title": title,
            "views": views,
            "publishing_date": publishing_date,
            "description": description,
            "comments": comments_data,
            "total_comments": len(comments_data),
            "timestamp": time.time()
        }
        
        logger.info(f"Données collectées: {title}")
        return video_data
        
    except TimeoutException:
        logger.error(f"Timeout lors du chargement de la page: {url}")
        return None
    except Exception as e:
        logger.error(f"Erreur lors de la collecte des données pour {url}: {str(e)}")
        return None

def save_data_to_json(all_data, filename="youtube_data.json"):
    """Sauvegarde les données dans un fichier JSON"""
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        logger.info(f"Données sauvegardées dans {filename}")
    except Exception as e:
        logger.error(f"Erreur lors de la sauvegarde: {str(e)}")

def main():
    """Fonction principale"""
    driver = None
    all_video_data = []
    
    try:
        driver = setup_driver()
        links = openTextFile("youtube_links_Test.txt")
        
        if not links:
            logger.error("Aucun lien trouvé dans le fichier")
            return
        
        for i, link in enumerate(links, 1):
            logger.info(f"Traitement de la vidéo {i}/{len(links)}")
            
            try:
                driver.get(link)
                time.sleep(3)  # Attendre le chargement de la page
                
                video_data = gatherData(driver, link)
                if video_data:
                    all_video_data.append(video_data)
                    print(f"\n--- Vidéo {i} ---")
                    print(f"Titre: {video_data['title']}")
                    print(f"Vues: {video_data['views']}")
                    print(f"Date: {video_data['publishing_date']}")
                    print(f"Commentaires collectés: {video_data['total_comments']}")
                
                # Pause entre les vidéos pour éviter la détection
                time.sleep(2)
                
            except Exception as e:
                logger.error(f"Erreur lors du traitement de {link}: {str(e)}")
                continue
        
        # Sauvegarder toutes les données
        if all_video_data:
            save_data_to_json(all_video_data)
            logger.info(f"Collecte terminée. {len(all_video_data)} vidéos traitées avec succès.")
        else:
            logger.warning("Aucune donnée collectée")
            
    except Exception as e:
        logger.error(f"Erreur générale: {str(e)}")
    
    finally:
        if driver:
            logger.info("Fermeture du navigateur")
            driver.quit()

if __name__ == "__main__":
    main()