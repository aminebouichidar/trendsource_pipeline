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

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

def openFile(file_path):
    """Ouvrir le fichier TXT contenant les liens."""
    with open(file_path, 'r', encoding='utf-8') as file:
        lines = file.readlines()
    return [line.strip() for line in lines]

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

def postLinks(driver):
    """Récupère les liens à partir des éléments <blockquote>"""
    posts = []
    try:
        post_elements = WebDriverWait(driver, 10).until(
            EC.presence_of_all_elements_located((By.TAG_NAME, "blockquote"))
        )
        for post in post_elements:
            cite_value = post.get_attribute("cite")
            if cite_value:
                posts.append(cite_value)
        logger.info(f"{len(posts)} liens extraits depuis blockquote.")
    except TimeoutException:
        logger.warning("Aucun élément <blockquote> trouvé sur la page.")
    return posts

def openLinks(driver, link):
    try:
        driver.get(link)
    except Exception as e:
        logger.error(f"Erreur lors de l'ouverture du lien {link} : {e}")

def save_links_to_file(links, file_path="posts.txt"):
    """Savgarder les liens dans un fichier"""
    if not links:
            logger.warning("Aucun lien à sauvegarder.")
            return
    try:
        with open(file_path, 'a', encoding='utf-8') as f:
            for link in links:
                f.write(f"{link}\n")
        logger.info(f"Liens sauvegardés dans {file_path}")
    except Exception as e:
            logger.error(f"Erreur lors de la sauvegarde des liens: {e}")

def categoryData(driver):
    try:
        # Récupérer le nom de la catégorie (on prend le premier h1 trouvé)
        category_element = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.TAG_NAME, "h1"))
        )
        category_name = category_element.text.strip()

        # Récupérer les métriques
        metrics_data = {}
        metrics_elements = WebDriverWait(driver, 10).until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, ".InsightEchart_container__fMR94 > div:nth-of-type(1) > div"))
        )

        for element in metrics_elements:
            try:
                metric_name = element.find_element(By.CLASS_NAME, "creative-component-single-line").text.strip()
                metric_value = element.find_element(By.TAG_NAME, "strong").text.strip()
                metrics_data[metric_name] = metric_value
            except Exception as e:
                print(f"Erreur lors de l'extraction d'une métrique : {e}")

        # Regrouper le tout dans un dictionnaire
        result = {
            "category_name": category_name,
            "metrics": metrics_data
        }

        return result

    except Exception as e:
        print(f"Erreur dans categoryData : {e}")
        return None

def addDatatoJson(result, filename):
    try:
        # Vérifier si le fichier existe déjà
        if os.path.exists(filename):
            with open(filename, 'r', encoding='utf-8') as file:
                try:
                    data = json.load(file)
                    if not isinstance(data, list):
                        data = [data]
                except json.JSONDecodeError:
                    data = []
        else:
            data = []

        # Ajouter le nouveau résultat
        data.append(result)

        # Sauvegarder dans le fichier
        with open(filename, 'w', encoding='utf-8') as file:
            json.dump(data, file, ensure_ascii=False, indent=4)

        print(f"Données ajoutées avec succès à {filename}")
        
    except Exception as e:
        print(f"Erreur lors de l'ajout des données au fichier JSON : {e}")



def main():
    driver = setup_driver()
    links = openFile("linksTest.txt")

    for link in links:
        logger.info(f"Ouverture du lien : {link}")
        openLinks(driver, link)
        posts = postLinks(driver)
        # logger.info(f"Liens extraits : {posts}")
        results = categoryData(driver)
        addDatatoJson(results, "ads_engagementMetrics.json")
        # print(results)
        time.sleep(2)
        save_links_to_file(posts, file_path="posts.txt")
    driver.quit()

if __name__ == "__main__":
    main()