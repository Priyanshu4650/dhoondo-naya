from typing import List, Dict
import json
from pathlib import Path
from playwright.async_api import async_playwright
import os

SESSION_FILE = Path(__file__).parent.parent / "core/credentials.json"

def load_credentials_from_json(json_file_path: Path) -> Dict:
    """Load user credentials from JSON file"""
    with open(json_file_path, 'r') as file:
        return json.load(file)

async def fetch_linkedin_jobs(location: str, role: str, experience: str) -> List[Dict]:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        
        # 1. Ensure the session file exists AND isn't empty before trying to use it
        if os.path.exists(SESSION_FILE) and os.path.getsize(SESSION_FILE) > 0:
            context = await browser.new_context(storage_state=SESSION_FILE)
        else:
            context = await browser.new_context()

        page = await context.new_page()

        # 2. Safely load credentials
        try:
            session_data = load_credentials_from_json(SESSION_FILE)
        except FileNotFoundError:
            print(f"Error: Credentials file not found at {SESSION_FILE}")
            await browser.close()
            return []

        # 3. Navigate to LinkedIn FIRST to establish state before checking for the nav bar
        await page.goto("https://www.linkedin.com/")
        
        # Check if we are logged in by waiting briefly for the global nav
        try:
            await page.wait_for_selector(".global-nav", timeout=5000)
            print("Session valid. Already logged in.")
        except:
            print("Not logged in. Initiating login flow...")
            # FIX: Use bracket notation for dictionary keys
            await login_to_linkedin(page, session_data["email"], session_data["password"])
        
        search_url = f"https://www.linkedin.com/jobs/search/?keywords={role}&location={location}"
        await page.goto(search_url)

        # 4. Handle differing selectors for logged-in vs logged-out views
        try:
            # We look for either the logged-out list or the logged-in list
            await page.wait_for_selector('.jobs-search__results-list, .scaffold-layout__list', timeout=10000)
        except Exception:
            print("Could not find job results. The selectors may have changed, or you hit a CAPTCHA.")
            await browser.close()
            return []

        # Target both logged-out and logged-in card containers
        job_listings = await page.locator('div.base-search-card, div.job-card-container').all()

        results = []
        for card in job_listings[:10]:  # Get first 10 results
            try:
                # Using comma-separated selectors to handle both UI states
                title = await card.locator('h3.base-search-card__title, strong.job-card-list__title, a.job-card-list__title').first.inner_text()
                company = await card.locator('h4.base-search-card__subtitle, span.job-card-container__primary-description').first.inner_text()
                location_text = await card.locator('span.job-search-card__location, li.job-card-container__metadata-item').first.inner_text()
                
                # Links are nested differently based on auth state
                link_locator = card.locator('a.base-card__full-link, a.job-card-list__title, a.job-card-container__link').first
                link = await link_locator.get_attribute('href') if await link_locator.count() > 0 else "No link found"

                results.append({
                    "title": title.strip(),
                    "company": company.strip(),
                    "location": location_text.strip(),
                    # Clean up the long tracking parameters LinkedIn attaches to URLs
                    "link": link.split('?')[0] if link != "No link found" else link
                })
            except Exception as e:
                print(f"Skipping a card due to parsing error: {e}")
                continue

        await browser.close()
        return results

async def login_to_linkedin(page, email, password):
    await page.goto("https://www.linkedin.com/login")
    await page.fill("#email", email)
    await page.fill("#password", password)
    await page.click("button[type='submit']")
    
    try:
        await page.wait_for_selector(".global-nav", timeout=10000)
        # Ensure the parent directories exist before saving state
        os.makedirs(os.path.dirname(SESSION_FILE), exist_ok=True)
        await page.context.storage_state(path=SESSION_FILE)
        print("Login successful and session state saved.")
    except Exception as e:
        print(f"Login failed or encountered a CAPTCHA: {e}")