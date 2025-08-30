#!/usr/bin/env python3
"""
Script pour rechercher des vidéos YouTube et récupérer leurs informations détaillées
Utilise l'API YouTube Data v3

Requirements:
- pip install google-api-python-client
- Clé API YouTube Data v3 (https://console.cloud.google.com/)
"""

import json
import sys
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


class YouTubeSearcher:
    def __init__(self, api_key):
        """
        Initialise le client YouTube API
        
        Args:
            api_key (str): Clé API YouTube Data v3
        """
        self.api_key = api_key
        self.youtube = build('youtube', 'v3', developerKey=api_key)
    
    def search_videos(self, query, max_results=25, region_code='FR', 
                     relevance_language='fr', order='relevance'):
        """
        Recherche des vidéos par mot-clé
        
        Args:
            query (str): Terme de recherche
            max_results (int): Nombre max de résultats (max 50)
            region_code (str): Code pays pour la recherche
            relevance_language (str): Langue de pertinence
            order (str): Ordre de tri ('relevance', 'date', 'rating', 'viewCount', 'title')
        
        Returns:
            list: Liste des IDs de vidéos trouvées
        """
        try:
            # Recherche des vidéos
            search_response = self.youtube.search().list(
                q=query,
                part='id,snippet',
                maxResults=max_results,
                type='video',
                regionCode=region_code,
                relevanceLanguage=relevance_language,
                order=order,
                videoCaption='any'  # Inclut les vidéos avec et sans sous-titres
            ).execute()
            
            video_ids = []
            basic_info = []
            
            for search_result in search_response.get('items', []):
                video_id = search_result['id']['videoId']
                video_ids.append(video_id)
                
                # Informations de base du snippet
                snippet = search_result['snippet']
                basic_info.append({
                    'video_id': video_id,
                    'title': snippet['title'],
                    'description': snippet['description'],
                    'channel_title': snippet['channelTitle'],
                    'published_at': snippet['publishedAt'],
                    'thumbnails': snippet['thumbnails']
                })
            
            return video_ids, basic_info
            
        except HttpError as e:
            print(f"Erreur HTTP lors de la recherche: {e}")
            return [], []
    
    def get_video_details(self, video_ids):
        """
        Récupère les détails complets des vidéos (statistiques, sous-titres, etc.)
        
        Args:
            video_ids (list): Liste des IDs de vidéos
        
        Returns:
            dict: Détails des vidéos
        """
        try:
            # Appel à l'API videos.list pour récupérer les statistiques
            videos_response = self.youtube.videos().list(
                part='statistics,snippet,contentDetails',
                id=','.join(video_ids)
            ).execute()
            
            video_details = {}
            
            for video in videos_response.get('items', []):
                video_id = video['id']
                statistics = video.get('statistics', {})
                content_details = video.get('content_details', {})
                
                # Vérifier si les sous-titres sont disponibles
                captions_available = content_details.get('caption', 'false') == 'true'
                
                video_details[video_id] = {
                    'view_count': statistics.get('viewCount', 'N/A'),
                    'like_count': statistics.get('likeCount', 'N/A'),
                    'dislike_count': statistics.get('dislikeCount', 'N/A'),
                    'comment_count': statistics.get('commentCount', 'N/A'),
                    'duration': content_details.get('duration', 'N/A'),
                    'captions_available': captions_available
                }
            
            return video_details
            
        except HttpError as e:
            print(f"Erreur HTTP lors de la récupération des détails: {e}")
            return {}
    
    def get_video_captions(self, video_id):
        """
        Récupère la liste des sous-titres disponibles pour une vidéo
        
        Args:
            video_id (str): ID de la vidéo
        
        Returns:
            list: Liste des sous-titres disponibles
        """
        try:
            captions_response = self.youtube.captions().list(
                part='snippet',
                videoId=video_id
            ).execute()
            
            captions = []
            for caption in captions_response.get('items', []):
                snippet = caption['snippet']
                captions.append({
                    'id': caption['id'],
                    'language': snippet['language'],
                    'name': snippet['name'],
                    'track_kind': snippet.get('trackKind', 'standard')
                })
            
            return captions
            
        except HttpError as e:
            print(f"Erreur lors de la récupération des sous-titres pour {video_id}: {e}")
            return []
    
    def get_video_comments(self, video_id, max_comments=500, order='relevance'):
    # def get_video_comments(self, video_id, max_comments=20, order='relevance'):
        """
        Récupère les commentaires d'une vidéo
        
        Args:
            video_id (str): ID de la vidéo
            max_comments (int): Nombre maximum de commentaires à récupérer
            order (str): Ordre de tri ('time', 'relevance')
        
        Returns:
            list: Liste des commentaires avec leurs réponses
        """
        try:
            comments_response = self.youtube.commentThreads().list(
                part='snippet,replies',
                videoId=video_id,
                maxResults=min(max_comments, 100),  # API limite à 100
                order=order,
                textFormat='plainText'
            ).execute()
            
            comments = []
            
            for comment_thread in comments_response.get('items', []):
                # Commentaire principal
                top_comment = comment_thread['snippet']['topLevelComment']['snippet']
                
                comment_data = {
                    'comment_id': comment_thread['id'],
                    'author': top_comment['authorDisplayName'],
                    'author_channel_url': top_comment.get('authorChannelUrl', ''),
                    'text': top_comment['textDisplay'],
                    'like_count': top_comment.get('likeCount', 0),
                    'published_at': top_comment['publishedAt'],
                    'updated_at': top_comment['updatedAt'],
                    'replies': []
                }
                
                # Réponses au commentaire (si disponibles)
                if 'replies' in comment_thread:
                    for reply in comment_thread['replies']['comments']:
                        reply_snippet = reply['snippet']
                        comment_data['replies'].append({
                            'reply_id': reply['id'],
                            'author': reply_snippet['authorDisplayName'],
                            'author_channel_url': reply_snippet.get('authorChannelUrl', ''),
                            'text': reply_snippet['textDisplay'],
                            'like_count': reply_snippet.get('likeCount', 0),
                            'published_at': reply_snippet['publishedAt'],
                            'updated_at': reply_snippet['updatedAt']
                        })
                
                comments.append(comment_data)
            
            return comments
            
        except HttpError as e:
            print(f"Erreur lors de la récupération des commentaires pour {video_id}: {e}")
            # Certaines vidéos peuvent avoir les commentaires désactivés
            return []
    
    def search_and_get_full_info(self, query, max_results=25, include_captions=True, 
                               include_comments=True, max_comments_per_video=10):
        """
        Recherche complète avec toutes les informations demandées
        
        Args:
            query (str): Terme de recherche
            max_results (int): Nombre max de résultats
            include_captions (bool): Inclure les informations de sous-titres
            include_comments (bool): Inclure les commentaires
            max_comments_per_video (int): Nombre max de commentaires par vidéo
        
        Returns:
            list: Liste complète des informations vidéos
        """
        print(f"Recherche de vidéos pour: '{query}'...")
        
        # Étape 1: Recherche des vidéos
        video_ids, basic_info = self.search_videos(query, max_results)
        
        if not video_ids:
            print("Aucune vidéo trouvée.")
            return []
        
        print(f"Trouvé {len(video_ids)} vidéos. Récupération des détails...")
        
        # Étape 2: Récupération des détails
        video_details = self.get_video_details(video_ids)
        
        # Étape 3: Combinaison des informations
        full_results = []
        
        for i, basic in enumerate(basic_info, 1):
            video_id = basic['video_id']
            details = video_details.get(video_id, {})
            
            print(f"Traitement de la vidéo {i}/{len(basic_info)}: {basic['title'][:50]}...")
            
            result = {
                'video_id': video_id,
                'url': f"https://www.youtube.com/watch?v={video_id}",
                'title': basic['title'],
                'description': basic['description'],
                'channel_title': basic['channel_title'],
                'published_at': basic['published_at'],
                'duration': details.get('duration', 'N/A'),
                'view_count': details.get('view_count', 'N/A'),
                'like_count': details.get('like_count', 'N/A'),
                'comment_count': details.get('comment_count', 'N/A'),
                'captions_available': details.get('captions_available', False),
                'thumbnails': basic['thumbnails']
            }
            
            # Étape 4: Récupération des sous-titres si demandé
            if include_captions and details.get('captions_available', False):
                captions = self.get_video_captions(video_id)
                result['captions'] = captions
            else:
                result['captions'] = []
            
            # Étape 5: Récupération des commentaires si demandé
            if include_comments:
                comments = self.get_video_comments(video_id, max_comments_per_video)
                result['comments'] = comments
                result['comments_retrieved'] = len(comments)
            else:
                result['comments'] = []
                result['comments_retrieved'] = 0
            
            full_results.append(result)
        
        return full_results
    
    def print_results(self, results):
        """
        Affiche les résultats de manière formatée
        
        Args:
            results (list): Liste des résultats
        """
        for i, video in enumerate(results, 1):
            print(f"\n{'='*60}")
            print(f"VIDÉO {i}: {video['title']}")
            print(f"{'='*60}")
            print(f"URL: {video['url']}")
            print(f"Chaîne: {video['channel_title']}")
            print(f"Publié le: {video['published_at']}")
            print(f"Durée: {video['duration']}")
            print(f"Vues: {video['view_count']}")
            print(f"Likes: {video['like_count']}")
            print(f"Commentaires: {video['comment_count']}")
            print(f"Sous-titres disponibles: {'Oui' if video['captions_available'] else 'Non'}")
            
            if video['captions']:
                print("Langues des sous-titres:")
                for caption in video['captions']:
                    print(f"  - {caption['language']}: {caption['name']}")
            
            # Affichage des commentaires
            if video.get('comments'):
                print(f"\nCommentaires récupérés: {video['comments_retrieved']}/{video['comment_count']}")
                print("-" * 40)
                
                for j, comment in enumerate(video['comments'][:5], 1):  # Afficher les 5 premiers
                    print(f"\nCommentaire {j}:")
                    print(f"Auteur: {comment['author']}")
                    print(f"Publié: {comment['published_at']}")
                    print(f"Likes: {comment['like_count']}")
                    print(f"Texte: {comment['text'][:200]}{'...' if len(comment['text']) > 200 else ''}")
                    
                    # Affichage des réponses
                    if comment['replies']:
                        print(f"  → {len(comment['replies'])} réponse(s):")
                        for reply in comment['replies'][:2]:  # Afficher les 2 premières réponses
                            print(f"    • {reply['author']}: {reply['text'][:100]}{'...' if len(reply['text']) > 100 else ''}")
                
                if len(video['comments']) > 5:
                    print(f"\n... et {len(video['comments']) - 5} autres commentaires")
            
            print(f"\nDescription: {video['description'][:200]}...")
    
    def print_comments_detailed(self, results, video_index=0):
        """
        Affiche tous les commentaires d'une vidéo spécifique de manière détaillée
        
        Args:
            results (list): Liste des résultats
            video_index (int): Index de la vidéo dont afficher les commentaires
        """
        if video_index >= len(results):
            print("Index de vidéo invalide")
            return
        
        video = results[video_index]
        print(f"\n{'='*80}")
        print(f"COMMENTAIRES DÉTAILLÉS - {video['title']}")
        print(f"{'='*80}")
        
        if not video.get('comments'):
            print("Aucun commentaire disponible pour cette vidéo.")
            return
        
        for i, comment in enumerate(video['comments'], 1):
            print(f"\n{'-'*60}")
            print(f"COMMENTAIRE {i}/{len(video['comments'])}")
            print(f"{'-'*60}")
            print(f"Auteur: {comment['author']}")
            print(f"Publié: {comment['published_at']}")
            print(f"Mis à jour: {comment['updated_at']}")
            print(f"Likes: {comment['like_count']}")
            print(f"URL auteur: {comment['author_channel_url']}")
            print(f"\nTexte:\n{comment['text']}")
            
            # Affichage des réponses
            if comment['replies']:
                print(f"\n📝 {len(comment['replies'])} réponse(s):")
                for j, reply in enumerate(comment['replies'], 1):
                    print(f"\n  Réponse {j}:")
                    print(f"  Auteur: {reply['author']}")
                    print(f"  Publié: {reply['published_at']}")
                    print(f"  Likes: {reply['like_count']}")
                    print(f"  Texte: {reply['text']}")
        
        print(f"\n{'='*80}")
        print(f"Total: {len(video['comments'])} commentaires récupérés sur {video['comment_count']} total")
    
    def save_to_json(self, results, filename='youtube_search_results.json'):
        """
        Sauvegarde les résultats dans un fichier JSON
        
        Args:
            results (list): Liste des résultats
            filename (str): Nom du fichier de sortie
        """
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"Résultats sauvegardés dans {filename}")


def main():
    """
    Fonction principale
    """
    # Configuration
    API_KEY = "AIzaSyDOTrt4mzwcFxgjuIdgq2iy0qgT1-b5OVE"  # Remplacer par votre clé API
    
    if API_KEY == "VOTRE_CLE_API_ICI":
        print("⚠️  IMPORTANT: Vous devez remplacer 'VOTRE_CLE_API_ICI' par votre vraie clé API YouTube Data v3")
        print("Obtenez votre clé API sur: https://console.cloud.google.com/")
        return
    
    # Paramètres de recherche
    search_query = input("Entrez votre terme de recherche: ").strip()
    if not search_query:
        search_query = "Python programming"  # Valeur par défaut
    
    try:
        max_results = int(input("Nombre de résultats souhaités (max 50): ") or "10")
        max_results = min(max_results, 50)  # Limite API
    except ValueError:
        max_results = 10
    
    # Initialisation du searcher
    searcher = YouTubeSearcher(API_KEY)
    
    # Recherche
    try:
        results = searcher.search_and_get_full_info(
            query=search_query,
            max_results=max_results,
            include_captions=True
        )
        
        if results:
            # Affichage des résultats
            searcher.print_results(results)
            
            # Sauvegarde optionnelle
            save_json = input("\nSauvegarder les résultats en JSON? (o/n): ").strip().lower()
            if save_json == 'o':
                filename = input("Nom du fichier (ou Entrée pour défaut): ").strip()
                if not filename:
                    filename = f"youtube_search_{search_query.replace(' ', '_')}.json"
                searcher.save_to_json(results, filename)
        else:
            print("Aucun résultat trouvé.")
            
    except Exception as e:
        print(f"Erreur lors de l'exécution: {e}")


if __name__ == "__main__":
    main()