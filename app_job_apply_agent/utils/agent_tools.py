import json
import asyncio
from pathlib import Path
from typing import List, Dict, Optional

import pypdf
from playwright.async_api import async_playwright

from app_job_apply_agent.shared.models.ollama import client as ollama_client

CREDENTIALS_FILE = Path(__file__).parent.parent / "core/credentials.json"
SESSION_FILE = Path(__file__).parent.parent / "core/session_state.json"


# ── CV ────────────────────────────────────────────────────────────────────────

def read_resume(cv_path: str) -> str:
    path = Path(cv_path)
    if path.suffix.lower() == ".pdf":
        reader = pypdf.PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return path.read_text(encoding="utf-8")


# ── LinkedIn auth ─────────────────────────────────────────────────────────────

async def _ensure_logged_in(page, creds: Dict):
    if "linkedin.com" not in page.url or await page.query_selector(".global-nav") is None:
        await page.goto("https://www.linkedin.com/login")
        await page.fill("#username", creds["email"])
        await page.fill("#password", creds["password"])
        await page.click("button[type='submit']")
        try:
            await page.wait_for_selector(".global-nav", timeout=15000)
            await page.context.storage_state(path=str(SESSION_FILE))
        except Exception:
            raise RuntimeError("LinkedIn login failed — check credentials or CAPTCHA.")


# ── Job fetching ──────────────────────────────────────────────────────────────

async def fetch_jobs(role: str, location: str, max_pages: int = 3) -> List[Dict]:
    creds = json.loads(CREDENTIALS_FILE.read_text())
    jobs: List[Dict] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = (
            await browser.new_context(storage_state=str(SESSION_FILE))
            if SESSION_FILE.exists()
            else await browser.new_context()
        )
        page = await context.new_page()
        await _ensure_logged_in(page, creds)

        for page_num in range(max_pages):
            start = page_num * 25
            url = (
                f"https://www.linkedin.com/jobs/search/"
                f"?keywords={role}&location={location}&start={start}"
            )
            await page.goto(url)

            try:
                await page.wait_for_selector("ul.jobs-search__results-list", timeout=10000)
            except Exception:
                break

            cards = await page.locator("div.base-search-card").all()
            for card in cards:
                try:
                    title = (await card.locator("h3.base-search-card__title").inner_text()).strip()
                    company = (await card.locator("h4.base-search-card__subtitle").inner_text()).strip()
                    loc = (await card.locator("span.job-search-card__location").inner_text()).strip()
                    link = await card.locator("a.base-card__full-link").get_attribute("href")
                    easy_apply = await card.locator("span.job-posting-benefits__text").count() > 0
                    jobs.append({
                        "title": title,
                        "company": company,
                        "location": loc,
                        "link": link,
                        "easy_apply": easy_apply,
                    })
                except Exception:
                    continue

            await asyncio.sleep(1)

        await browser.close()

    return jobs


# ── Filtering via Ollama ──────────────────────────────────────────────────────

def filter_jobs(cv_text: str, jobs: List[Dict], user_requirement: str) -> Dict[str, List[Dict]]:
    easy_apply_matches: List[Dict] = []
    manual_matches: List[Dict] = []

    for job in jobs:
        prompt = (
            "You are a job-matching assistant.\n\n"
            f"CV:\n{cv_text[:3000]}\n\n"
            f"User requirement: {user_requirement}\n\n"
            f"Job:\nTitle: {job['title']}\nCompany: {job['company']}\nLocation: {job['location']}\n\n"
            'Reply with JSON only: {"match": true/false, "reason": "short reason"}'
        )
        try:
            raw = ollama_client.generate(prompt=prompt).get("response", "{}")
            result = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
            if result.get("match"):
                job["match_reason"] = result.get("reason", "")
                (easy_apply_matches if job["easy_apply"] else manual_matches).append(job)
        except Exception:
            continue

    return {"easy_apply": easy_apply_matches, "manual": manual_matches}


# ── Easy Apply — field filling ────────────────────────────────────────────────

def _ollama_answer(cv_text: str, label: str, field_type: str, options: Optional[List[str]] = None) -> Optional[str]:
    """Ask Ollama for a field value. Returns None if not confident."""
    options_hint = f"\nOptions: {options}" if options else ""
    prompt = (
        "You are filling a job application form.\n\n"
        f"CV:\n{cv_text[:3000]}\n\n"
        f'Field: "{label}" (type: {field_type}){options_hint}\n\n'
        "Reply with JSON only:\n"
        '{"answer": "<value>", "confident": true}  -- if CV has enough info\n'
        '{"answer": null, "confident": false}       -- if unsure'
    )
    try:
        raw = ollama_client.generate(prompt=prompt).get("response", "{}")
        result = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
        if result.get("confident") and result.get("answer"):
            return str(result["answer"])
    except Exception:
        pass
    return None


def _ask_user(job_title: str, label: str, options: Optional[List[str]] = None) -> str:
    """Prompt the user in the terminal for a field value."""
    print(f"\n[?] Applying for: {job_title}")
    print(f"    Field : \"{label}\"")
    if options:
        print(f"    Options: {options}")
    return input("    Your answer: ").strip()


async def _fill_modal_step(page, cv_text: str, job_title: str):
    """Fill all visible form fields on the current Easy Apply modal step."""
    modal = page.locator("div.jobs-easy-apply-modal")

    # text / number inputs
    for inp in await modal.locator("input:not([type='hidden']):not([type='submit']):not([type='radio'])").all():
        if (await inp.input_value()).strip():
            continue
        label = (
            await inp.get_attribute("aria-label")
            or await inp.get_attribute("placeholder")
            or await inp.get_attribute("name")
            or "unknown field"
        )
        field_type = await inp.get_attribute("type") or "text"
        answer = _ollama_answer(cv_text, label, field_type) or _ask_user(job_title, label)
        await inp.fill(answer)

    # textareas
    for ta in await modal.locator("textarea").all():
        if (await ta.input_value()).strip():
            continue
        label = (
            await ta.get_attribute("aria-label")
            or await ta.get_attribute("placeholder")
            or await ta.get_attribute("name")
            or "unknown field"
        )
        answer = _ollama_answer(cv_text, label, "textarea") or _ask_user(job_title, label)
        await ta.fill(answer)

    # select dropdowns
    for sel in await modal.locator("select").all():
        label = (
            await sel.get_attribute("aria-label")
            or await sel.get_attribute("name")
            or "unknown field"
        )
        options = [(await opt.inner_text()).strip() for opt in await sel.locator("option").all()]
        answer = _ollama_answer(cv_text, label, "select", options) or _ask_user(job_title, label, options)
        await sel.select_option(label=answer)

    # radio buttons (grouped in fieldsets)
    for fieldset in await modal.locator("fieldset").all():
        legend = (await fieldset.locator("legend").inner_text()).strip()
        radios = await fieldset.locator("input[type='radio']").all()
        radio_labels = []
        for r in radios:
            rid = await r.get_attribute("id")
            lbl = fieldset.locator(f"label[for='{rid}']")
            radio_labels.append((await lbl.inner_text()).strip() if await lbl.count() > 0 else rid)

        answer = _ollama_answer(cv_text, legend, "radio", radio_labels) or _ask_user(job_title, legend, radio_labels)
        for r, lbl_text in zip(radios, radio_labels):
            if answer.lower() in lbl_text.lower():
                await r.click()
                break


# ── Easy Apply — main ─────────────────────────────────────────────────────────

async def apply_to_jobs(jobs: List[Dict], cv_text: str) -> List[Dict]:
    creds = json.loads(CREDENTIALS_FILE.read_text())
    results: List[Dict] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = (
            await browser.new_context(storage_state=str(SESSION_FILE))
            if SESSION_FILE.exists()
            else await browser.new_context()
        )
        page = await context.new_page()
        await _ensure_logged_in(page, creds)

        for job in jobs:
            print(f"\n── Applying: {job['title']} @ {job['company']} ──")
            try:
                await page.goto(job["link"])
                await page.wait_for_selector("button.jobs-apply-button", timeout=8000)
                await page.click("button.jobs-apply-button")
                await asyncio.sleep(1)

                for step in range(10):
                    await _fill_modal_step(page, cv_text, job["title"])
                    await asyncio.sleep(0.5)

                    submit_btn = page.locator("button[aria-label='Submit application']")
                    review_btn = page.locator("button[aria-label='Review your application']")
                    next_btn   = page.locator("button[aria-label='Continue to next step']")

                    if await submit_btn.count() > 0:
                        await submit_btn.click()
                        job["applied"] = True
                        print("   ✓ Applied!")
                        break
                    elif await review_btn.count() > 0:
                        await review_btn.click()
                    elif await next_btn.count() > 0:
                        await next_btn.click()
                    else:
                        job["applied"] = False
                        print(f"   ✗ Unknown modal state at step {step}.")
                        break
                else:
                    job["applied"] = False

            except Exception as e:
                job["applied"] = False
                job["error"] = str(e)
                print(f"   ✗ Error: {e}")

            results.append(job)
            await asyncio.sleep(2)

        await browser.close()

    return results
