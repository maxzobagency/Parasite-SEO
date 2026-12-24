import gzip, json, sys
N = "Medium Shopify Canva Notion Figma Dropbox Zoom Slack Trello Asana Grammarly Wix".split()
P = [dict(uid=str(i), name=n, category="Sample", link=f"https://example.com/{n.lower()}?ref=test" if i < 9 else "", more_links="[]", payout="Recurring" if i % 2 else "One-time", commission="30% recurring" if i % 2 else "$20 per sale",
          cookie="", network="", coupon="", page="", portal="", email="", notes="", domain=f"{n.lower()}.com", state="", state_note="", retire_on="", archived=0, facts="{}", extra="{}", keywords=[f"{n.lower()} coupon code"]) for i, n in enumerate(N)]
json.dump(dict(programs=P, settings={}), gzip.open(sys.argv[1], "wt", encoding="utf-8"))
