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

def openFile(file_path):
    """Ouvrir le fichier TXT contenant les liens."""
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            lines = file.readlines()
        return [line.strip() for line in lines]
    except FileNotFoundError:
        logger.error(f"Le fichier {file_path} n'a pas été trouvé")
        return []
    except Exception as e:
        logger.error(f"Erreur lors de l'ouverture du fichier: {e}")
        return []

def prepareLink(links):
    """Prépare les liens TikTok en utilisant un format standardisé."""
    base_url = "https://www.tiktok.com/@thegizmoguru/video/"
    newLinks = []
    for link in links:
        try:
            # Extraction de l'ID de vidéo après la dernière barre oblique
            if "/" in link:
                video_ID = link.split("/")[-1]
            else:
                video_ID = link
            
            # Nettoyage des paramètres de requête s'ils existent
            video_ID = video_ID.split("?")[0]
            
            newlink = base_url + video_ID
            newLinks.append(newlink)
        except Exception as e:
            logger.error(f"Erreur lors de la préparation du lien {link}: {e}")
    
    return newLinks

def data_scraper(driver, link):
    """Extrait les données d'une page TikTok, incluant la description et les commentaires avec leurs réponses."""
    posts = {}
    # Initialiser l'entrée pour ce lien
    posts[link] = {
        "description": "NaN",
        "comments": []
    }
    
    try:
        # Navigation vers la page
        logger.info(f"Accès à {link}")
        driver.get(link)
        
        # Attente et extraction de la description
        try:
            description_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div[data-e2e='browse-video-desc']"))
            )
            posts[link]["description"] = description_element.text
            logger.info("Description extraite avec succès")
        except TimeoutException:
            logger.warning("Timeout lors de l'attente de la description")
        except Exception as e:
            logger.error(f"Erreur lors de l'extraction de la description: {e}")
        
        # Attente et extraction des commentaires et leurs réponses
        time.sleep(10)
        try:
            # Attendre que les commentaires se chargent
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)  # Attendre que tout soit chargé après le défilement
    
            time.sleep(10)
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".css-13wx63w-DivCommentObjectWrapper"))
            )
            
            # Récupérer tous les commentaires
            comments = driver.find_elements(By.CSS_SELECTOR, ".css-13wx63w-DivCommentObjectWrapper")
            logger.info(f"Nombre de commentaires trouvés: {len(comments)}")
            
            # Traiter chaque commentaire
            for i, comment_element in enumerate(comments):
                try:
                    # Extraire le texte du commentaire
                    comment_text = comment_element.find_element(By.CSS_SELECTOR, 
                                                              "span[data-e2e='comment-level-1']").text
                    
                    # Initialiser la structure pour ce commentaire
                    comment_data = {
                        "text": comment_text,
                        "replies": []
                    }
                    
                    # Vérifier si le commentaire a des réponses
                    try:
                        # Vérifier si le bouton de réponses existe
                        # reply_buttons = comment_element.find_elements(By.CSS_SELECTOR, ".css-9kgp5o-DivReplyContainer") #contains réponse
                        reply_buttons = comment_element.find_elements(By.XPATH, "//span[contains(., 'Afficher ')]")
                        if reply_buttons:
                            # Cliquer sur le bouton pour afficher les réponses
                            time.sleep(2)
                            reply_buttons[0].click()
                            logger.info(f"Clic sur le bouton de réponses pour le commentaire {i+1}")
                            
                            # Attendre que les réponses se chargent
                            time.sleep(2)
                            
                            # Récupérer toutes les réponses
                            try:
                                # Attendre que les réponses soient présentes dans le DOM
                                WebDriverWait(driver, 10).until(
                                    EC.presence_of_element_located((By.CSS_SELECTOR, "span[data-e2e='comment-level-2']"))
                                )
                                
                                # Une fois que les éléments sont présents, les récupérer
                                replies = driver.find_elements(By.CSS_SELECTOR, "span[data-e2e='comment-level-2']")
                                
                                # Extraire le texte de chaque réponse
                                for reply in replies:
                                    reply_text = reply.text
                                    comment_data["replies"].append(reply_text)
                                
                                logger.info(f"Nombre de réponses trouvées pour le commentaire {i+1}: {len(comment_data['replies'])}")
                            except Exception as e:
                                logger.error(f"Error while extracting replies for the comment: {comment_text[:50]}... - Error: {str(e)}")
                    except Exception as e:
                        logger.error(f"Erreur lors de l'extraction des réponses au commentaire {i+1}: {e}")
                    
                    # Ajouter ce commentaire au dictionnaire de commentaires
                    posts[link]["comments"].append(comment_data)
                    
                except Exception as e:
                    logger.error(f"Erreur lors de l'extraction du commentaire {i+1}: {e}")
            
            logger.info(f"Extraction de {len(posts[link]['comments'])} commentaires terminée")
            
        except TimeoutException:
            logger.warning("Timeout lors de l'attente des commentaires")
        except Exception as e:
            logger.error(f"Erreur lors de l'extraction des commentaires: {e}")

        # Ajout d'une pause pour éviter d'être détecté comme un bot
        time.sleep(2)
        
    except Exception as e:
        logger.error(f"Erreur générale lors du scraping de {link}: {e}")
    
    return posts

def save_results(posts, output_file="results.json"):
    """Sauvegarde les résultats dans un fichier JSON."""
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(posts, f, ensure_ascii=False, indent=4)
        logger.info(f"Résultats sauvegardés dans {output_file}")
    except Exception as e:
        logger.error(f"Erreur lors de la sauvegarde des résultats: {e}")

def main():
    # Initialisation
    driver = setup_driver()
    all_posts = {}
    
    try:
        # Ouverture et préparation des liens
        links = openFile("testPost.txt")
        if not links:
            logger.error("Aucun lien trouvé ou fichier inaccessible")
            return
        
        newLinksTable = prepareLink(links)
        logger.info(f"Nombre de liens à traiter: {len(newLinksTable)}")
        
        # Traitement de chaque lien
        for link in newLinksTable:
            post_data = data_scraper(driver, link)
            all_posts.update(post_data)
        
        # Sauvegarde des résultats
        save_results(all_posts)
        
    except Exception as e:
        logger.error(f"Erreur dans le processus principal: {e}")
    finally:
        # Fermeture du navigateur
        driver.quit()
        logger.info("Processus terminé")

if __name__ == "__main__":
    main()