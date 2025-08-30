import os
import time
import logging
from seleniumwire import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
import json
import platform
import requests
import pandas as pd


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

def saveJson(object, filename, option):
    match option:
        case 1:
            """Save object to a JSON file."""
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(object, f, ensure_ascii=False, indent=4)
                logger.info(f"Data successfully saved to {filename}")
            except Exception as e:
                logger.error(f"Error saving data to {filename}: {str(e)}")
        case 2:
            try:
                os.makedirs(os.path.dirname(filename), exist_ok=True)
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(object, f, ensure_ascii=False, indent=4)
                logger.info(f"✅ Données sauvegardées dans {filename}")
            except Exception as e:
                logger.error(f"❌ Erreur lors de la sauvegarde dans {filename} : {str(e)}")

def captureWire(driver, link):
    """Capture les requêtes réseau lors de la visite d'un lien."""
    try:
        # Effacer les requêtes précédentes
        driver.requests.clear()
        
        logger.info(f"Visite du lien: {link}")
        driver.get(link)
        
        # Attendre que la page se charge
        time.sleep(3)  # Attendre 3 secondes pour que les requêtes se complètent
        
        # Créer une liste pour stocker les informations sur les requêtes
        requests_data = []
        
        for request in driver.requests:
            if request.response:
                try:
                    request_info = {
                        "url": request.url,
                        "method": request.method,
                        "status_code": request.response.status_code,
                        "content_type": request.response.headers.get('Content-Type', '')
                    }
                    if request_info["url"].startswith("https://trends.pinterest.com/metrics/?terms="):
                        requests_data.append(request_info)
                except Exception as e:
                    logger.warning(f"Erreur lors de la capture d'une requête: {str(e)}")
        
        return {
            "url": link,
            "requests": requests_data
        }
    except Exception as e:
        logger.error(f"Erreur lors de la capture des requêtes pour {link}: {str(e)}")
        return {
            "url": link,
            "requests": [],
            "error": str(e)
        }

def readLinksFromJson(filename, option):
    """Read links from a JSON file."""
    match option:
        case 1:
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    content = json.load(f)
                
                # Vérifier si le contenu est une liste et extraire les liens
                if isinstance(content, list):
                    links = []
                    for item in content:
                        if isinstance(item, list):
                            # Si l'item est une liste, parcourir ses éléments
                            for subitem in item:
                                if isinstance(subitem, dict) and "link" in subitem:
                                    links.append(subitem["link"])
                        elif isinstance(item, dict) and "link" in item:
                            links.append(item["link"])
                    return links
                else:
                    logger.error(f"Format de fichier JSON inattendu dans {filename}")
                    return []
            except Exception as e:
                logger.error(f"Error reading links from {filename}: {str(e)}")
                return []
        case 2:
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    content = json.load(f)
                
                # Vérifier si le contenu est une liste et extraire les liens
                if isinstance(content, list):
                    links = []
                    for item in content:
                        if isinstance(item, dict) and "requests" in item:
                            for request in item["requests"]:
                                if isinstance(request, dict) and "url" in request:
                                    links.append(request["url"])
                    return links
                else:
                    logger.error(f"Format de fichier JSON inattendu dans {filename}")
                    return []
            except Exception as e:
                logger.error(f"Error reading links from {filename}: {str(e)}")
                return []
            
def timeSeriesGatherer(driver, capture_file):
    """Récupère et enregistre les données de séries temporelles à partir des liens capturés."""
    try:
        os.makedirs("datas", exist_ok=True)
        links = readLinksFromJson(capture_file, 2)
        logger.info(f"Nombre de liens API trouvés: {len(links)}")

        for index, link in enumerate(links):
            try:
                time.sleep(5)
                logger.info(f"Récupération des données depuis: {link}")
                
                response = requests.get(link)
                if response.status_code != 200:
                    logger.error(f"Échec de la requête API, statut: {response.status_code}")
                    continue
                
                data = response.json()

                # Si la réponse est une liste, on la traite directement
                if isinstance(data, list) and len(data) > 0 and "counts" in data[0]:
                    counts_data = data[0]["counts"]
                    # search_term = f"term_{index}"  # Nom générique, à remplacer si possible
                    search_term = link.split("terms=")[-1].replace("%20", " ").replace("%2B", " ")
                    search_term = search_term.split("&")[0]
                # Sinon, on vérifie la structure classique
                elif isinstance(data, dict) and "counts" in data:
                    counts_data = data["counts"]
                    search_term = data.get("term", f"term_{index}")

                else:
                    logger.error(f"Structure de données inattendue pour {link}")
                    continue

                results = []
                for count in counts_data:
                    results.append({
                        'term': search_term,
                        'date': count['date'],
                        'count': count['count'],
                        'normalized_count': count['normalizedCount'],
                        'upper_bound': count.get('predictedUpperBoundNormalizedCount'),
                        'lower_bound': count.get('predictedLowerBoundNormalizedCount')
                    })

                df = pd.DataFrame(results)
                df['date'] = pd.to_datetime(df['date'])

                output_filename = f"datas/{search_term}.json"
                saveJson(results, output_filename, option=2)
                logger.info(f"Données enregistrées pour {search_term}")

            except Exception as e:
                logger.error(f"Erreur lors du traitement du lien {link} : {str(e)}")

    except Exception as e:
        logger.error(f"Erreur générale dans timeSeriesGatherer : {str(e)}")

def main():
    try:
        # Initialiser le driver
        driver = setup_driver()
        
        # Lire les liens depuis le fichier JSON
        links = readLinksFromJson("analyses.json", 1)
        if not links:
            logger.error("Aucun lien trouvé. Vérifiez le fichier analyses.json")
            driver.quit()
            return
        
        logger.info(f"Nombre de liens trouvés: {len(links)}")
        
        # Collecter les captures pour chaque lien
        captures = []
        for link in links:
            link_capture = captureWire(driver, link)
            captures.append(link_capture)
            # Petite pause entre chaque lien pour éviter de surcharger le navigateur
            time.sleep(1)
        
        # Sauvegarder les résultats
        logger.info("Wire process done")
        logger.info("-------------------------------------")
        saveJson(captures, "captures.json", option=1)
        logger.info("Capture terminée avec succès")
        
        # Récupérer les données de séries temporelles
        time.sleep(3)
        try:
            timeSeriesGatherer(driver, "captures.json")
            logger.info("Récupération des séries temporelles terminée")
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des séries temporelles: {str(e)}")
        
        time.sleep(3)  # Attente réduite à 3 secondes au lieu de 13
    except Exception as e:
        logger.error(f"Erreur dans la fonction principale: {str(e)}")
    finally:
        # S'assurer que le driver est fermé même en cas d'erreur
        if 'driver' in locals():
            driver.quit()
            logger.info("Driver fermé")

if __name__ == "__main__":
    main()