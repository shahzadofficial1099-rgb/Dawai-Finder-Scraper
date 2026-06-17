import csv
import time
import requests
from bs4 import BeautifulSoup
import os
import re
from datetime import datetime
import glob

# Configuration
BASE_URL = "https://healthwire.pk"
SCRAPE_URL_TEMPLATE = "https://healthwire.pk/pharmacy/medications?page={}"

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
CRON_DIR = os.path.dirname(SCRIPTS_DIR)
BACKUP_DIR = os.path.join(CRON_DIR, "data", "backups")
os.makedirs(BACKUP_DIR, exist_ok=True)

# Generate timestamped CSV filenames
TIMESTAMP = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
OUTPUT_CSV = os.path.join(BACKUP_DIR, f"medicines_{TIMESTAMP}.csv")
FAILED_CSV = os.path.join(BACKUP_DIR, f"failed_medicines_{TIMESTAMP}.csv")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
}

# CSV Fields matching database schema
CSV_FIELDS = [
    "name", "generic_name", "current_price", "old_price", "discount",
    "product_url", "image_url", "description", "ingredients", "drug_class",
    "dosage_form", "uses", "dosage", "overdose", "missed_dose", "how_to_use",
    "when_not_to_use", "side_effects", "precautions", "interactions",
    "food_interactions", "storage", "control_drug", "quick_tips"
]

def clean_text(text):
    if text:
        return text.strip()
    return ""

def cleanup_old_backups():
    # Keep only last 10 CSV files
    try:
        files = sorted(glob.glob(os.path.join(BACKUP_DIR, "medicines_*.csv")), key=os.path.getmtime, reverse=True)
        if len(files) > 10:
            for f in files[10:]:
                print(f"Deleting old backup: {os.path.basename(f)}")
                os.remove(f)
    except Exception as e:
        print(f"Error cleaning up backups: {e}")

def get_soup(url):
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code == 200:
            return BeautifulSoup(response.content, 'html.parser')
    except Exception as e:
        print(f"Error fetching {url}: {e}")
    return None

def extract_details_from_page(soup):
    details = {key: "" for key in CSV_FIELDS}
    if not soup: 
        return details

    #  FIXED: Extract Generic Name from prod-info structure
    prod_info = soup.find('ul', class_='prod-info')
    if prod_info:
        for li in prod_info.find_all('li'):
            strong = li.find('strong')
            if strong and 'generic name' in strong.get_text().lower():
                span = li.find('span')
                if span:
                    details['generic_name'] = clean_text(span.get_text())
                    print(f"    -> Found Generic Name: {details['generic_name']}")
                    break
    
    # Fallback: Try old method if not found
    if not details['generic_name']:
        generic = soup.find(class_='generic-name') or soup.find(class_='salt-name')
        if generic:
            details['generic_name'] = clean_text(generic.get_text())
    
    # Map sections
    section_map = {
        "Description": "description",
        "Ingredients": "ingredients",
        "Drug Class": "drug_class",
        "Dosage Form": "dosage_form", 
        "Uses": "uses",
        "Dosage": "dosage",
        "Overdose": "overdose", 
        "Missed Dose": "missed_dose",
        "How To Use": "how_to_use",
        "When Not to Use": "when_not_to_use",
        "Side Effects": "side_effects",
        "Precautions": "precautions",
        "Interactions": "interactions",
        "Food Interactions": "food_interactions",
        "Storage": "storage",
        "Control Drug": "control_drug",
        "Quick Tips": "quick_tips"
    }

    # Iterate potential headers
    for header in soup.find_all(['h2', 'h3', 'h4', 'strong', 'b']):
        header_text = clean_text(header.get_text())
        matched_field = None
        
        for k, v in section_map.items():
            if k.lower() in header_text.lower():
                matched_field = v
                break
        
        if matched_field:
            content = []
            next_node = header.next_sibling
            while next_node:
                if next_node.name in ['h2', 'h3', 'h4']: 
                    break
                if hasattr(next_node, 'get_text'):
                    text = clean_text(next_node.get_text())
                    if text: content.append(text)
                next_node = next_node.next_sibling
            
            details[matched_field] = "\n".join(content)

    return details

def scrape_medicines():
    total_scraped = 0
    failed_items = []
    
    start_page = 1
    end_page = 10
    
    print(f"Output CSV: {OUTPUT_CSV}")
    
    with open(OUTPUT_CSV, mode='w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        
        for page in range(start_page, end_page + 1):
            print(f"Scraping page {page}...")
            url = SCRAPE_URL_TEMPLATE.format(page)
            
            try:
                soup = get_soup(url)
                if not soup:
                    print(f"Failed to load page {page}, logging error.")
                    failed_items.append({'name': f"Page {page} Load Fail", 'url': url, 'reason': 'Connection/Status Error'})
                    continue
                
                items = soup.find_all(class_='cart_block_style1')
                if not items:
                    print(f"No items found on page {page}.")
                
                for item in items:
                    data = {k: "" for k in CSV_FIELDS}
                    try:
                        # 1. Basic Info
                        link_elem = item.find('a', href=True)
                        if not link_elem: continue
                        
                        href = link_elem['href']
                        data['product_url'] = BASE_URL + href if href.startswith('/') else href
                        
                        name_elem = item.find(class_='name')
                        data['name'] = clean_text(name_elem.get_text()) if name_elem else "Unknown"
                        
                        # Image Logic
                        img_elem = item.find('img')
                        if img_elem and img_elem.get('src'):
                            data['image_url'] = img_elem['src']
                        else:
                            data['image_url'] = "images/medical.png"
                        
                        # Price Logic
                        text_content = item.get_text()
                        prices = re.findall(r'Rs\.?\s*([\d,]+(?:\.\d+)?)', text_content)
                        cleaned_prices = []
                        for p in prices:
                            try:
                                cleaned_prices.append(float(p.replace(',', '')))
                            except: pass
                        
                        if cleaned_prices:
                            data['current_price'] = min(cleaned_prices)
                            if len(cleaned_prices) > 1:
                                data['old_price'] = max(cleaned_prices)
                        
                        disc_match = re.search(r'(\d+% OFF)', text_content, re.IGNORECASE)
                        if disc_match:
                            data['discount'] = disc_match.group(1)

                        # 2. Detail Page
                        print(f"  Fetching details for: {data['name']}")
                        detail_soup = get_soup(data['product_url'])
                        
                        if detail_soup:
                            details = extract_details_from_page(detail_soup)
                            for k, v in details.items():
                                if v: data[k] = v
                            
                            # Fallback Generic from name (only if still empty)
                            if not data['generic_name']:
                                match = re.search(r'\((.*?)\)', data['name'])
                                if match:
                                    val = match.group(1)
                                    if not any(c.isdigit() for c in val):
                                        data['generic_name'] = val
                        else:
                            print(f"  Warning: Detail fetch failed for {data['name']}")
                            failed_items.append({'name': data['name'], 'url': data['product_url'], 'reason': 'Detail Page Errors'})
                        
                        writer.writerow(data)
                        f.flush() # Ensure write
                        total_scraped += 1
                        time.sleep(0.1) 

                    except Exception as item_err:
                        print(f"Error scraping item: {item_err}")
                        failed_items.append({'name': data.get('name', 'Unknown'), 'url': data.get('product_url', ''), 'reason': str(item_err)})
                
                time.sleep(1) 
                
            except Exception as e:
                print(f"Error on page {page}: {e}")
                failed_items.append({'name': f"Page {page} generic error", 'url': url, 'reason': str(e)})

    # Log Failures
    if failed_items:
        print(f"Logging {len(failed_items)} failed items to {FAILED_CSV}")
        try:
            with open(FAILED_CSV, mode='w', newline='', encoding='utf-8') as ff:
                fieldnames = ['name', 'url', 'reason']
                writer = csv.DictWriter(ff, fieldnames=fieldnames)
                writer.writeheader()
                for fails in failed_items:
                    writer.writerow(fails)
        except Exception as e:
            print(f"Error saving failed log: {e}")

    # Cleanup
    cleanup_old_backups()
    
    # Save a reference to the latest file for db_sync
    with open(os.path.join(CRON_DIR, 'data', 'latest_csv_path.txt'), 'w') as latest:
        latest.write(OUTPUT_CSV)
        
    print(f"Done. Total items scraped: {total_scraped}")

if __name__ == "__main__":
    scrape_medicines()
