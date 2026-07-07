## Debate topics

The main issue with my current implementation is that it is somewhat slow; it takes about 6–7 minutes to run on 200 domains. I would like to improve the speed of the scraper. Another issue is that I find roughly 215 unique technologies instead of the 477 mentioned in the challenge.

To scale this solution, I would investigate concurrency further so I can process more websites at the same time. Also, I would need to implement checkpoints in case of program failure because it would be inefficient and impractical to rescan millions of domains from scratch.

To discover more technologies in the future, I would need to update my "technologies" folder (forked from Wappalyzer), which contains the regex rules used to identify various technologies.	

---

## My Thinking Process

First of all, before I started coding, I tried to research this topic. I had built a web scraper in the past, but a very simple one, so I had to research how a web scraper works. After I did a little bit of research (I searched on Google, YouTube, and asked Gemini and Claude), I found a tool named Wappalyzer that has a Python library. I used that to make my first prototype and found approximately 124 technologies with it, but I thought using a pre-built library was missing the point. So, with the logic that I had understood from the prototype, I started building one from scratch. First, from Wappalyzer's GitHub, I got a folder named "technologies" where I found JSON files with rules for the regex so I could find technologies in the HTML. I used httpx to get the response from the domain sites, but I saw that using httpx in a for loop was very slow, so I used Gemini and Claude to help me develop an async solution so I could send more requests asynchronously. Then, I knew I had to do a regex matcher, but I didn't know exactly how to do that, so I used Claude to generate a matching engine for me. After testing the web scraper, I saw that many sites had very few technologies on them, so I investigated further and found out about Playwright. After checking the technologies with the matcher, if a site has fewer than 4 technologies, I scan it with Playwright too, so I can try to find more with the headless browser. After applying all these rules, I put all the technologies in a set so I could know how many unique technologies I found.