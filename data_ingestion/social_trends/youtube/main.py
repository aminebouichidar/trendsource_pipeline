import os
import time
import logging
from typing import List, Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

class YouTubeScraper:
    """Classe pour scraper les liens de vidéos YouTube"""
    
    def __init__(self, headless: bool = False, max_videos: int = 50):
        """
        Initialise le scraper YouTube
        
        Args:
            headless: Si True, exécute le navigateur en mode headless
            max_videos: Nombre maximum de vidéos à récupérer
        """
        self.headless = headless
        self.max_videos = max_videos
        self.driver = None
        self.wait = None
    
    def setup_driver(self) -> webdriver.Chrome:
        """Configure et initialise le driver Chrome avec des options appropriées"""
        try:
            options = Options()
            options.add_argument("--disable-notifications")
            options.add_argument("--disable-popup-blocking")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option('useAutomationExtension', False)
            options.add_argument("--start-maximized")
            
            if self.headless:
                options.add_argument("--headless")
                options.add_argument("--no-sandbox")
                options.add_argument("--disable-dev-shm-usage")
            
            # Définir un user agent réaliste
            options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            
            # Masquer le fait que c'est un navigateur automatisé
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            self.wait = WebDriverWait(driver, 10)
            logger.info("Driver Chrome initialisé avec succès")
            return driver
            
        except Exception as e:
            logger.error(f"Erreur lors de l'initialisation du driver: {e}")
            raise
    
    def navigate_to_youtube(self) -> bool:
        """Navigue vers YouTube et gère les cookies si nécessaire"""
        try:
            self.driver.get("https://www.youtube.com")
            logger.info("Navigation vers YouTube réussie")
            
            # Attendre que la page se charge
            self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            
            # Gérer le popup de cookies s'il apparaît
            try:
                accept_button = self.wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//button[contains(@aria-label, 'Accept') or contains(text(), 'Accept') or contains(@aria-label, 'Accepter')]"))
                )
                accept_button.click()
                logger.info("Popup de cookies accepté")
                time.sleep(2)
            except TimeoutException:
                logger.info("Aucun popup de cookies détecté")
            
            return True
            
        except Exception as e:
            logger.error(f"Erreur lors de la navigation vers YouTube: {e}")
            return False
    
    def search_videos(self, search_term: str) -> bool:
        """
        Effectue une recherche sur YouTube
        
        Args:
            search_term: Terme de recherche
            
        Returns:
            True si la recherche a réussi, False sinon
        """
        try:
            # Attendre que le champ de recherche soit présent
            search_input = self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[name='search_query']"))
            )
            
            # Effacer le champ et saisir le terme de recherche
            search_input.clear()
            search_input.send_keys(search_term)
            search_input.send_keys(Keys.ENTER)
            
            logger.info(f"Recherche effectuée pour: {search_term}")
            
            # Attendre que les résultats se chargent
            self.wait.until(
                EC.presence_of_element_located((By.TAG_NAME, "ytd-video-renderer"))
            )
            
            return True
            
        except TimeoutException:
            logger.error("Timeout lors de la recherche")
            return False
        except Exception as e:
            logger.error(f"Erreur lors de la recherche: {e}")
            return False
    
    def scroll_and_load_videos(self) -> None:
        """Fait défiler la page pour charger plus de vidéos"""
        try:
            logger.info("Défilement de la page pour charger plus de vidéos...")
            
            last_height = self.driver.execute_script("return document.documentElement.scrollHeight")
            scroll_attempts = 0
            max_scroll_attempts = 5
            
            while scroll_attempts < max_scroll_attempts:
                # Défiler vers le bas
                self.driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight);")
                time.sleep(2)
                
                # Calculer la nouvelle hauteur de défilement
                new_height = self.driver.execute_script("return document.documentElement.scrollHeight")
                
                if new_height == last_height:
                    scroll_attempts += 1
                    logger.info(f"Aucun nouveau contenu chargé (tentative {scroll_attempts}/{max_scroll_attempts})")
                else:
                    scroll_attempts = 0  # Reset si nouveau contenu trouvé
                    logger.info("Nouveau contenu chargé")
                
                last_height = new_height
                
        except Exception as e:
            logger.error(f"Erreur lors du défilement: {e}")
    
    def extract_video_links(self) -> List[str]:
        """
        Extrait les liens des vidéos de la page de résultats
        
        Returns:
            Liste des liens des vidéos
        """
        links = []
        
        try:
            # Récupérer tous les éléments de vidéo
            video_elements = self.driver.find_elements(By.CSS_SELECTOR, "ytd-video-renderer")
            logger.info(f"Trouvé {len(video_elements)} éléments vidéo")
            
            for i, video_element in enumerate(video_elements[:self.max_videos]):
                try:
                    # Faire défiler jusqu'à l'élément pour s'assurer qu'il est visible
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", video_element)
                    time.sleep(0.5)
                    
                    # Survoler l'élément
                    ActionChains(self.driver).move_to_element(video_element).perform()
                    time.sleep(0.5)
                    
                    # Trouver le lien de la vidéo dans cet élément - essayer plusieurs sélecteurs
                    link_element = None
                    selectors = ["a#video-title", "a[id='video-title']", "h3 a", "a[href*='/watch?v=']"]
                    
                    for selector in selectors:
                        try:
                            link_element = video_element.find_element(By.CSS_SELECTOR, selector)
                            break
                        except NoSuchElementException:
                            continue
                    
                    if link_element:
                        video_url = link_element.get_attribute("href")
                        
                        if video_url and video_url not in links and "/watch?v=" in video_url:
                            links.append(video_url)
                            logger.info(f"Lien {len(links)} extrait: {video_url}")
                    else:
                        logger.warning(f"Aucun lien trouvé pour la vidéo {i+1}")
                    
                except (NoSuchElementException, TimeoutException) as e:
                    logger.warning(f"Impossible d'extraire le lien pour la vidéo {i+1}: {e}")
                    continue
                except Exception as e:
                    logger.error(f"Erreur inattendue lors de l'extraction de la vidéo {i+1}: {e}")
                    continue
            
            logger.info(f"Total de {len(links)} liens extraits")
            return links
            
        except Exception as e:
            logger.error(f"Erreur lors de l'extraction des liens: {e}")
            return links
    
    def scrape_videos(self, search_term: str) -> List[str]:
        """
        Méthode principale pour scraper les vidéos YouTube
        
        Args:
            search_term: Terme de recherche
            
        Returns:
            Liste des liens des vidéos
        """
        try:
            self.driver = self.setup_driver()
            
            if not self.navigate_to_youtube():
                return []
            
            if not self.search_videos(search_term):
                return []
            
            # Attendre un peu pour que la page se charge complètement
            time.sleep(3)
            
            # Faire défiler pour charger plus de vidéos
            self.scroll_and_load_videos()
            
            # Extraire les liens
            links = self.extract_video_links()
            
            return links
            
        except Exception as e:
            logger.error(f"Erreur lors du scraping: {e}")
            return []
        
        finally:
            self.cleanup()
    
    def cleanup(self) -> None:
        """Nettoie les ressources"""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Driver fermé proprement")
            except Exception as e:
                logger.error(f"Erreur lors de la fermeture du driver: {e}")

def save_links_to_file(links: List[str], search_term: str, filename: Optional[str] = None) -> None:
    """
    Sauvegarde les liens dans un fichier
    
    Args:
        links: Liste des liens à sauvegarder
        search_term: Terme de recherche utilisé
        filename: Nom du fichier (optionnel)
    """
    if not filename:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filename = f"youtube_links_{search_term}_{timestamp}.txt"
    
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(f"# Liens YouTube pour la recherche: {search_term}\n")
            f.write(f"# Date: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# Total: {len(links)} liens\n\n")
            
            for i, link in enumerate(links, 1):
                f.write(f"{i}. {link}\n")
        
        logger.info(f"Liens sauvegardés dans: {filename}")
        
    except Exception as e:
        logger.error(f"Erreur lors de la sauvegarde: {e}")

def main():
    """Fonction principale"""
    try:
        # Configuration
        search_terms = ["smartphone", "apple", "iphone"]
        max_videos = 20  # Réduit pour éviter les timeouts
        headless_mode = False  # Changer à True pour mode headless
        save_to_file = True  # Sauvegarder les résultats dans des fichiers
        
        all_links = {}  # Dictionnaire pour stocker tous les liens par terme de recherche
        
        for search_term in search_terms:
            logger.info(f"Début du scraping pour '{search_term}'")
            
            # Créer et utiliser le scraper pour chaque terme
            scraper = YouTubeScraper(headless=headless_mode, max_videos=max_videos)
            video_links = scraper.scrape_videos(search_term)
            
            # Stocker les résultats
            all_links[search_term] = video_links
            
            # Afficher les résultats
            if video_links:
                logger.info(f"Scraping terminé avec succès pour '{search_term}'. {len(video_links)} liens trouvés:")
                for i, link in enumerate(video_links, 1):
                    print(f"{search_term} - {i}. {link}")
                
                # Sauvegarder dans un fichier si demandé
                if save_to_file:
                    save_links_to_file(video_links, search_term)
                    
            else:
                logger.warning(f"Aucun lien trouvé pour '{search_term}'")
            
            # Pause entre les recherches pour éviter la détection
            if search_term != search_terms[-1]:  # Pas de pause après le dernier terme
                logger.info("Pause de 5 secondes avant la prochaine recherche...")
                time.sleep(5)
        
        # Résumé final
        total_links = sum(len(links) for links in all_links.values())
        logger.info(f"\n=== RÉSUMÉ FINAL ===")
        logger.info(f"Total de {total_links} liens récupérés")
        for term, links in all_links.items():
            logger.info(f"  - {term}: {len(links)} liens")
            
    except KeyboardInterrupt:
        logger.info("Interruption par l'utilisateur")
    except Exception as e:
        logger.error(f"Erreur dans la fonction principale: {e}")

if __name__ == "__main__":
    main()