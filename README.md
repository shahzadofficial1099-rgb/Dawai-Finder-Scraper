# Dawai Finder - Medical Data Scraper

This repository contains the automated web scraping and data extraction infrastructure for the Dawai Finder application. The Python scripts are designed to scrape medical databases for updated medicine names, formulations, prices, and categories, outputting the structured data directly into the database or to Excel files.

## Features
- **Automated Price Updates**: Periodically extracts the latest pricing information for medicines.
- **Database Syncing**: Directly synchronizes the newly scraped data to the Dawai Finder MySQL database.
- **Duplicate Removal**: Cleans and normalizes datasets to prevent redundancy.
- **Excel Export**: Exports raw scraped data to structured Excel or CSV formats for manual analysis.

## Tech Stack
- **Language**: Python 3.x
- **Libraries**: `requests`, `BeautifulSoup4`, `pandas`, `mysql-connector-python`

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/Dawai-Finder-Scraper.git
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

You can run individual scripts depending on the task:
- `python scripts/scraper.py` - Runs the general data extraction.
- `python scripts/price_extractor.py` - Fetches the latest medicine prices.
- `python scripts/db_sync.py` - Pushes the scraped data to your local/production database.

## Automation Setup (Cron Jobs / Task Scheduler)

### Windows (Task Scheduler)
A PowerShell script is provided to automate running these scripts periodically:
1. Open PowerShell as Administrator.
2. Run `.\setup_cron.ps1` to configure the weekly task.
3. Or manually set up a Task Scheduler job to run `run_update.bat` every week.

### Linux/macOS (Cron Jobs)
Open your crontab configuration:
```bash
crontab -e
```
Add the following line to schedule the data extraction every Sunday at 2:00 AM:
```bash
0 2 * * 0 /usr/bin/python3 /path/to/Dawai-Finder-Scraper/main.py >> /path/to/Dawai-Finder-Scraper/logs/cron.log 2>&1
```
