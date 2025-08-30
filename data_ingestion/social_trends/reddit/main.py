import praw
import pandas as pd
import csv
import json
import time
import re
from datetime import datetime, timedelta
from collections import defaultdict
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class RedditEcommerceScraper:
    def __init__(self):
        """Initialize Reddit API connection"""
        self.reddit = praw.Reddit(
            client_id=os.getenv('REDDIT_CLIENT_ID', 'your_client_id'),
            client_secret=os.getenv('REDDIT_CLIENT_SECRET', 'your_client_secret'),
            user_agent=os.getenv('REDDIT_USER_AGENT', 'EcommerceDataScraper/1.0 by /u/whyMe770'),
            username=os.getenv('REDDIT_USERNAME', 'whyMe770'),
            password=os.getenv('REDDIT_PASSWORD', 'Komorebi2006-24'),
            # For read-only access, no username/password needed
        )
        
        # Keywords to search for
        self.ecommerce_keywords = [
            'ecommerce', 'e-commerce', 'online store', 'shopify', 'amazon fba',
            'dropshipping', 'viral product', 'trending product', 'winning product',
            'product research', 'facebook ads', 'google ads', 'conversion rate',
            'online business', 'digital marketing', 'affiliate marketing',
            'product launch', 'amazon seller', 'etsy shop', 'tiktok shop',
            'instagram shop', 'woocommerce', 'magento', 'bigcommerce',
            'online retail', 'digital commerce', 'marketplace seller'
        ]
        
        # UK-focused subreddits
        self.uk_subreddits = [
            'unitedkingdom', 'ukpersonalfinance', 'ukentrepreneurs',
            'ukbusiness', 'london', 'manchester', 'birmingham',
            'glasgow', 'edinburgh', 'bristol', 'liverpool',
            'casualuk', 'askuk', 'ukjobs'
        ]
        
        # General business/ecommerce subreddits
        self.ecommerce_subreddits = [
            'entrepreneur', 'ecommerce', 'shopify', 'amazonfba',
            'dropship', 'dropshipping', 'startups', 'business',
            'marketing', 'digitalmarketing', 'ppc', 'socialmediamarketing',
            'affiliatemarketing', 'onlinebusiness', 'smallbusiness',
            'juststart', 'thesidehustle', 'beermoney', 'workonline',
            'producthunters', 'reviewmyshopifystore', 'reviewmystore'
        ]
        
        self.all_data = []
        
    def search_subreddit_posts(self, subreddit_name, keywords, limit=10000, time_filter='month'):
        """
        Search for posts in a specific subreddit containing keywords
        """
        try:
            subreddit = self.reddit.subreddit(subreddit_name)
            posts_found = []
            
            print(f"Searching r/{subreddit_name} for ecommerce-related content...")
            
            # Search using subreddit search
            for keyword in keywords:
                try:
                    search_results = subreddit.search(
                        keyword, 
                        sort='relevance', 
                        time_filter=time_filter, 
                        limit=limit//len(keywords)
                    )
                    
                    for post in search_results:
                        post_data = self.extract_post_data(post, subreddit_name, keyword)
                        if self.is_uk_relevant(post_data):
                            posts_found.append(post_data)
                            
                except Exception as e:
                    print(f"Error searching for '{keyword}' in r/{subreddit_name}: {e}")
                    continue
                    
            return posts_found
            
        except Exception as e:
            print(f"Error accessing subreddit r/{subreddit_name}: {e}")
            return []
    
    def extract_post_data(self, post, subreddit_name, search_keyword):
        """Extract relevant data from a Reddit post"""
        return {
            'post_id': post.id,
            'title': post.title,
            'author': str(post.author) if post.author else '[deleted]',
            'subreddit': subreddit_name,
            'score': post.score,
            'upvote_ratio': post.upvote_ratio,
            'num_comments': post.num_comments,
            'created_utc': datetime.fromtimestamp(post.created_utc),
            'url': post.url,
            'selftext': post.selftext[:500] if post.selftext else '',  # Limit text length
            'is_self': post.is_self,
            'stickied': post.stickied,
            'over_18': post.over_18,
            'search_keyword': search_keyword,
            'post_url': f"https://reddit.com{post.permalink}",
            'domain': post.domain if hasattr(post, 'domain') else '',
            'link_flair_text': post.link_flair_text,
            'author_flair_text': post.author_flair_text
        }
    
    def is_uk_relevant(self, post_data):
        """
        Check if post is relevant to UK market
        """
        uk_indicators = [
            'uk', 'britain', 'british', 'england', 'scotland', 'wales',
            'london', 'manchester', 'birmingham', 'glasgow', 'edinburgh',
            'gbp', '£', 'pound', 'sterling', 'hmrc', 'vat',
            'royal mail', 'dpd', 'hermes', 'yodel', 'parcelforce',
            'tesco', 'sainsbury', 'asda', 'morrisons', 'argos',
            'amazon.co.uk', 'ebay.co.uk', 'gumtree', 'fb marketplace uk'
        ]
        
        # Check if post is from UK subreddit or contains UK indicators
        text_to_check = f"{post_data['title']} {post_data['selftext']}".lower()
        
        if post_data['subreddit'] in self.uk_subreddits:
            return True
            
        for indicator in uk_indicators:
            if indicator in text_to_check:
                return True
                
        return False
    
    def get_hot_posts(self, subreddit_name, limit=5000):
        """Get hot posts from a subreddit"""
        try:
            subreddit = self.reddit.subreddit(subreddit_name)
            posts = []
            
            for post in subreddit.hot(limit=limit):
                post_data = self.extract_post_data(post, subreddit_name, 'hot_posts')
                if self.is_uk_relevant(post_data):
                    posts.append(post_data)
                    
            return posts
        except Exception as e:
            print(f"Error getting hot posts from r/{subreddit_name}: {e}")
            return []
    
    def get_top_posts(self, subreddit_name, time_filter='week', limit=5000):
        """Get top posts from a subreddit"""
        try:
            subreddit = self.reddit.subreddit(subreddit_name)
            posts = []
            
            for post in subreddit.top(time_filter=time_filter, limit=limit):
                post_data = self.extract_post_data(post, subreddit_name, f'top_{time_filter}')
                if self.is_uk_relevant(post_data):
                    posts.append(post_data)
                    
            return posts
        except Exception as e:
            print(f"Error getting top posts from r/{subreddit_name}: {e}")
            return []
    
    def scrape_all_data(self, posts_per_subreddit=100):
        """
        Main method to scrape all ecommerce data with UK focus
        """
        print("Starting Reddit ecommerce data scraping with UK focus...")
        print(f"Target: {posts_per_subreddit} posts per subreddit")
        
        all_posts = []
        
        # Search UK-specific subreddits
        print("\n=== Searching UK-specific subreddits ===")
        for subreddit in self.uk_subreddits:
            # Search for ecommerce keywords
            keyword_posts = self.search_subreddit_posts(
                subreddit, 
                self.ecommerce_keywords, 
                limit=posts_per_subreddit//2
            )
            all_posts.extend(keyword_posts)
            
            # Get hot posts
            hot_posts = self.get_hot_posts(subreddit, limit=posts_per_subreddit//4)
            all_posts.extend(hot_posts)
            
            # Get top posts from past week
            top_posts = self.get_top_posts(subreddit, time_filter='week', limit=posts_per_subreddit//4)
            all_posts.extend(top_posts)
            
            time.sleep(1)  # Rate limiting
        
        # Search general ecommerce subreddits for UK-relevant content
        print("\n=== Searching ecommerce subreddits for UK content ===")
        uk_search_terms = ['uk', 'britain', 'british', 'london', 'gbp', '£']
        
        for subreddit in self.ecommerce_subreddits:
            # Search for UK-specific content in ecommerce subreddits
            uk_posts = self.search_subreddit_posts(
                subreddit, 
                uk_search_terms, 
                limit=posts_per_subreddit//3
            )
            all_posts.extend(uk_posts)
            
            # Get recent posts and filter for UK relevance
            recent_posts = self.get_hot_posts(subreddit, limit=posts_per_subreddit//3)
            all_posts.extend(recent_posts)
            
            time.sleep(1)  # Rate limiting
        
        # Remove duplicates based on post_id
        unique_posts = {}
        for post in all_posts:
            unique_posts[post['post_id']] = post
        
        self.all_data = list(unique_posts.values())
        print(f"\nCollected {len(self.all_data)} unique UK ecommerce-related posts")
        
        return self.all_data
    
    def save_to_csv(self, filename='reddit_uk_ecommerce_data.csv'):
        """Save collected data to CSV"""
        if not self.all_data:
            print("No data to save!")
            return
            
        df = pd.DataFrame(self.all_data)
        df.to_csv(filename, index=False, encoding='utf-8')
        print(f"Data saved to {filename}")
    
    def save_to_json(self, filename='reddit_uk_ecommerce_data.json'):
        """Save collected data to JSON"""
        if not self.all_data:
            print("No data to save!")
            return
            
        # Convert datetime objects to strings for JSON serialization
        json_data = []
        for post in self.all_data:
            post_copy = post.copy()
            post_copy['created_utc'] = post_copy['created_utc'].isoformat()
            json_data.append(post_copy)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, indent=2, ensure_ascii=False)
        print(f"Data saved to {filename}")
    
    def get_summary_stats(self):
        """Generate summary statistics"""
        if not self.all_data:
            print("No data available for analysis!")
            return
        
        df = pd.DataFrame(self.all_data)
        
        print("\n=== SUMMARY STATISTICS ===")
        print(f"Total posts collected: {len(df)}")
        print(f"Date range: {df['created_utc'].min()} to {df['created_utc'].max()}")
        
        print("\nTop subreddits by post count:")
        print(df['subreddit'].value_counts().head(10))
        
        print("\nTop search keywords:")
        print(df['search_keyword'].value_counts().head(10))
        
        print("\nAverage engagement metrics:")
        print(f"Average score: {df['score'].mean():.2f}")
        print(f"Average comments: {df['num_comments'].mean():.2f}")
        print(f"Average upvote ratio: {df['upvote_ratio'].mean():.3f}")
        
        print("\nPosts by domain (top 10):")
        print(df['domain'].value_counts().head(10))

def main():
    """
    Main execution function
    """
    # Create scraper instance
    scraper = RedditEcommerceScraper()
    
    try:
        # Test Reddit connection
        print("Testing Reddit API connection...")
        print(f"Connected as: {scraper.reddit.user.me() if scraper.reddit.user.me() else 'Read-only mode'}")
        
        # Scrape data
        data = scraper.scrape_all_data(posts_per_subreddit=5000)  # Adjust as needed
        
        # Save data
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        scraper.save_to_csv(f'reddit_uk_ecommerce_{timestamp}.csv')
        scraper.save_to_json(f'reddit_uk_ecommerce_{timestamp}.json')
        
        # Show summary
        scraper.get_summary_stats()
        
    except Exception as e:
        print(f"Error: {e}")
        print("\nMake sure you have:")
        print("1. Created a Reddit app at https://www.reddit.com/prefs/apps")
        print("2. Set your credentials in environment variables or .env file:")
        print("   - REDDIT_CLIENT_ID")
        print("   - REDDIT_CLIENT_SECRET") 
        print("   - REDDIT_USER_AGENT")

if __name__ == "__main__":
    main()