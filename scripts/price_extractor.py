#!/usr/bin/env python3
"""
price_extractor.py
Real price extractor for dawaifinder.medicines
- Scrapes Sehat.com.pk (Static HTML, reliable)
- Scrapes MedicalStore.com.pk
- Updates 'price' (strip price) and 'tablet_price' (pack price)
- Updates 'image_url' and 'description'
"""

import os
import sys
import time
import random
import logging
import requests
import statistics
import re
from typing import Dict, Any, Optional, Tuple, List
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
import mysql.connector
from mysql.connector import pooling

# ==========================================================
# Configuration
# ==========================================================

MYSQL_POOL_NAME = "price_pool"
MYSQL_POOL_SIZE = 5
MAX_WORKERS = 5
REQUEST_RETRIES = 3
RETRY_BACKOFF_BASE = 2
REQUEST_TIMEOUT = 15
POLITE_DELAY_MIN = 1.0
POLITE_DELAY_MAX = 3.0
DEFAULT_STRIPS_PER_PACK = 10
DEFAULT_TABLETS_PER_STRIP = 10
BATCH_COMMIT_SIZE = 10
CACHE_DB = "cache.sqlite"
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
CRON_DIR = os.path.dirname(SCRIPTS_DIR)
PROGRESS_FILE = os.path.join(CRON_DIR, "data", "progress.txt")

# Database Configuration
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "dawaifinder",
}

SEARCH_URLS = {
    "sehat": "https://sehat.com.pk/search.php?search_query=",
    "medicalstore": "https://medicalstore.com.pk/?post_type=product&s=",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
]

# ==========================================================
# Logging setup
# ==========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(CRON_DIR, "logs", "price_extractor.log"), encoding="utf-8")
    ]
)
logger = logging.getLogger(__name__)

# ==========================================================
# Utility functions
# ==========================================================

def wait_for_internet():
    """Simple internet wait check."""
    try:
        requests.get("https://www.google.com", timeout=5)
    except requests.RequestException:
        logger.warning("No internet connection detected; retrying...")
        time.sleep(5)

def load_progress():
    """Load last processed index."""
    if not os.path.exists(PROGRESS_FILE):
        return 0
    try:
        with open(PROGRESS_FILE, "r") as f:
            return int(f.read().strip())
    except Exception:
        return 0

def save_progress(i):
    """Save current index."""
    with open(PROGRESS_FILE, "w") as f:
        f.write(str(i))

# ==========================================================
# Cache system
# ==========================================================

class FetchCache:
    def __init__(self):
        self.store = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, code, text):
        self.store[key] = (code, text)

# ==========================================================
# Parsers
# ==========================================================

def parse_sehat(html: str, med_name: str) -> List[Tuple[float, str, str, str, str]]:
    """
    Parses Sehat.com.pk HTML.
    Returns list of (price, title, details, image_url, description).
    """
    results = []
    try:
        soup = BeautifulSoup(html, 'html.parser')
        
        price_elems = soup.find_all(string=re.compile(r"Rs"))
        
        ignore_words = {"tablet", "capsule", "syrup", "suspension", "injection", "cream", "gel", "drops", "mg", "ml", "g", "mcg"}
        query_words = [w.lower() for w in med_name.split() if w.lower() not in ignore_words and len(w) > 2]
        if not query_words:
            query_words = [w.lower() for w in med_name.split() if len(w) > 2]

        for p_text in price_elems:
            try:
                price_node = p_text.parent
                container = None
                curr = price_node
                for _ in range(5):
                    if curr.name in ['li', 'div', 'td']:
                        if curr.find('a'):
                            container = curr
                            break
                    curr = curr.parent
                    if not curr:
                        break
                
                if not container:
                    continue

                links = container.find_all('a')
                title = ""
                link_url = ""
                for link in links:
                    txt = link.get_text(strip=True)
                    if len(txt) > 3 and "Add to" not in txt: 
                        title = txt
                        link_url = link.get('href', '')
                        break
                
                if not title:
                    continue
                
                # Image extraction (Sehat specific)
                img_tag = container.find('img')
                image_url = img_tag.get('src', '') if img_tag else ""
                if image_url and not image_url.startswith('http'):
                    image_url = "https://sehat.com.pk/" + image_url.lstrip('/')

                title_lower = title.lower()
                match = False
                if med_name.lower() in title_lower:
                    match = True
                else:
                    for word in query_words:
                        if word in title_lower:
                            match = True
                            break
                
                if not match:
                    continue

                raw_price = p_text.lower().replace("rs.", "").replace("rs", "").strip()
                clean_price = re.sub(r"[^\d\.]", "", raw_price).strip()
                
                if not clean_price:
                    continue
                if clean_price.endswith('.'):
                    clean_price = clean_price[:-1]
                if clean_price.startswith('.'):
                    clean_price = clean_price[1:]
                if not clean_price:
                    continue

                price = float(clean_price)
                details = title 
                description = f"Found on Sehat.com.pk. Link: {link_url}"
                
                if price > 0:
                    results.append((price, title, details, image_url, description))
                    
            except Exception:
                continue

    except Exception as e:
        logger.error(f"Sehat: Parsing error: {e}")

    return results

def parse_medicalstore(html: str, med_name: str) -> List[Tuple[float, str, str, str, str]]:
    """
    Parses MedicalStore.com.pk HTML.
    Returns list of (price, title, details, image_url, description).
    """
    results = []
    try:
        soup = BeautifulSoup(html, 'html.parser')
        products = soup.select('li.product')
        if not products:
            products = soup.select('div.product')
            
        ignore_words = {"tablet", "capsule", "syrup", "suspension", "injection", "cream", "gel", "drops", "mg", "ml", "g", "mcg"}
        query_words = [w.lower() for w in med_name.split() if w.lower() not in ignore_words and len(w) > 2]
        if not query_words:
            query_words = [w.lower() for w in med_name.split() if len(w) > 2]

        for p in products:
            try:
                title_elem = p.select_one('h2.woocommerce-loop-product__title')
                if not title_elem:
                    title_elem = p.select_one('.product-title')
                if not title_elem:
                    continue
                    
                title = title_elem.get_text(strip=True)
                title_lower = title.lower()
                
                match = False
                if med_name.lower() in title_lower:
                    match = True
                else:
                    for word in query_words:
                        if word in title_lower:
                            match = True
                            break
                if not match:
                    continue

                price_elem = p.select_one('.price')
                if not price_elem:
                    continue
                
                price_txt = price_elem.get_text(strip=True)
                prices = re.findall(r"[\d,]+\.?\d*", price_txt)
                if not prices:
                    continue
                
                clean_price = prices[-1].replace(",", "")
                price = float(clean_price)
                
                img_elem = p.select_one('img')
                image_url = img_elem.get('src', '') if img_elem else ""
                
                link_elem = p.select_one('a.woocommerce-LoopProduct-link')
                link_url = link_elem.get('href', '') if link_elem else ""
                
                details = title
                description = f"Found on MedicalStore.com.pk. Link: {link_url}"
                
                if price > 0:
                    results.append((price, title, details, image_url, description))

            except Exception:
                continue

    except Exception as e:
        logger.error(f"MedicalStore: Parsing error: {e}")
        
    return results

PARSERS = {
    "sehat": parse_sehat,
    "medicalstore": parse_medicalstore
}

# ==========================================================
# Core Class
# ==========================================================

class PriceExtractor:
    def __init__(self,
                 db_config: Dict[str, Any],
                 search_urls: Dict[str, str],
                 cache: FetchCache,
                 pool_size: int = MYSQL_POOL_SIZE,
                 max_workers: int = MAX_WORKERS,
                 dry_run: bool = False):
        self.db_config = db_config
        self.search_urls = search_urls
        self.cache = cache
        self.max_workers = max_workers
        self.dry_run = dry_run

        try:
            self.pool = pooling.MySQLConnectionPool(
                pool_name=MYSQL_POOL_NAME,
                pool_size=pool_size,
                **db_config
            )
            logger.debug("MySQL pool created: %s", MYSQL_POOL_NAME)
        except Exception as e:
            logger.critical("Failed creating MySQL pool: %s", e)
            raise

    def _get_conn(self):
        return self.pool.get_connection()

    def _get_headers(self):
        return {"User-Agent": random.choice(USER_AGENTS)}

    def fetch_url(self, url: str) -> Tuple[Optional[int], str]:
        cached = self.cache.get(url)
        if cached:
            return cached

        for attempt in range(1, REQUEST_RETRIES + 1):
            try:
                wait_for_internet()
                headers = self._get_headers()
                resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 200:
                    self.cache.set(url, resp.status_code, resp.text)
                    return resp.status_code, resp.text
                elif resp.status_code in (429, 503):
                    wait = (RETRY_BACKOFF_BASE ** attempt) + random.random()
                    time.sleep(wait)
                else:
                    return resp.status_code, resp.text
            except requests.RequestException as e:
                wait = (RETRY_BACKOFF_BASE ** attempt) + random.random()
                logger.warning(f"Request error for {url}: {e}, retrying in {wait:.1f}s")
                time.sleep(wait)
        
        return None, f"Failed after {REQUEST_RETRIES} retries"

    def fetch_and_parse_site(self, site_key: str, base_url: str, med_name: str):
        search_term = med_name
        words = med_name.split()
        if len(words) > 2:
            clean_words = [w for w in words if w.lower() not in ["tablet", "capsule", "syrup", "suspension", "injection"]]
            if clean_words:
                search_term = " ".join(clean_words[:2])
        
        q = search_term.replace(" ", "+")
        search_url = base_url + q
        status, html_or_err = self.fetch_url(search_url)
        
        if status != 200:
            return {"site": site_key, "error": f"HTTP {status}"}

        parser = PARSERS.get(site_key)
        if not parser:
            return {"site": site_key, "error": "no parser"}

        parsed_items = parser(html_or_err, med_name)
        
        if not parsed_items:
            return {"site": site_key, "error": "no products found"}

        best_match = parsed_items[0]
        price, title, details, image_url, description = best_match

        return {
            "site": site_key,
            "price": price,
            "title": title,
            "details": details,
            "image_url": image_url,
            "description": description
        }

    def _get_medicine_rows(self, limit: Optional[int] = None):
        conn = self._get_conn()
        cur = conn.cursor()
        q = "SELECT id, name, price, tablet_price FROM medicines"
        if limit:
            q += f" LIMIT {int(limit)}"
        cur.execute(q)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows

    def update_database_for_med(self, cursor, med_id, new_price, image_url=None, description=None):
        """
        Updates price, image_url, and description.
        """
        try:
            # Update price
            sql = "UPDATE medicines SET tablet_price = %s, last_price_update = NOW()"
            params = [new_price]
            
            if image_url:
                sql += ", image_url = %s"
                params.append(image_url)
            
            if description:
                sql += ", description = %s"
                params.append(description)
                
            sql += " WHERE id = %s"
            params.append(med_id)
            
            cursor.execute(sql, tuple(params))
            return True
        except Exception as e:
            logger.exception("DB update failed for id=%s: %s", med_id, e)
            return False

    def run(self, limit: Optional[int] = None, start_idx: int = 0):
        rows = self._get_medicine_rows(limit)
        total = len(rows)
        start_idx = max(0, load_progress() or start_idx)

        updated = 0
        skipped = 0
        errors = 0
        
        conn = self._get_conn()
        cursor = conn.cursor()

        logger.info(f"Starting update for {total} medicines...")

        try:
            for i, row in enumerate(rows[start_idx:], start=start_idx):
                med_id, med_name, old_price, old_pack_price = row
                
                logger.info(f"[{i+1}/{total}] Processing: {med_name} (ID: {med_id})")

                # Try Sehat first, then MedicalStore
                result = self.fetch_and_parse_site("sehat", SEARCH_URLS["sehat"], med_name)
                
                if not result.get("price"):
                    # Try MedicalStore if Sehat failed
                    result = self.fetch_and_parse_site("medicalstore", SEARCH_URLS["medicalstore"], med_name)

                new_price = result.get("price")
                image_url = result.get("image_url")
                description = result.get("description")
                
                if new_price:
                    logger.info(f"  -> Found Price: {new_price} ({result.get('site')}) - {result.get('title')}")
                    
                    if self.dry_run:
                        logger.info(f"  [DRY RUN] Update ID {med_id}: Price={new_price}, Img={bool(image_url)}")
                        updated += 1
                    else:
                        if self.update_database_for_med(cursor, med_id, new_price, image_url, description):
                            updated += 1
                            if updated % BATCH_COMMIT_SIZE == 0:
                                conn.commit()
                                logger.info("  Batch committed.")
                        else:
                            errors += 1
                else:
                    logger.warning(f"  -> No price found.")
                    skipped += 1

                save_progress(i)
                time.sleep(random.uniform(POLITE_DELAY_MIN, POLITE_DELAY_MAX))

            if not self.dry_run:
                conn.commit()
            
            if os.path.exists(PROGRESS_FILE):
                os.remove(PROGRESS_FILE)

        except Exception as e:
            logger.critical(f"Run loop failed: {e}")
            conn.rollback()
        finally:
            cursor.close()
            conn.close()

        logger.info(f"Run Completed. Updated: {updated}, Skipped: {skipped}, Errors: {errors}")
        return {"updated": updated, "skipped": skipped, "errors": errors}

# ==========================================================
# Entrypoint
# ==========================================================

def main():
    logger.info("=== Starting price_extractor ===")
    
    # Check for dry-run flag
    dry_run = "--dry-run" in sys.argv
    
    cache = FetchCache()
    try:
        extractor = PriceExtractor(
            db_config=DB_CONFIG,
            search_urls=SEARCH_URLS,
            cache=cache,
            max_workers=MAX_WORKERS,
            dry_run=dry_run
        )
    except Exception as e:
        logger.critical("Failed initializing extractor: %s", e)
        sys.exit(1)

    start = time.time()
    res = extractor.run(limit=None)
    elapsed = round(time.time() - start, 2)
    logger.info(f"Run completed in {elapsed} seconds.")

if __name__ == "__main__":
    main()
