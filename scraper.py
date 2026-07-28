import os
import re
import urllib.request
import urllib.parse
from html.parser import HTMLParser

BASE_URL = "https://adfinityglobal.com"
TARGET_DIR = "/Users/hari/Desktop/code/adfinity-global"

# Ensure target directory exists
os.makedirs(TARGET_DIR, exist_ok=True)

# Track downloaded URLs to avoid duplicate downloads and circular references
downloaded_urls = set()

# URLs queued to be crawled (for HTML pages)
crawl_queue = ["/index.html", "/"]
# Other assets to download directly (CSS, JS, Images, Fonts, etc.)
asset_queue = set()

class LinkExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        # Extract links from href
        if 'href' in attrs_dict:
            self.links.append(attrs_dict['href'])
        # Extract assets from src
        if 'src' in attrs_dict:
            self.links.append(attrs_dict['src'])
        # Extract poster images from video if any
        if tag == 'video' and 'poster' in attrs_dict:
            self.links.append(attrs_dict['poster'])

def clean_url_path(url_path):
    """Normalize and clean the URL path."""
    parsed = urllib.parse.urlparse(url_path)
    path = parsed.path
    if parsed.query:
        # Keep query params if needed, or omit for local files
        # We strip query params for local file paths to avoid weird filenames
        pass
    return path

def download_file(url, local_path):
    """Download a file from url and save it to local_path."""
    try:
        # Avoid downloading if already exists and is not HTML
        if os.path.exists(local_path) and not local_path.endswith('.html'):
            print(f"Skipping (already exists): {local_path}")
            return True

        print(f"Downloading: {url} -> {local_path}")
        
        # Create directory structure if needed
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        
        # Add User-Agent header to avoid HTTP 403 Forbidden
        req = urllib.request.Request(
            url, 
            headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
        )
        
        with urllib.request.urlopen(req, timeout=15) as response:
            content = response.read()
            with open(local_path, 'wb') as f:
                f.write(content)
            return True
    except Exception as e:
        print(f"Failed to download {url}: {e}")
        return False

def parse_css_for_assets(css_content, css_url):
    """Find all url(...) references in CSS content."""
    urls = []
    # Pattern to find url('...') or url("...") or url(...)
    pattern = re.compile(r'url\s*\(\s*[\'"]?([^\'")]*)[\'"]?\s*\)', re.IGNORECASE)
    for match in pattern.finditer(css_content):
        val = match.group(1).strip()
        # Filter out data URIs or absolute external links if any
        if not val.startswith('data:') and not val.startswith('http://') and not val.startswith('https://'):
            urls.append(urllib.parse.urljoin(css_url, val))
    return urls

# Start crawling loop
html_files = {} # Keep track of HTML contents for secondary parsing if needed

# 1. First, crawl all pages
while crawl_queue:
    current_path = crawl_queue.pop(0)
    
    # Normalize path (e.g. '/' or '/index.html')
    clean_path = clean_url_path(current_path)
    if not clean_path or clean_path == '/':
        clean_path = '/index.html'
        
    full_url = urllib.parse.urljoin(BASE_URL, current_path)
    
    if full_url in downloaded_urls:
        continue
        
    local_file_path = os.path.join(TARGET_DIR, clean_path.lstrip('/'))
    
    success = download_file(full_url, local_file_path)
    if success:
        downloaded_urls.add(full_url)
        # Read the file to extract more links and assets
        try:
            with open(local_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                html_content = f.read()
                
            extractor = LinkExtractor()
            extractor.feed(html_content)
            
            for link in extractor.links:
                # Resolve relative URL
                resolved_url = urllib.parse.urljoin(full_url, link)
                parsed_resolved = urllib.parse.urlparse(resolved_url)
                
                # Check if it belongs to the same domain
                if parsed_resolved.netloc == urllib.parse.urlparse(BASE_URL).netloc:
                    path = parsed_resolved.path
                    # Check if it's an HTML page or directory
                    is_html = False
                    if not path or path.endswith('/') or path.endswith('.html') or path.endswith('.php') or '.' not in path.split('/')[-1]:
                        is_html = True
                        
                    if is_html:
                        if resolved_url not in downloaded_urls and resolved_url not in crawl_queue:
                            # Avoid non-page urls or actions
                            if not path.startswith('mailto:') and not path.startswith('tel:'):
                                crawl_queue.append(resolved_url)
                    else:
                        # It is an asset (CSS, JS, Image, Font)
                        asset_queue.add(resolved_url)
                elif not parsed_resolved.scheme and not parsed_resolved.netloc:
                    # Relative links with query strings or anchors
                    pass
        except Exception as e:
            print(f"Error parsing HTML {local_file_path}: {e}")

print("\n--- Crawling pages complete. Starting assets download ---")
print(f"Discovered {len(asset_queue)} assets.")

# 2. Download all assets
for asset_url in list(asset_queue):
    if asset_url in downloaded_urls:
        continue
        
    parsed_asset = urllib.parse.urlparse(asset_url)
    clean_path = clean_url_path(parsed_asset.path)
    local_file_path = os.path.join(TARGET_DIR, clean_path.lstrip('/'))
    
    success = download_file(asset_url, local_file_path)
    if success:
        downloaded_urls.add(asset_url)
        
        # If it's a CSS file, parse it for further assets (fonts, background images)
        if clean_path.endswith('.css'):
            try:
                with open(local_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    css_content = f.read()
                css_assets = parse_css_for_assets(css_content, asset_url)
                for css_asset in css_assets:
                    # Add to list of downloads if not already downloaded
                    if css_asset not in downloaded_urls:
                        parsed_css_asset = urllib.parse.urlparse(css_asset)
                        asset_path = clean_url_path(parsed_css_asset.path)
                        local_asset_path = os.path.join(TARGET_DIR, asset_path.lstrip('/'))
                        download_file(css_asset, local_asset_path)
                        downloaded_urls.add(css_asset)
            except Exception as e:
                print(f"Error parsing CSS file {local_file_path}: {e}")

print("\n--- All downloads completed successfully! ---")
