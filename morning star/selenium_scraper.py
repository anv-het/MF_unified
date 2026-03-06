"""
Morningstar Fund Scraper - Using Selenium
Extracts ALL fund names, codes, and URLs from Morningstar India
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import csv
import time
import re

print("=" * 80)
print("MORNINGSTAR FUND SCRAPER - SELENIUM VERSION")
print("=" * 80)

# Setup Chrome options
chrome_options = Options()
chrome_options.add_argument('--headless')  # Run in background
chrome_options.add_argument('--no-sandbox')
chrome_options.add_argument('--disable-dev-shm-usage')
chrome_options.add_argument('--disable-gpu')
chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

print("\n[1/4] Initializing browser...")
try:
    driver = webdriver.Chrome(options=chrome_options)
    print("✓ Browser ready")
except Exception as e:
    print(f"❌ Error: {e}")
    print("\nPLEASE INSTALL ChromeDriver:")
    print("  pip install selenium webdriver-manager")
    print("  OR download from: https://chromedriver.chromium.org/")
    exit(1)

factsheet_url = "https://www.morningstar.in/funds/factsheets.aspx"
all_funds = []
fund_codes_seen = set()

try:
    print(f"\n[2/4] Loading page: {factsheet_url}")
    driver.get(factsheet_url)
    time.sleep(5)  # Wait for page to load
    print("✓ Page loaded")
    
    print("\n[3/4] Extracting fund houses...")
    # Find the fund house dropdown
    fund_house_select = Select(driver.find_element(By.ID, "ctl00_ContentPlaceHolder1_ddlFundHouses"))
    fund_houses = [(option.get_attribute("value"), option.text) for option in fund_house_select.options if option.get_attribute("value") != "0"]
    
    print(f"✓ Found {len(fund_houses)} fund houses")
    
    print(f"\n[4/4] Extracting funds from each fund house...")
    print("-" * 80)
    
    for idx, (fund_house_code, fund_house_name) in enumerate(fund_houses, 1):
        print(f"[{idx}/{len(fund_houses)}] {fund_house_name[:50]:50}", end=" ", flush=True)
        
        try:
            # Select the fund house
            fund_house_dropdown = Select(driver.find_element(By.ID, "ctl00_ContentPlaceHolder1_ddlFundHouses"))
            fund_house_dropdown.select_by_value(fund_house_code)
            
            # Wait for content to load
            time.sleep(3)
            
            # Find all fund links
            links = driver.find_elements(By.TAG_NAME, "a")
            found_count = 0
            
            for link in links:
                try:
                    href = link.get_attribute("href")
                    if not href:
                        continue
                    
                    # Look for mutual fund overview pages
                    if "/mutualfunds/" in href and "/overview.aspx" in href:
                        match = re.search(r'/mutualfunds/(f[0-9a-z]+)/(.*?)/overview\.aspx', href, re.IGNORECASE)
                        if match:
                            fund_code = match.group(1).upper()
                            slug = match.group(2)
                            fund_name = link.text.strip()
                            
                            # Skip if already seen or no name
                            if fund_code in fund_codes_seen or not fund_name:
                                continue
                            
                            fund_codes_seen.add(fund_code)
                            
                            all_funds.append({
                                "Fund Name": fund_name,
                                "Fund Code": fund_code,
                                "Slug": slug,
                                "URL": href,
                                "Fund House": fund_house_name
                            })
                            found_count += 1
                except:
                    continue
            
            print(f"→ {found_count} funds")
            
        except Exception as e:
            print(f"❌ Error: {str(e)[:50]}")
    
    print("-" * 80)
    print(f"\n✓ Total unique funds extracted: {len(all_funds)}")
    
    # Save to CSV
    print("\nSaving to CSV...")
    output_file = "morningstar_all_funds_selenium.csv"
    
    with open(output_file, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["Fund Name", "Fund Code", "Slug", "URL", "Fund House"])
        writer.writeheader()
        writer.writerows(all_funds)
    
    print(f"✓ Saved to {output_file}")
    
    # Display summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total Fund Houses: {len(fund_houses)}")
    print(f"Total Unique Funds: {len(all_funds)}")
    print(f"Output File: {output_file}")
    
    # Display first 5 funds as preview
    if all_funds:
        print("\nPreview (first 5 funds):")
        print("-" * 80)
        for i, fund in enumerate(all_funds[:5], 1):
            print(f"{i}. {fund['Fund Name']}")
            print(f"   Code: {fund['Fund Code']}")
            print(f"   Fund House: {fund['Fund House']}")
            print()
    
    print("=" * 80)

finally:
    driver.quit()
    print("\n✓ Browser closed")
