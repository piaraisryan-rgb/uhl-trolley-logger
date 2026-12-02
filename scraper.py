import asyncio, hashlib, io, os
from datetime import datetime, timezone
import pandas as pd
from playwright.async_api import async_playwright

BASE = "https://inmo.ie"
PATH = "/News-Campaigns/Trolley-Watch"
FULL_URL = BASE + PATH

async def scrape_inmo():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        await page.goto(FULL_URL, wait_until="networkidle", timeout=45000)
        await page.wait_for_function("() => document.body.innerText.includes('Limerick')", timeout=20000)
        rendered_html = await page.content()
        await browser.close()

    sha256_hash = hashlib.sha256(rendered_html.encode("utf-8")).hexdigest()
    tables = pd.read_html(io.StringIO(rendered_html))
    target_df = next(
        t.copy() for t in tables
        if any("hospital" in str(c).lower() for c in t.columns) and any("total" in str(c).lower() for c in t.columns)
    )

    target_df.columns = [str(c).strip() for c in target_df.columns]
    num_cols = [c for c in target_df.columns if any(k in c.lower() for k in ("trolley", "ward", "total"))]
    for col in num_cols:
        target_df[col] = pd.to_numeric(target_df[col], errors="coerce").fillna(0).astype(int)

    hospitals_df = target_df[~target_df.iloc[:, 0].astype(str).str.contains("^Total$", case=False, na=False)].copy()
    if len(num_cols) >= 3:
        assert ((hospitals_df[num_cols[0]] + hospitals_df[num_cols[1]]) == hospitals_df[num_cols[2]]).all(), "Math mismatch!"

    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hospitals_df.insert(0, "Date_UTC", today_utc)
    hospitals_df["Source_SHA256"] = sha256_hash

    os.makedirs("data", exist_ok=True)
    save_csv("data/national_daily_log.csv", hospitals_df, today_utc)
    uhl_df = hospitals_df[hospitals_df.iloc[:, 1].astype(str).str.contains("Limerick", case=False, na=False)].copy()
    save_csv("data/uhl_daily_log.csv", uhl_df, today_utc)

def save_csv(path, new_df, date_str):
    if os.path.exists(path):
        old = pd.read_csv(path)
        new_df = pd.concat([old[old["Date_UTC"] != date_str], new_df], ignore_index=True)
    new_df.to_csv(path, index=False)

if __name__ == "__main__":
    asyncio.run(scrape_inmo())
