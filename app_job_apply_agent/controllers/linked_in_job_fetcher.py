from typing import List, Dict
import json
from pathlib import Path
from playwright.async_api import async_playwright
import os

SESSION_FILE = Path(__file__).parent.parent / "core/credentials.json"
SESSION_STATE_FILE = Path(__file__).parent.parent / "core/session_state.json"

def load_credentials_from_json(json_file_path: Path) -> Dict:
    """Load user credentials from JSON file"""
    with open(json_file_path, 'r') as file:
        return json.load(file)

async def fetch_linkedin_jobs(location: str, role: str, experience: str) -> List[Dict]:
    # --- Pre-flight checks ---
    if not os.path.exists(SESSION_FILE):
        print(f"Error: Credentials file not found at {SESSION_FILE}")
        return []

    try:
        session_data = load_credentials_from_json(SESSION_FILE)
        if "email" not in session_data or "password" not in session_data:
            print("Error: credentials.json must contain 'email' and 'password' fields.")
            return []
    except json.JSONDecodeError:
        print("Error: credentials.json is malformed.")
        return []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)

        try:
            # Use saved session if available
            if os.path.exists(SESSION_STATE_FILE) and os.path.getsize(SESSION_STATE_FILE) > 0:
                context = await browser.new_context(storage_state=SESSION_STATE_FILE)
            else:
                context = await browser.new_context()

            page = await context.new_page()

            global search_url
            search_url = f"https://www.linkedin.com/jobs/search/?keywords={role}&location={location}&f_E={experience}"
            
            # --- Check login state ---
            await page.goto("https://www.linkedin.com/jobs", wait_until="domcontentloaded")
            await page.wait_for_timeout(1000)
            await page.goto(search_url, wait_until="domcontentloaded")
            print(f"Navigating to job search: {search_url}")

            try:
                await page.wait_for_selector(".global-nav", timeout=5000)
                print("Session valid. Already logged in.")
            except:
                if os.path.exists(SESSION_STATE_FILE):
                    print("Session expired. Removing old session...")
                    os.remove(SESSION_STATE_FILE)
                    # Recreate context without stale session
                    await context.close()
                    context = await browser.new_context()
                    page = await context.new_page()

                print("Not logged in. Initiating login flow...")
                success = await login_to_linkedin(page, session_data["email"], session_data["password"])
                if not success:
                    print("Login failed. Aborting job fetch.")
                    await browser.close()
                    return []

            try:
                await page.wait_for_selector(
                    '.jobs-search__results-list, .scaffold-layout__list',
                    timeout=10000
                )
            except Exception:
                print("Could not find job results. Possible CAPTCHA or selector change.")
                await browser.close()
                return []

            # Scroll to load more cards
            await page.evaluate("window.scrollBy(0, 800)")
            await page.wait_for_timeout(1500)

            job_listings = await page.locator('div.base-search-card, div.job-card-container').all()
            print(f"Found {len(job_listings)} job cards.")

            if not job_listings:
                print("No job listings found.")
                await browser.close()
                return []

            results = []
            for card in job_listings[:10]:
                try:
                    title_locator = card.locator(
                        'h3.base-search-card__title, strong.job-card-list__title, a.job-card-list__title'
                    ).first
                    company_locator = card.locator(
                        'h4.base-search-card__subtitle, span.job-card-container__primary-description'
                    ).first
                    location_locator = card.locator(
                        'span.job-search-card__location, li.job-card-container__metadata-item'
                    ).first
                    link_locator = card.locator(
                        'a.base-card__full-link, a.job-card-list__title, a.job-card-container__link'
                    ).first

                    # Skip card if essential fields are missing
                    if not await title_locator.count() or not await company_locator.count():
                        print("Skipping card: missing title or company.")
                        continue

                    title = (await title_locator.inner_text()).strip()
                    company = (await company_locator.inner_text()).strip()
                    location_text = (await location_locator.inner_text()).strip() if await location_locator.count() else "N/A"
                    link = await link_locator.get_attribute('href') if await link_locator.count() else "No link found"

                    results.append({
                        "title": title,
                        "company": company,
                        "location": location_text,
                        "link": link.split('?')[0] if link and link != "No link found" else link
                    })

                except Exception as e:
                    print(f"Skipping a card due to parsing error: {e}")
                    continue

            print(f"Successfully scraped {len(results)} job listings.")
            await browser.close()
            return results

        except Exception as e:
            print(f"Unexpected error during job fetch: {e}")
            await browser.close()
            return []


async def login_to_linkedin(page, email: str, password: str) -> bool:
    try:
        await page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
        await page.fill("#username", email)
        await page.fill("#password", password)
        await page.click("button[type='submit']")

        # Wait for either global-nav (success), or checkpoint (MFA)
        try:
            await page.wait_for_selector(".global-nav, [href='/checkpoint/lg/login-submit']", timeout=15000)
        except:
            pass

        # Handle MFA checkpoint if redirected there
        if "checkpoint" in page.url:
            print("MFA checkpoint detected. Please approve from your device (waiting up to 90 seconds)...")
            try:
                # Wait until URL is no longer a checkpoint
                await page.wait_for_function(
                    "() => !window.location.href.includes('checkpoint')",
                    timeout=90000
                )
                print("MFA approved! Waiting for feed to load...")
                await page.wait_for_load_state("domcontentloaded")
            except Exception:
                print("MFA timed out or was not approved.")
                return False

        # Final nav check
        try:
            os.makedirs(os.path.dirname(SESSION_STATE_FILE), exist_ok=True)
            await page.context.storage_state(path=SESSION_STATE_FILE)
            print("Login successful. Session state saved.")
            return True
        except Exception:
            print(f"Login failed: global-nav not found. Current URL: {page.url}")
            return False

        await page.goto(search_url)
        
    except Exception as e:
        print(f"Unexpected error during login: {e}")
        return False