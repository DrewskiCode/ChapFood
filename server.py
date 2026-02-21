"""
Chapman Free Food Finder - Web Server
Run with: python3.10 server.py
Then visit: http://localhost:5000
"""

from flask import Flask, jsonify, render_template, send_from_directory
from datetime import datetime
import os
import sys

# Import the scraper
from food import ChapmanFoodFinder

app = Flask(__name__, static_folder='.', template_folder='.')

# Cache for events (to avoid scraping on every request)
cached_events = {
    'data': [],
    'last_updated': None,
    'month': ''
}

@app.route('/')
def index():
    """Serve the main HTML page"""
    return send_from_directory('.', 'index.html')

@app.route('/api/events')
def get_events():
    """API endpoint to get food events"""
    global cached_events
    
    # Check if cache is fresh (less than 5 minutes old)
    now = datetime.now()
    cache_valid = (
        cached_events['last_updated'] and 
        (now - cached_events['last_updated']).seconds < 300
    )
    
    if not cache_valid:
        # Run the scraper
        finder = ChapmanFoodFinder(use_selenium=False)
        finder.run()
        
        cached_events['data'] = finder.food_events
        cached_events['last_updated'] = now
        cached_events['month'] = now.strftime('%B %Y')
    
    return jsonify({
        'events': cached_events['data'],
        'month': cached_events['month'],
        'last_updated': cached_events['last_updated'].isoformat() if cached_events['last_updated'] else None,
        'count': len(cached_events['data'])
    })

@app.route('/api/refresh')
def refresh_events():
    """Force refresh the events cache"""
    global cached_events
    
    finder = ChapmanFoodFinder(use_selenium=False)
    finder.run()
    
    now = datetime.now()
    cached_events['data'] = finder.food_events
    cached_events['last_updated'] = now
    cached_events['month'] = now.strftime('%B %Y')
    
    return jsonify({
        'events': cached_events['data'],
        'month': cached_events['month'],
        'last_updated': now.isoformat(),
        'count': len(cached_events['data']),
        'message': 'Events refreshed successfully!'
    })

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve static files"""
    return send_from_directory('.', filename)

if __name__ == '__main__':
    print("🍕 Chapman Free Food Finder - Web Server")
    print("=" * 50)
    print(f"📅 Current Month: {datetime.now().strftime('%B %Y')}")
    print("🌐 Starting server at http://localhost:5000")
    print("=" * 50)
    app.run(debug=True, host='0.0.0.0', port=5000)
