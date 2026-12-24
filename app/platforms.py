"""Known third-party sites and how you get content on them.

kind:
  open       make an account and publish yourself
  community  forum / Q&A / social groups, promo-only posts get removed
  submit     listing or deal submission
  pitch      editorial approval or paid placement
  closed     not open for posting articles or coupons
rule: what we know about affiliate links there. Empty means "not checked, read their terms".
You can change the type of any site inside the tool. Add new platforms here if you like.
"""
OPEN, COMM, SUB, PITCH, CLOSED = "open", "community", "submit", "pitch", "closed"

_P = [
 # host, name, kind, how you get in, affiliate rule
 ("medium.com", "Medium", OPEN, "Write a story from a free account", "Affiliate links allowed, but you must disclose them in the post"),
 ("substack.com", "Substack", OPEN, "Publish a post from a free publication", "Reported as allowed. Check your program's own terms too"),
 ("linkedin.com", "LinkedIn", OPEN, "Publish an article from your profile", ""),
 ("gamma.app", "Gamma", OPEN, "Publish a doc or site", ""),
 ("gamma.site", "Gamma", OPEN, "Publish a doc or site", ""),
 ("scribehow.com", "Scribe", OPEN, "Publish a page", ""),
 ("mystrikingly.com", "Strikingly", OPEN, "Build a free one-page site", ""),
 ("notion.site", "Notion", OPEN, "Publish a Notion page to the web", ""),
 ("sites.google.com", "Google Sites", OPEN, "Build a free site", ""),
 ("docs.google.com", "Google Docs", OPEN, "Publish a public doc", ""),
 ("github.io", "GitHub Pages", OPEN, "Publish a page from a repo", "GitHub does not allow Pages for commercial sites, so a page can be removed"),
 ("github.com", "GitHub", OPEN, "Public repo or gist", "Bulk promotion is against GitHub's policy, so a repo can be removed"),
 ("gitlab.io", "GitLab Pages", OPEN, "Publish a page from a repo", ""),
 ("gitbook.io", "GitBook", OPEN, "Publish a doc space", ""),
 ("wordpress.com", "WordPress.com", OPEN, "Start a free blog", ""),
 ("blogspot.com", "Blogger", OPEN, "Start a free blog", ""),
 ("wixsite.com", "Wix", OPEN, "Build a free site", ""),
 ("weebly.com", "Weebly", OPEN, "Build a free site", ""),
 ("webflow.io", "Webflow", OPEN, "Publish a free site", ""),
 ("framer.website", "Framer", OPEN, "Publish a free site", ""),
 ("canva.site", "Canva Sites", OPEN, "Publish a free site", ""),
 ("carrd.co", "Carrd", OPEN, "Build a one-page site", ""),
 ("tumblr.com", "Tumblr", OPEN, "Start a free blog", ""),
 ("telegra.ph", "Telegraph", OPEN, "Publish a page", ""),
 ("hashnode.dev", "Hashnode", OPEN, "Start a dev blog. Tech topics only", ""),
 ("dev.to", "DEV", OPEN, "Write a post. Tech topics only", ""),
 ("vocal.media", "Vocal", OPEN, "Submit a story for review", ""),
 ("hubpages.com", "HubPages", OPEN, "Write an article", ""),
 ("beehiiv.com", "beehiiv", OPEN, "Publish a newsletter post", ""),
 ("ghost.io", "Ghost", OPEN, "Start a blog (paid plan)", ""),
 ("coda.io", "Coda", OPEN, "Publish a doc", ""),
 ("issuu.com", "Issuu", OPEN, "Upload a document", ""),
 ("scribd.com", "Scribd", OPEN, "Upload a document", ""),
 ("slideshare.net", "SlideShare", OPEN, "Upload a deck", ""),
 ("gumroad.com", "Gumroad", OPEN, "Create a product or post page", ""),
 ("patreon.com", "Patreon", OPEN, "Publish a public post", ""),
 ("behance.net", "Behance", OPEN, "Publish a project. Creative work only", ""),
 ("netlify.app", "Netlify", OPEN, "Deploy a static page", ""),
 ("vercel.app", "Vercel", OPEN, "Deploy a static page", ""),
 ("pages.dev", "Cloudflare Pages", OPEN, "Deploy a static page", ""),
 ("myshopify.com", "Shopify store", OPEN, "Publish a blog post on your own Shopify store (paid plan)", ""),
 ("youtube.com", "YouTube", OPEN, "Publish a review or coupon video", ""),
 ("pinterest.com", "Pinterest", OPEN, "Publish a pin", "Reported as allowed with disclosure, no hidden destination"),
 ("x.com", "X", OPEN, "Post or article", ""),
 ("instagram.com", "Instagram", OPEN, "Post or reel", ""),
 ("tiktok.com", "TikTok", OPEN, "Publish a video", ""),
 ("facebook.com", "Facebook", COMM, "Page post or group post. Each group has its own rules", ""),
 ("reddit.com", "Reddit", COMM, "Post or reply in a subreddit. Read its self-promo rule first", ""),
 ("quora.com", "Quora", COMM, "Answer the question, link to your own article", "Direct affiliate links are reported to be removed as spam"),
 ("indiehackers.com", "Indie Hackers", COMM, "Post or comment as a member", ""),
 ("slickdeals.net", "Slickdeals", COMM, "Deal posts by members. Promo rules are strict", ""),
 ("hotukdeals.com", "hotukdeals", COMM, "Deal posts by members. Promo rules are strict", ""),
 ("groups.google.com", "Google Groups", COMM, "Post in a relevant group", ""),
 ("stackoverflow.com", "Stack Overflow", COMM, "Technical answers only, no promotion", ""),
 ("producthunt.com", "Product Hunt", SUB, "Product launch or discussion", ""),
 ("alternativeto.net", "AlternativeTo", SUB, "Suggest an app or alternative", ""),
 ("saashub.com", "SaaSHub", SUB, "Submit a product", ""),
 ("hackernoon.com", "HackerNoon", PITCH, "Submit a draft, editors review it", ""),
 ("techradar.com", "TechRadar", PITCH, "Editorial or paid partnership", ""),
 ("forbes.com", "Forbes", PITCH, "Editorial or paid partnership", ""),
 ("pcmag.com", "PCMag", PITCH, "Editorial", ""),
 ("cnet.com", "CNET", PITCH, "Editorial or paid partnership", ""),
 ("zdnet.com", "ZDNET", PITCH, "Editorial", ""),
 ("g2.com", "G2", CLOSED, "User reviews only. Do not post promo here", ""),
 ("capterra.com", "Capterra", CLOSED, "User reviews only. Do not post promo here", ""),
 ("trustpilot.com", "Trustpilot", CLOSED, "User reviews only. Do not post promo here", ""),
 ("wikipedia.org", "Wikipedia", CLOSED, "No promotion allowed", ""),
 ("amazon.com", "Amazon", CLOSED, "Store listings only", ""),
 ("google.com", "Google", CLOSED, "Google's own page", ""),
 ("apple.com", "Apple", CLOSED, "App listings only", ""),
 ("change.org", "Change.org", OPEN, "Anyone can start a petition page", "Meant for petitions, so a coupon page can be removed"),
 ("eventbrite.com", "Eventbrite", OPEN, "Anyone can create an event page", "Meant for events, so a coupon page can be removed"),
]
PLATFORMS = {h: dict(name=n, kind=k, how=w, rule=r) for h, n, k, w, r in _P}
ALIASES = {"youtu.be": "youtube.com", "twitter.com": "x.com", "strikingly.com": "mystrikingly.com",
           "pin.it": "pinterest.com", "framer.site": "framer.website", "framer.ai": "framer.website"}

TWO_LEVEL = set("""co.uk org.uk ac.uk gov.uk me.uk com.au net.au org.au edu.au gov.au co.in net.in org.in ac.in gov.in
firm.in gen.in com.br com.mx co.nz org.nz co.za com.sg com.my com.ph com.tr com.ar com.co com.pk com.bd com.hk com.tw
co.jp ne.jp or.jp ac.jp co.kr com.cn com.vn com.ua co.id ac.id go.id com.ng com.eg com.sa co.il co.th com.pe edu.in
edu.pk edu.bd edu.ng edu.my edu.ph edu.sg edu.vn edu.br edu.mx gov.br gov.ph""".split())
