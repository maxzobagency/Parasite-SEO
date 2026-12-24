# Top 10 Scout

Checks Google's top 10 for your saved keywords, finds the third-party sites that rank, tells you if you can publish there, and pings you when a new one shows up.

## Start (Windows)

1. Unzip the folder. Double-click `start.bat`, or run `py -m pip install -r requirements.txt` and then `py app.py`.
2. The tool opens at http://localhost:5057
3. Settings: paste your SERP API key. Connect Telegram, Slack, Discord or email. Press "Send a test ping".
4. Add keywords: paste your products, tick the patterns, save.
5. Press Scan now. The first scan saves what ranks today. After that the tool checks only the keywords that are due, and you hear only about what is new. If today's check time has already passed, new keywords also get scanned on their own within a minute.

Want to look around first? Run `py app.py --demo`. It uses made-up data in a separate file.

## Updating from the first version

Close the tool, unzip this over the old folder and start it again. Your keywords, keys and history in `scout.db` stay. Daily keywords switch to Smart.

## Keep it running

Automatic checks run only while the tool is open. If your PC was off at the scan time, the check runs as soon as you open the tool.
For a check that does not depend on your PC, host it on any server that runs Docker:

    docker build -t top10-scout .
    docker run -d -p 8080:8080 -e APP_PASSWORD=choose-a-long-one -v scout:/data top10-scout

It will not start on a public address without `APP_PASSWORD`. Put it behind HTTPS. Keep the /data volume, your history lives there.

## Staying inside your free searches

One keyword check is one search. Serper's 2,500 free searches are given once, not every month.

- **Smart schedule (default).** Every keyword starts at a check every 3 days. If new sites keep entering its top 10, it stays there. If little changes it moves to 7 days, then 14, and to 30 when nothing changes and no open site ranks. If 3 or more sites you can post on already rank, it is never checked slower than every 7 days.
- **Search volume is not used.** Keywords that show 0 searches can still sell.
- **Priority.** Mark the keywords you have affiliate links for, or that bring sales. They are checked every 3 days, go first, and a new site is flagged even if it ranks for only that one keyword. As long as you have priority keywords, all others are checked one step slower: 7, 14 or 30 days.
- **Monthly limit.** The tool never goes over it in any 30 days. If too many keywords are due, the most overdue go first and the rest wait a day or two.
- **Credits left** is the tool's own count. If you topped up or used the key somewhere else, correct "Credits you have" in Settings.
- One keyword per product is usually enough to spot new sites. "Coupon code" and "discount code" often show the same sites.

## When is a site flagged?

When it ranks for 2 or more of your keywords for the first time. You can change the 2 in Settings. Nothing is hidden: sites on fewer keywords wait under "On fewer keywords", and "Every site" shows all.

## On Render's free plan

- The free server sleeps after 15 quiet minutes and forgets its files. So every change is also saved to a small database and comes back on the next start. The first page load after a sleep takes about a minute.
- A GitHub Action wakes the server every morning so the due checks can run. GitHub pauses such an Action after 60 days without activity in the repo. If that happens, press Enable under Actions.
- **Render deletes its free database after 30 days.** Before that, make a free database on neon.tech, copy its connection link, and add it as `SAVE_DB_URL` under Environment on Render. The tool moves your data by itself. It pings you about 8 days before.
- Email pings are blocked on the free plan. Use Telegram, Slack or Discord.

## Your chance

Each keyword gets High, Medium or Low. It counts how many sites you can post on already rank, and how high the best one sits. High means Google already accepts third-party pages there.

## Site types

| Type | Meaning |
|---|---|
| Publish yourself | Known platform. Make an account and post |
| Looks open | Found by the tool. Many users seem to host pages there. Confirm it yourself |
| Submit a listing | Has a page to submit a coupon, deal or product |
| Community | Forum or Q&A. Promo-only posts usually get removed |
| Pitch or pay | Guest posts, contributors or sponsored placement |
| Not checked | The tool could not tell |
| No open posting | Review or store sites like G2 and Amazon |
| School or gov site | The ranking page probably got in through an upload form |
| Brand site | The product's own site |

If a type is wrong, open the site in the list and change it. Your choice stays.

## Score, out of 100

Up to 40 for how many keywords it ranks for, 25 for how high it ranks, 25 for how easy it is to get in, 10 if it is new this week. Platform rules do not change the score, they show as a note.

## Your data

Everything sits in `scout.db` in this folder, including your API keys. Do not share that file. To back up, copy it while the tool is closed.
