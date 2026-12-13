# Priya Raman · Channel Analytics

A one-page dashboard that tracks the performance and profitability of the Essential Creations AI influencer channel (TikTok @essential_creation, YouTube Essential Creations).

## What it shows

- Spend and revenue in £, net profit, cost per video and cost per 1,000 views
- Monthly spend pace compared with the Naive spend cap
- Views by platform, audience growth, and hook and retention rates
- Revenue mix (affiliate, sponsors, MSP/AI leads, platform ads)
- Progress towards monthly break-even, 10,000 TikTok followers and 1,000 YouTube subscribers

## Using it

1. Every Monday, the weekly summary task adds that week's channel numbers (spend, views, followers, retention) to `data.json`. The page loads that file automatically, and those weeks are marked **auto**.
2. You add only revenue: enter the week's Monday date and the revenue amounts, then save. Revenue is kept in your browser, not on GitHub.
3. Now and then, click **Export backup** to save a copy of your revenue entries.

Don't edit `data.json` by hand. The Monday task adds to it.

## Hosting on GitHub Pages

1. Create a new public repository and upload `index.html`, `data.json` and this README.
2. Go to **Settings, then Pages**, choose **Deploy from a branch**, and select `main` and `/ (root)`.
3. The site appears at `https://<your-username>.github.io/<repo-name>/` within a minute or two.

No API keys or personal data are in the code. Your numbers stay in your own browser.
