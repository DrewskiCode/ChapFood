"""
Chapman University Free Food Finder 🍕
Scrapes events.chapman.edu for events with free food

Usage:
    python3.10 food.py              # Run the scraper
    python3.10 food.py --selenium   # Use Selenium for JavaScript-heavy pages
    python3.10 food.py --gui        # Display results in a GUI window
    python3.10 food.py --students   # Filter to only show events open to students
    python3.10 food.py --demo       # Demo mode with sample data
    
    # Combine flags:
    python3.10 food.py --gui --students   # GUI with student-only events
"""

import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import re
import json
import sys
import logging
import os

# Try to import tkinter for GUI
try:
    import tkinter as tk
    from tkinter import ttk, scrolledtext, messagebox
    HAS_TKINTER = True
except (ImportError, ModuleNotFoundError):
    HAS_TKINTER = False

import webbrowser
import tempfile

# Setup logging
def setup_logging():
    """Configure logging to both file and console"""
    log_filename = f"food_finder_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    
    # Create logger
    logger = logging.getLogger('ChapmanFoodFinder')
    logger.setLevel(logging.DEBUG)
    
    # File handler - logs everything
    file_handler = logging.FileHandler(log_filename)
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_format)
    
    # Console handler - only warnings and errors
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)
    console_format = logging.Formatter('%(levelname)s: %(message)s')
    console_handler.setFormatter(console_format)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger, log_filename

# Initialize logger
logger, LOG_FILE = setup_logging()

# Keywords that indicate free food
FOOD_KEYWORDS = [
    # Explicit free food mentions
    'free food', 'food provided', 'refreshments', 'snacks',
    'lunch provided', 'dinner provided', 'breakfast provided',
    'catering', 'free lunch', 'free dinner', 'free breakfast',
    'complimentary food', 'food will be served', 'meals provided',
    'food and drinks', 'light refreshments', 'heavy appetizers',
    'free pizza', 'free snacks', 'free coffee', 'free drinks',
    'food & drinks', 'treats', 'goodies', 'potluck',
    'drinks provided', 'complimentary', 'food included',
    
    # Standalone food types (often indicate free food at events)
    'breakfast', 'lunch', 'dinner', 'brunch',
    'pizza', 'tacos', 'burritos', 'sandwiches', 'cookies',
    'coffee', 'donuts', 'bagels', 'appetizers', 'reception',
    'bbq', 'barbecue', 'ice cream', 'cupcakes', 'cake',
    'nachos', 'hot dogs', 'burgers', 'wings', 'sushi',
]

class ChapmanFoodFinder:
    def __init__(self, use_selenium=False):
        logger.info("Initializing ChapmanFoodFinder")
        logger.info(f"Selenium mode: {use_selenium}")
        
        self.base_url = "https://events.chapman.edu"
        self.session = requests.Session()
        self.use_selenium = use_selenium
        self.driver = None
        
        # Set headers to mimic a real browser
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Connection': 'keep-alive',
            'Referer': 'https://events.chapman.edu/',
        })
        logger.debug("HTTP session headers configured")
        self.food_events = []
        
        if use_selenium:
            self._init_selenium()
    
    def _init_selenium(self):
        """Initialize Selenium WebDriver"""
        logger.info("Attempting to initialize Selenium WebDriver")
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            
            options = Options()
            options.add_argument('--headless')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument('--disable-gpu')
            options.add_argument('user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36')
            
            self.driver = webdriver.Chrome(options=options)
            logger.info("Selenium WebDriver initialized successfully")
            print("✅ Selenium initialized successfully")
        except ImportError:
            logger.error("Selenium not installed")
            print("⚠️  Selenium not installed. Run: pip install selenium webdriver-manager")
            self.use_selenium = False
        except Exception as e:
            logger.error(f"Failed to initialize Selenium: {e}")
            print(f"⚠️  Could not initialize Selenium: {e}")
            self.use_selenium = False
    
    def fetch_page(self, url):
        """Fetch a page and return BeautifulSoup object"""
        logger.debug(f"Fetching page: {url}")
        try:
            if self.use_selenium and self.driver:
                import time
                logger.debug("Using Selenium to fetch page")
                self.driver.get(url)
                time.sleep(2)  # Wait for JS to load
                logger.debug(f"Page loaded via Selenium, content length: {len(self.driver.page_source)}")
                return BeautifulSoup(self.driver.page_source, 'html.parser')
            else:
                response = self.session.get(url, timeout=10, allow_redirects=True)
                response.raise_for_status()
                logger.debug(f"Page fetched successfully, status: {response.status_code}, length: {len(response.text)}")
                return BeautifulSoup(response.text, 'html.parser')
        except requests.RequestException as e:
            logger.error(f"Request error fetching {url}: {e}")
            print(f"Error fetching {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {e}")
            print(f"Error: {e}")
            return None
    
    def has_free_food(self, text):
        """Check if text mentions free food"""
        text_lower = text.lower()
        for keyword in FOOD_KEYWORDS:
            if keyword in text_lower:
                logger.debug(f"Found food keyword: '{keyword}'")
                return True
        return False
    
    def extract_food_type(self, text):
        """Extract what type of food is mentioned"""
        text_lower = text.lower()
        found_foods = []
        
        food_types = [
            'pizza', 'tacos', 'burritos', 'sandwiches', 'cookies',
            'donuts', 'bagels', 'coffee', 'drinks', 'snacks',
            'lunch', 'dinner', 'breakfast', 'refreshments',
            'appetizers', 'catering', 'food', 'meals'
        ]
        
        for food in food_types:
            if food in text_lower:
                found_foods.append(food.capitalize())
        
        return ', '.join(found_foods) if found_foods else 'Food/Refreshments provided'
    
    def get_event_links(self):
        """Get all event links from the main calendar page"""
        event_links = []
        
        # Try multiple calendar pages and date ranges
        today = datetime.now()
        
        # Main calendar + college-specific calendars
        calendar_urls = [
            f"{self.base_url}/index.php",
            f"{self.base_url}/",
            f"{self.base_url}/fowler/index.php",      # Fowler Engineering
            f"{self.base_url}/schmid/index.php",      # Schmid Science
            f"{self.base_url}/argyros/index.php",     # Business
            f"{self.base_url}/dodge/index.php",       # Film
            f"{self.base_url}/copa/index.php",        # Performing Arts
            f"{self.base_url}/crean/index.php",       # Health Sciences
            f"{self.base_url}/wilkinson/index.php",   # Arts & Humanities
            f"{self.base_url}/attallah/index.php",    # Education
            f"{self.base_url}/law/index.php",         # Law
            f"{self.base_url}/pharmacy/index.php",    # Pharmacy
        ]
        
        # Add date-specific URLs for the next 14 days
        for i in range(14):
            date = today + timedelta(days=i)
            date_str = date.strftime('%Y-%m-%d')
            calendar_urls.append(f"{self.base_url}/index.php?date={date_str}")
        
        seen_links = set()
        
        for url in calendar_urls:
            soup = self.fetch_page(url)
            if not soup:
                continue
            
            # Find all links that look like event pages
            for link in soup.find_all('a', href=True):
                href = link['href']
                
                # Chapman events usually have these patterns
                if any(pattern in href.lower() for pattern in ['event', 'id=', 'detail', 'view']):
                    if href.startswith('/'):
                        full_url = f"{self.base_url}{href}"
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = f"{self.base_url}/{href}"
                    
                    if full_url not in seen_links and 'chapman.edu' in full_url:
                        seen_links.add(full_url)
                        event_links.append(full_url)
            
            # Also look for event data in the page text itself
            # Some calendars display events inline without separate pages
            page_text = soup.get_text()
            if self.has_free_food(page_text):
                # Try to extract inline events
                self._extract_inline_events(soup, url)
        
        return list(set(event_links))
    
    def _extract_inline_events(self, soup, source_url):
        """Extract events that are displayed inline on calendar pages"""
        # Look for event containers/cards
        event_containers = soup.find_all(['div', 'article', 'li'], 
            class_=re.compile(r'event|item|card|listing', re.I))
        
        for container in event_containers:
            text = container.get_text()
            if self.has_free_food(text):
                event = self._parse_inline_event(container, source_url)
                if event and event['title']:
                    self.food_events.append(event)
    
    def _parse_inline_event(self, container, source_url):
        """Parse an inline event container"""
        text = container.get_text()
        
        event = {
            'title': '',
            'date': '',
            'start_time': '',
            'end_time': '',
            'location': '',
            'food_type': '',
            'description': text[:300],
            'url': source_url
        }
        
        # Try to find title
        title_elem = container.find(['h1', 'h2', 'h3', 'h4', 'a', 'strong'])
        if title_elem:
            event['title'] = title_elem.get_text(strip=True)
        
        # Extract date
        date_patterns = [
            r'(\w+\s+\d{1,2},?\s+\d{4})',
            r'(\d{1,2}/\d{1,2}/\d{2,4})',
            r'(\w+day,?\s+\w+\s+\d{1,2})',
        ]
        for pattern in date_patterns:
            match = re.search(pattern, text)
            if match:
                event['date'] = match.group(1)
                break
        
        # Extract times
        time_matches = re.findall(r'(\d{1,2}(?::\d{2})?\s*(?:am|pm|AM|PM))', text)
        if len(time_matches) >= 2:
            event['start_time'] = time_matches[0]
            event['end_time'] = time_matches[1]
        elif len(time_matches) == 1:
            event['start_time'] = time_matches[0]
        
        # Look for location patterns
        location_patterns = [
            r'(?:at|in|@|location:?)\s*([A-Z][^,\n]{5,50})',
            r'([A-Z][a-z]+ (?:Hall|Center|Room|Building|Suite)[^,\n]{0,30})',
        ]
        for pattern in location_patterns:
            match = re.search(pattern, text, re.I)
            if match:
                event['location'] = match.group(1).strip()
                break
        
        event['food_type'] = self.extract_food_type(text)
        
        return event
    
    def parse_event_page(self, url):
        """Parse an individual event page for details"""
        soup = self.fetch_page(url)
        if not soup:
            return None
        
        # Get all text content to check for food keywords
        page_text = soup.get_text()
        
        if not self.has_free_food(page_text):
            return None
        
        event = {
            'title': '',
            'date': '',
            'start_time': '',
            'end_time': '',
            'location': '',
            'food_type': '',
            'description': '',
            'url': url
        }
        
        # Try to extract title (common patterns)
        title_elem = (
            soup.find('h1', class_=re.compile(r'event|title', re.I)) or
            soup.find('h1') or
            soup.find('title')
        )
        if title_elem:
            event['title'] = title_elem.get_text(strip=True)
        
        # Look for date/time patterns
        date_patterns = [
            r'(\w+\s+\d{1,2},?\s+\d{4})',  # February 20, 2026
            r'(\d{1,2}/\d{1,2}/\d{2,4})',    # 2/20/2026
            r'(\d{4}-\d{2}-\d{2})',           # 2026-02-20
        ]
        
        time_pattern = r'(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)'
        
        for pattern in date_patterns:
            match = re.search(pattern, page_text)
            if match:
                event['date'] = match.group(1)
                break
        
        # Find times
        times = re.findall(time_pattern, page_text)
        if len(times) >= 2:
            event['start_time'] = times[0]
            event['end_time'] = times[1]
        elif len(times) == 1:
            event['start_time'] = times[0]
        
        # Look for location
        location_elem = soup.find(string=re.compile(r'location|where|venue|room|hall', re.I))
        if location_elem:
            parent = location_elem.find_parent()
            if parent:
                event['location'] = parent.get_text(strip=True)[:200]
        
        # Extract food type
        event['food_type'] = self.extract_food_type(page_text)
        
        # Get description snippet
        desc_elem = soup.find('div', class_=re.compile(r'desc|content|body', re.I))
        if desc_elem:
            event['description'] = desc_elem.get_text(strip=True)[:500]
        
        return event
    
    def scrape_calendar_feed(self):
        """Scrape from 25Live RSS feeds - the actual data source"""
        # These are the actual RSS feed URLs for Chapman's 25Live calendar system
        feed_urls = [
            "https://25livepub.collegenet.com/calendars/chapman-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/engineering-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/schmid-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/argyros-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/dodge-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/copa-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/crean-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/wilkinson-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/attallah-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/law-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/pharmacy-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/fish-interfaith-event-calendar.rss",
            "https://25livepub.collegenet.com/calendars/student-events.rss",
        ]
        
        for url in feed_urls:
            try:
                logger.info(f"Fetching RSS feed: {url}")
                response = self.session.get(url, timeout=10)
                if response.status_code == 200:
                    logger.info(f"Successfully fetched RSS feed: {url}")
                    self.parse_rss_feed(response.text, url)
                else:
                    logger.warning(f"RSS feed returned status {response.status_code}: {url}")
            except Exception as e:
                logger.debug(f"Skipping unavailable feed {url}: {e}")
                continue  # Skip feeds that don't exist
    
    def parse_rss_feed(self, xml_content, source_url=''):
        """Parse RSS feed for events from 25Live"""
        logger.debug(f"Parsing RSS feed from: {source_url}")
        soup = BeautifulSoup(xml_content, 'xml')
        items = soup.find_all('item')
        logger.info(f"Found {len(items)} items in RSS feed: {source_url}")
        
        for item in items:
            title_elem = item.find('title')
            description_elem = item.find('description')
            link_elem = item.find('link')
            pub_date_elem = item.find('pubDate')
            
            title = title_elem.get_text() if title_elem else 'Unknown Event'
            description = description_elem.get_text() if description_elem else ''
            
            # Check for free food keywords in title OR description
            combined_text = f"{title} {description}".lower()
            if not self.has_free_food(combined_text):
                continue
            
            # Parse date and time from description
            # Format: "Location <br/>Day, Month DD, YYYY, HHam – HHpm"
            date = ''
            start_time = ''
            end_time = ''
            location = ''
            
            # Extract location (usually first part before <br/>)
            if '<br/>' in description or '&lt;br/&gt;' in description:
                parts = re.split(r'<br/>|&lt;br/&gt;', description)
                if parts:
                    location = self._clean_html(parts[0]).strip()
            
            # Extract date pattern: "Wednesday, February 25, 2026"
            date_match = re.search(r'(\w+day,?\s+\w+\s+\d{1,2},?\s+\d{4})', description)
            if date_match:
                date = date_match.group(1)
            
            # Extract time pattern: "8am – 12pm" or "8am&nbsp;&ndash;&nbsp;12pm"
            time_match = re.search(r'(\d{1,2}(?::\d{2})?\s*(?:am|pm))\s*(?:–|&ndash;|&nbsp;|-|to)\s*(\d{1,2}(?::\d{2})?\s*(?:am|pm))', description, re.I)
            if time_match:
                start_time = time_match.group(1)
                end_time = time_match.group(2)
            else:
                # Try single time
                single_time = re.search(r'(\d{1,2}(?::\d{2})?\s*(?:am|pm))', description, re.I)
                if single_time:
                    start_time = single_time.group(1)
            
            # Extract "Open To" field - try multiple patterns
            open_to = ''
            open_to_patterns = [
                r'Open To</b>:&nbsp;([^<]+)',           # <b>Open To</b>:&nbsp;Students
                r'Open To</b>:\s*([^<]+)',              # <b>Open To</b>: Students
                r'Open To[^:]*:\s*&nbsp;([^<&]+)',      # Open To:&nbsp;Students
                r'Open To[^:]*:\s*([A-Za-z,\s]+?)(?:<|&|$)',  # Fallback
            ]
            for pattern in open_to_patterns:
                open_to_match = re.search(pattern, description, re.I)
                if open_to_match:
                    open_to = self._clean_html(open_to_match.group(1)).strip()
                    if open_to and open_to.lower() != 'nbsp':
                        break
            
            # Extract "RSVP Required" field
            rsvp_required = 'Unknown'
            rsvp_patterns = [
                r'RSVP[^:]*\?</b>:&nbsp;(Yes|No)',      # RSVP is Required?</b>:&nbsp;No
                r'RSVP[^:]*:\s*&nbsp;(Yes|No)',        # RSVP:&nbsp;Yes
                r'RSVP[^:]*:\s*(Yes|No)',              # RSVP: Yes
            ]
            for pattern in rsvp_patterns:
                rsvp_match = re.search(pattern, description, re.I)
                if rsvp_match:
                    rsvp_required = rsvp_match.group(1)
                    break
            
            logger.info(f"🍕 Found free food event: {title}")
            logger.debug(f"  Date: {date}, Time: {start_time}-{end_time}, Location: {location}")
            logger.debug(f"  Open To: {open_to}, RSVP Required: {rsvp_required}")
            
            event = {
                'title': title,
                'date': date,
                'start_time': start_time,
                'end_time': end_time,
                'location': location,
                'open_to': open_to,
                'rsvp_required': rsvp_required,
                'food_type': self.extract_food_type(combined_text),
                'description': self._clean_html(description)[:300],
                'url': link_elem.get_text() if link_elem else ''
            }
            self.food_events.append(event)
    
    def _clean_html(self, text):
        """Remove HTML entities and tags"""
        # Decode common HTML entities
        text = text.replace('&amp;', '&')
        text = text.replace('&lt;', '<')
        text = text.replace('&gt;', '>')
        text = text.replace('&nbsp;', ' ')
        text = text.replace('&ndash;', '-')
        text = text.replace('&#39;', "'")
        text = text.replace('&quot;', '"')
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', ' ', text)
        # Clean up whitespace
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def run(self):
        """Main scraping function"""
        logger.info("Starting Chapman Free Food Finder")
        logger.info(f"Log file: {LOG_FILE}")
        
        print("🍕 Chapman Free Food Finder")
        print("=" * 50)
        print(f"📝 Logging to: {LOG_FILE}")
        print("Searching for free food events...\n")
        
        # Try RSS feed first (faster)
        logger.info("Phase 1: Scraping RSS feeds from 25Live")
        self.scrape_calendar_feed()
        logger.info(f"After RSS scraping: {len(self.food_events)} events found")
        
        # Then scrape individual pages
        logger.info("Phase 2: Scraping individual event pages")
        event_links = self.get_event_links()
        logger.info(f"Found {len(event_links)} event links to check")
        print(f"Found {len(event_links)} event links to check...")
        
        for i, link in enumerate(event_links):
            logger.debug(f"Checking event link {i+1}/{len(event_links)}: {link}")
            print(f"Checking event {i+1}/{len(event_links)}...", end='\r')
            event = self.parse_event_page(link)
            if event:
                logger.info(f"Found food event from page: {event['title']}")
                self.food_events.append(event)
        
        # Remove duplicates
        logger.info(f"Removing duplicates from {len(self.food_events)} events")
        seen_titles = set()
        unique_events = []
        for event in self.food_events:
            if event['title'] and event['title'] not in seen_titles:
                seen_titles.add(event['title'])
                unique_events.append(event)
        
        self.food_events = unique_events
        logger.info(f"Final count: {len(self.food_events)} unique free food events")
        return self.food_events
    
    def debug_page(self, url):
        """Debug: Print page content to see what we're getting"""
        soup = self.fetch_page(url)
        if soup:
            text = soup.get_text()
            print(f"\n--- Page content from {url} ---")
            print(text[:2000])
            print("--- End ---\n")
    
    def display_results(self):
        """Pretty print the results"""
        if not self.food_events:
            logger.info("No free food events found")
            print("\n😢 No free food events found at this time.")
            print("Try checking back later or expanding the search dates!")
            return
        
        logger.info(f"Displaying {len(self.food_events)} events to user")
        print(f"\n🎉 Found {len(self.food_events)} free food events!\n")
        print("=" * 60)
        
        for i, event in enumerate(self.food_events, 1):
            print(f"\n📍 Event #{i}")
            print("-" * 40)
            print(f"📌 Title: {event['title']}")
            print(f"📅 Date: {event['date'] or 'TBD'}")
            print(f"🕐 Time: {event['start_time'] or 'TBD'}", end='')
            if event.get('end_time'):
                print(f" - {event['end_time']}")
            else:
                print()
            print(f"📍 Location: {event['location'] or 'See event details'}")
            print(f"👥 Open To: {event.get('open_to', 'Everyone')}")
            print(f"📝 RSVP Required: {event.get('rsvp_required', 'Unknown')}")
            print(f"🍕 Food: {event['food_type']}")
            if event.get('url'):
                print(f"🔗 Link: {event['url']}")
            print()
    
    def display_ui(self):
        """Display results in a GUI window (tkinter) or browser (HTML fallback)"""
        if not HAS_TKINTER:
            logger.warning("tkinter not available, using browser fallback")
            print("📱 Opening results in browser...")
            self.display_browser_ui()
            return
        
        logger.info("Launching tkinter GUI window")
        
        # Create main window
        root = tk.Tk()
        root.title("🍕 Chapman Free Food Finder")
        root.geometry("800x600")
        root.configure(bg='#f0f0f0')
        
        # Style configuration
        style = ttk.Style()
        style.configure('Title.TLabel', font=('Helvetica', 16, 'bold'))
        style.configure('Event.TFrame', background='white')
        
        # Header frame
        header = ttk.Frame(root, padding=10)
        header.pack(fill='x')
        
        title_label = ttk.Label(header, text="🍕 Chapman Free Food Finder", style='Title.TLabel')
        title_label.pack()
        
        count_label = ttk.Label(header, text=f"Found {len(self.food_events)} free food events!", 
                                 font=('Helvetica', 12))
        count_label.pack()
        
        # Create scrollable frame for events
        canvas = tk.Canvas(root, bg='#f0f0f0')
        scrollbar = ttk.Scrollbar(root, orient='vertical', command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Add events to scrollable frame
        for i, event in enumerate(self.food_events, 1):
            event_frame = ttk.LabelFrame(scrollable_frame, text=f"Event #{i}", padding=10)
            event_frame.pack(fill='x', padx=10, pady=5)
            
            # Event details
            details = [
                ("📌 Title:", event['title']),
                ("📅 Date:", event.get('date', 'TBD')),
                ("🕐 Time:", f"{event.get('start_time', 'TBD')} - {event.get('end_time', '')}".strip(' -')),
                ("📍 Location:", event.get('location', 'See event details')),
                ("👥 Open To:", event.get('open_to', 'Everyone')),
                ("📝 RSVP:", event.get('rsvp_required', 'Unknown')),
                ("🍕 Food:", event.get('food_type', 'Food provided')),
            ]
            
            for label, value in details:
                row = ttk.Frame(event_frame)
                row.pack(fill='x', pady=2)
                ttk.Label(row, text=label, font=('Helvetica', 10, 'bold'), width=15).pack(side='left')
                ttk.Label(row, text=value or 'N/A', font=('Helvetica', 10), wraplength=500).pack(side='left', fill='x')
            
            # Add link button if URL exists
            if event.get('url'):
                link_btn = ttk.Button(event_frame, text="🔗 Open Event Link",
                                      command=lambda url=event['url']: self._open_url(url))
                link_btn.pack(pady=5)
        
        # Pack canvas and scrollbar
        canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')
        
        # Bottom button bar
        button_frame = ttk.Frame(root, padding=10)
        button_frame.pack(fill='x', side='bottom')
        
        # JSON view button
        json_btn = ttk.Button(button_frame, text="📋 View JSON", 
                              command=lambda: self._show_json_window(root))
        json_btn.pack(side='left', padx=5)
        
        # Refresh button
        refresh_btn = ttk.Button(button_frame, text="🔄 Refresh", 
                                 command=lambda: messagebox.showinfo("Refresh", "Close and re-run the script to refresh"))
        refresh_btn.pack(side='left', padx=5)
        
        # Close button
        close_btn = ttk.Button(button_frame, text="❌ Close", command=root.destroy)
        close_btn.pack(side='right', padx=5)
        
        logger.info("GUI window opened")
        root.mainloop()
        logger.info("GUI window closed")
    
    def display_browser_ui(self):
        """Display results in browser using an HTML page (fallback when tkinter unavailable)"""
        logger.info("Generating HTML page for browser display")
        
        # Generate HTML content
        html_content = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🍕 Chapman Free Food Finder</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh; padding: 20px;
        }
        .container { max-width: 900px; margin: 0 auto; }
        .header { 
            text-align: center; color: white; margin-bottom: 30px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }
        .header h1 { font-size: 2.5em; margin-bottom: 10px; }
        .header p { font-size: 1.2em; opacity: 0.9; }
        .event-card {
            background: white; border-radius: 12px; padding: 20px; margin-bottom: 20px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
            transition: transform 0.2s, box-shadow 0.2s;
        }
        .event-card:hover { transform: translateY(-5px); box-shadow: 0 8px 25px rgba(0,0,0,0.15); }
        .event-header { 
            display: flex; justify-content: space-between; align-items: center;
            border-bottom: 2px solid #eee; padding-bottom: 15px; margin-bottom: 15px;
        }
        .event-title { font-size: 1.4em; color: #333; }
        .event-number { 
            background: #667eea; color: white; padding: 5px 15px;
            border-radius: 20px; font-weight: bold;
        }
        .event-details { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; }
        .detail-item { display: flex; align-items: center; gap: 8px; padding: 8px 0; }
        .detail-item .icon { font-size: 1.2em; }
        .detail-item .label { color: #666; font-weight: 500; min-width: 80px; }
        .detail-item .value { color: #333; }
        .food-badge { 
            display: inline-block; background: #ff6b6b; color: white;
            padding: 5px 12px; border-radius: 15px; font-weight: bold; margin-top: 10px;
        }
        .event-link { 
            display: inline-block; margin-top: 15px; padding: 10px 20px;
            background: #667eea; color: white; text-decoration: none;
            border-radius: 8px; font-weight: 500;
            transition: background 0.2s;
        }
        .event-link:hover { background: #5a6fd6; }
        .json-section {
            background: white; border-radius: 12px; padding: 20px;
            margin-top: 20px; box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }
        .json-header { 
            display: flex; justify-content: space-between; align-items: center;
            margin-bottom: 15px;
        }
        .json-header h2 { color: #333; }
        .copy-btn { 
            background: #28a745; color: white; border: none; padding: 10px 20px;
            border-radius: 8px; cursor: pointer; font-weight: 500;
        }
        .copy-btn:hover { background: #218838; }
        .json-content { 
            background: #1e1e1e; color: #dcdcdc; padding: 15px;
            border-radius: 8px; overflow-x: auto; font-family: 'Monaco', 'Menlo', monospace;
            font-size: 12px; max-height: 400px; overflow-y: auto;
        }
        .no-events { text-align: center; padding: 50px; color: white; }
        .no-events h2 { margin-bottom: 15px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🍕 Chapman Free Food Finder</h1>
            <p>Found ''' + str(len(self.food_events)) + ''' free food events!</p>
        </div>
'''
        
        if not self.food_events:
            html_content += '''
        <div class="no-events">
            <h2>😢 No Free Food Events Found</h2>
            <p>Check back later or expand your search!</p>
        </div>
'''
        else:
            for i, event in enumerate(self.food_events, 1):
                html_content += f'''
        <div class="event-card">
            <div class="event-header">
                <span class="event-title">{event.get('title', 'Unknown Event')}</span>
                <span class="event-number">#{i}</span>
            </div>
            <div class="event-details">
                <div class="detail-item">
                    <span class="icon">📅</span>
                    <span class="label">Date:</span>
                    <span class="value">{event.get('date', 'TBD')}</span>
                </div>
                <div class="detail-item">
                    <span class="icon">🕐</span>
                    <span class="label">Time:</span>
                    <span class="value">{event.get('start_time', 'TBD')}{' - ' + event.get('end_time') if event.get('end_time') else ''}</span>
                </div>
                <div class="detail-item">
                    <span class="icon">📍</span>
                    <span class="label">Location:</span>
                    <span class="value">{event.get('location', 'See event details')}</span>
                </div>
                <div class="detail-item">
                    <span class="icon">👥</span>
                    <span class="label">Open To:</span>
                    <span class="value">{event.get('open_to', 'Everyone') or 'Everyone'}</span>
                </div>
                <div class="detail-item">
                    <span class="icon">📝</span>
                    <span class="label">RSVP:</span>
                    <span class="value">{event.get('rsvp_required', 'Unknown')}</span>
                </div>
            </div>
            <span class="food-badge">🍕 {event.get('food_type', 'Food')}</span>
            {f'<br><a href="{event["url"]}" class="event-link" target="_blank">🔗 Open Event Link</a>' if event.get('url') else ''}
        </div>
'''
        
        # Add JSON section
        json_str = json.dumps(self.food_events, indent=2)
        # Escape HTML entities in JSON
        json_escaped = json_str.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        html_content += f'''
        <div class="json-section">
            <div class="json-header">
                <h2>📋 Event Data (JSON)</h2>
                <button class="copy-btn" onclick="copyJSON()">📋 Copy to Clipboard</button>
            </div>
            <pre class="json-content" id="json-data">{json_escaped}</pre>
        </div>
    </div>
    
    <script>
        const jsonData = {json.dumps(json_str)};
        
        function copyJSON() {{
            navigator.clipboard.writeText(jsonData).then(() => {{
                const btn = document.querySelector('.copy-btn');
                btn.textContent = '✅ Copied!';
                setTimeout(() => btn.textContent = '📋 Copy to Clipboard', 2000);
            }});
        }}
    </script>
</body>
</html>
'''
        
        # Write to temp file and open in browser
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            f.write(html_content)
            temp_path = f.name
        
        logger.info(f"HTML page saved to: {temp_path}")
        webbrowser.open(f'file://{temp_path}')
        print(f"✅ Opened results in browser")
        print(f"📄 HTML file: {temp_path}")
    
    def _open_url(self, url):
        """Open URL in default browser"""
        webbrowser.open(url)
    
    def _show_json_window(self, parent):
        """Show JSON data in a new window"""
        json_window = tk.Toplevel(parent)
        json_window.title("📋 Event Data (JSON)")
        json_window.geometry("600x500")
        
        # Text widget with scrollbar
        text_frame = ttk.Frame(json_window, padding=10)
        text_frame.pack(fill='both', expand=True)
        
        text_widget = scrolledtext.ScrolledText(text_frame, wrap=tk.WORD, font=('Courier', 10))
        text_widget.pack(fill='both', expand=True)
        
        # Insert formatted JSON
        json_str = json.dumps(self.food_events, indent=2)
        text_widget.insert('1.0', json_str)
        text_widget.config(state='disabled')  # Make read-only
        
        # Copy button
        def copy_json():
            json_window.clipboard_clear()
            json_window.clipboard_append(json_str)
            messagebox.showinfo("Copied", "JSON copied to clipboard!")
        
        copy_btn = ttk.Button(json_window, text="📋 Copy to Clipboard", command=copy_json)
        copy_btn.pack(pady=10)
    
    def save_to_json(self, filename='free_food_events.json'):
        """Save results to JSON file"""
        logger.info(f"Saving {len(self.food_events)} events to {filename}")
        with open(filename, 'w') as f:
            json.dump(self.food_events, f, indent=2)
        logger.info(f"Successfully saved to {filename}")
        print(f"💾 Results saved to {filename}")
    
    def save_to_csv(self, filename='free_food_events.csv'):
        """Save results to CSV file"""
        import csv
        
        if not self.food_events:
            logger.warning("No events to save to CSV")
            return
        
        logger.info(f"Saving {len(self.food_events)} events to {filename}")
        with open(filename, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=self.food_events[0].keys())
            writer.writeheader()
            writer.writerows(self.food_events)
        logger.info(f"Successfully saved to {filename}")
        print(f"💾 Results saved to {filename}")


def main():
    logger.info("=" * 60)
    logger.info("Chapman Free Food Finder - Session Started")
    logger.info(f"Command line args: {sys.argv}")
    logger.info("=" * 60)
    
    use_selenium = '--selenium' in sys.argv
    demo_mode = '--demo' in sys.argv
    show_gui = '--gui' in sys.argv
    students_only = '--students' in sys.argv
    
    logger.info(f"Mode: {'Demo' if demo_mode else 'Live'}, Selenium: {use_selenium}, GUI: {show_gui}, Students Only: {students_only}")
    
    finder = ChapmanFoodFinder(use_selenium=use_selenium)
    
    if demo_mode:
        # Demo mode - show sample output format
        logger.info("Running in DEMO mode with sample data")
        print("🍕 Chapman Free Food Finder (DEMO MODE)")
        print("=" * 50)
        finder.food_events = [
            {
                'title': 'Student Government Pizza Night',
                'date': 'February 25, 2026',
                'start_time': '6:00 PM',
                'end_time': '8:00 PM',
                'location': 'Argyros Forum 209',
                'open_to': 'Students',
                'rsvp_required': 'No',
                'food_type': 'Pizza, Drinks',
                'description': 'Join us for free pizza and meet your student representatives!',
                'url': 'https://events.chapman.edu/event/12345'
            },
            {
                'title': 'Engineering Career Fair Reception',
                'date': 'February 27, 2026',
                'start_time': '11:00 AM',
                'end_time': '2:00 PM',
                'location': 'Keck Center for Science',
                'open_to': 'Students, Alumni',
                'rsvp_required': 'Yes',
                'food_type': 'Lunch, Refreshments',
                'description': 'Network with top tech companies. Free lunch provided for all attendees.',
                'url': 'https://events.chapman.edu/event/12346'
            },
            {
                'title': 'Cultural Club Taco Tuesday',
                'date': 'March 3, 2026',
                'start_time': '5:30 PM',
                'end_time': '7:30 PM',
                'location': 'Sandhu Conference Center',
                'open_to': 'Students, Faculty, Staff',
                'rsvp_required': 'No',
                'food_type': 'Tacos, Burritos, Drinks',
                'description': 'Celebrate diversity with free tacos and cultural performances!',
                'url': 'https://events.chapman.edu/event/12347'
            }
        ]
    else:
        finder.run()
    
    # Filter for students only if requested
    if students_only and finder.food_events:
        original_count = len(finder.food_events)
        finder.food_events = [e for e in finder.food_events 
                             if 'student' in e.get('open_to', '').lower() or not e.get('open_to')]
        logger.info(f"Filtered to students-only events: {original_count} -> {len(finder.food_events)}")
    
    # Display results
    finder.display_results()
    
    # Save results
    if finder.food_events:
        finder.save_to_json()
        finder.save_to_csv()
    
    # Show GUI if requested
    if show_gui and finder.food_events:
        finder.display_ui()
    
    # Cleanup Selenium
    if finder.driver:
        logger.info("Shutting down Selenium WebDriver")
        finder.driver.quit()
    
    logger.info("=" * 60)
    logger.info(f"Session completed. Found {len(finder.food_events)} events.")
    logger.info(f"Log saved to: {LOG_FILE}")
    logger.info("=" * 60)
    
    print(f"\n📋 Full log saved to: {LOG_FILE}")
    
    if not show_gui:
        print("💡 Tip: Run with --gui flag to see results in a window")


if __name__ == "__main__":
    main()
