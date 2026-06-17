import os
import mysql.connector

# Configuration
DB_CONFIG = {
    'host': os.getenv('MYSQL_HOST', '127.0.0.1'),
    'user': os.getenv('MYSQL_USER', 'root'),
    'password': '', 
    'database': 'dawaifinder'
}

def clean_duplicates():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        
        print("Scanning for duplicate product URLs...")
        
        # Identify duplicates: same product_url, keep max ID
        # MySQL DELETE JOIN syntax
        query = """
        DELETE t1 FROM medicines t1
        INNER JOIN medicines t2 
        WHERE t1.id < t2.id AND t1.product_url = t2.product_url
        """
        
        cursor.execute(query)
        print(f"Removed {cursor.rowcount} duplicate entries based on URL.")
        
        # Also clean up empty entries
        cursor.execute("DELETE FROM medicines WHERE name IS NULL OR name = ''")
        print(f"Removed {cursor.rowcount} empty name entries.")
        
        conn.commit()
        cursor.close()
        conn.close()
        
    except Exception as e:
        print(f"Error cleaning duplicates: {e}")

if __name__ == "__main__":
    clean_duplicates()
