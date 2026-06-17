import csv
import os
import mysql.connector
from datetime import datetime

# Configuration
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
CRON_DIR = os.path.dirname(SCRIPTS_DIR)
LATEST_CSV_PATH_FILE = os.path.join(CRON_DIR, 'data', 'latest_csv_path.txt')

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "dawaifinder",
}

# Mapping: CSV Field -> Database Column
FIELD_MAPPING = {
    "name": "name",
    "generic_name": "generic_name",
    "current_price": "current_price",
    "old_price": "old_price",
    "discount": "discount",
    "product_url": "product_url",
    "image_url": "image_url",
    "description": "description",
    "ingredients": "ingredients",
    "drug_class": "drug_class",
    "dosage_form": "dosage_form",
    "uses": "uses",
    "dosage": "dosage",
    "overdose": "overdose_info",
    "missed_dose": "missed_dose_info",
    "how_to_use": "how_to_use",
    "when_not_to_use": "when_not_to_use",
    "side_effects": "side_effects",
    "precautions": "precautions",
    "interactions": "interactions",
    "food_interactions": "food_interactions",
    "storage": "storage",
    "control_drug": "control_drug",
    "quick_tips": "quick_tips"
}

def sync_database():
    if not os.path.exists(LATEST_CSV_PATH_FILE):
        print(f"Error: {LATEST_CSV_PATH_FILE} not found. Run scraper first.")
        return

    with open(LATEST_CSV_PATH_FILE, 'r') as f:
        csv_path = f.read().strip()

    if not os.path.exists(csv_path):
        print(f"Error: CSV file {csv_path} not found.")
        return

    print(f"Starting sync from: {csv_path}")
    
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor(dictionary=True)
        
        inserted = 0
        updated = 0
        skipped = 0

        with open(csv_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                product_url = row.get('product_url')
                if not product_url:
                    continue

                # Clean up price values (handle empty strings)
                try:
                    row['current_price'] = float(row['current_price']) if row.get('current_price') else 0.0
                    row['old_price'] = float(row['old_price']) if row.get('old_price') else 0.0
                except:
                    row['current_price'] = 0.0
                    row['old_price'] = 0.0

                # Check if exists
                cursor.execute("SELECT id, current_price, generic_name FROM medicines WHERE product_url = %s", (product_url,))
                db_record = cursor.fetchone()

                if db_record:
                    # Update Logic: Check if price or generic name changed
                    db_price = float(db_record['current_price']) if db_record['current_price'] else 0.0
                    csv_price = row['current_price']
                    db_generic = db_record['generic_name'] or ""
                    csv_generic = row['generic_name'] or ""

                    price_changed = abs(db_price - csv_price) > 0.01
                    generic_changed = csv_generic and csv_generic != db_generic

                    if price_changed or generic_changed:
                        # Log the change
                        if price_changed:
                            print(f"  [Price Update] {row['name']}: {db_price} -> {csv_price}")
                        if generic_changed:
                            print(f"  [Generic Update] {row['name']}: '{db_generic}' -> '{csv_generic}'")

                        # Build UPDATE query
                        update_fields = []
                        params = []
                        for csv_field, db_col in FIELD_MAPPING.items():
                            update_fields.append(f"{db_col} = %s")
                            params.append(row.get(csv_field, ""))
                        
                        # Add last_price_update if price changed
                        if price_changed:
                            update_fields.append("last_price_update = NOW()")

                        params.append(db_record['id'])
                        
                        query = f"UPDATE medicines SET {', '.join(update_fields)} WHERE id = %s"
                        cursor.execute(query, tuple(params))
                        updated += 1
                    else:
                        skipped += 1
                else:
                    # Insert Logic
                    print(f"  [New Item] {row['name']}")
                    cols = []
                    placeholders = []
                    params = []
                    for csv_field, db_col in FIELD_MAPPING.items():
                        cols.append(db_col)
                        placeholders.append("%s")
                        params.append(row.get(csv_field, ""))
                    
                    query = f"INSERT INTO medicines ({', '.join(cols)}) VALUES ({', '.join(placeholders)})"
                    cursor.execute(query, tuple(params))
                    inserted += 1

        conn.commit()
        print("-" * 30)
        print(f"Sync Complete:")
        print(f"  Inserted: {inserted}")
        print(f"  Updated:  {updated}")
        print(f"  Skipped:  {skipped}")
        print("-" * 30)

        cursor.close()
        conn.close()

    except Exception as e:
        print(f"Error during sync: {e}")

if __name__ == "__main__":
    sync_database()
