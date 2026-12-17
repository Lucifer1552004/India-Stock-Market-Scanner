# Day Trader Skill for India: step-by-step setup

There are three ways to use it. You can use any of them, or all three.

| way | where | you need | what you get |
| --- | --- | --- | --- |
| **A. Claude skill** | any device: phone, office laptop, friend's computer | a free Claude account | type a stock name, Claude searches the web and gives a full, checked trade idea |
| **B. Python tools** | your own PC (Windows or Mac) | Python (free) | live NSE scanner, opening-range alerts, the Time Machine (10,000 replays), news, bulk/block deals, journal |
| **C. Paste prompt** | any AI chat, no setup at all | nothing | the same method as A, pasted at the start of a chat |

A and B work together: run the tools on your PC in the morning, then ask Claude about
the results from your phone during the day.

---

## A. Claude skill (free plan, any device): about 5 minutes, done once

Do this once from a computer browser. The skill is saved to your Claude account, so
afterwards it is there wherever you log in to Claude.

1. **Unzip** `Day-Trader-Skill-for-India.zip`. Inside is a folder called
   `upload-to-claude` with a file `india-day-trader.zip`. **Do not unzip that one.**
2. Open **claude.ai** and log in (a free account is fine).
3. Turn on code execution: click your name (bottom left) > **Settings** >
   **Capabilities** > switch on **Code execution and file creation** (in the newer
   layout it is called **Create and edit files**). Skills need this.
4. Upload the skill: go to **Customize** > **Skills** > click **+** > **Create skill** >
   **Upload a skill** > choose `upload-to-claude/india-day-trader.zip`.
   You should now see **india-day-trader** in your skills list, switched on.
5. Make sure **web search** is on: in a new chat, open the tools menu in the message
   box and switch on **Web search**.
6. (Recommended) Save your rules so every chat knows them: **Settings** > **Profile** >
   in the box about personal preferences, write for example:
   > My intraday trading capital is Rs 1,00,000. Max loss per trade 1%, per day 3%,
   > max 3 trades a day, no leverage, shorts allowed, broker Zerodha (Rs 20 per order),
   > MIS square-off 15:20.
7. **Try it.** In a new chat type:
   > Analyse SBIN for intraday today.

   or: "Scan NSE for today's best intraday setups", "Any bulk deals or insider buying
   in TATASTEEL?", "How many shares of RELIANCE can I buy with a stop at 1,335?",
   "What are the charges for 50 shares of INFY bought at 1,160 and sold at 1,172?"

Notes:
- If Claude does not seem to use the skill, start your message with
  "Use the india-day-trader skill:".
- On the free plan Claude's sandbox usually cannot reach Yahoo/NSE, so it uses web
  search for prices (the skill handles this). Web prices are delayed: always check
  the live price in your broker app before you place anything.
- If your phone app does not show the skill, open **claude.ai** in the phone's
  browser, or use way C.
- The free plan has message limits. Ask for one stock at a time.

---

## B. Python tools on your PC: about 10 minutes, done once

### Windows

1. Install Python: go to **python.org/downloads**, download the latest Python 3, run
   it, and **tick "Add python.exe to PATH"** at the bottom of the first screen, then
   Install Now.
2. Unzip `Day-Trader-Skill-for-India.zip` somewhere easy, e.g. `C:\Trading\`.
3. Open the folder `Day-Trader-Skill-for-India`. Click the address bar at the top of
   the window, type `cmd` and press Enter. A black window opens in that folder.
4. Set your rules (once):
   ```
   idt setup
   ```
   It asks your capital, max loss per trade and day, trades per day, leverage,
   brokerage, shorts, and your broker's square-off time. It saves them in
   `trader\config.json` (you can edit that file in Notepad later).
5. Check it works:
   ```
   idt market
   ```
   You should see whether NSE is open, Nifty 50, Bank Nifty and India VIX.

### Mac

1. Install Python 3 from **python.org/downloads** (Macs often have it already: open
   Terminal and type `python3 --version`).
2. Unzip, open Terminal, type `cd ` (with a space), drag the
   `Day-Trader-Skill-for-India` folder into the Terminal window, press Enter.
3. `./idt.sh setup`, then `./idt.sh market`. (Use `./idt.sh` wherever this guide says `idt`.)

### Your trading day with the tools (times IST)

| time | type | what happens |
| --- | --- | --- |
| Monday, once | `idt scan universe` | refreshes the NSE stock list and price bands |
| 08:30-09:10 | `idt morning` | market, pre-market scan, news on the top stocks, bulk/block deals, insider trades |
| 09:35-10:30 | `idt scan orb` | which stocks broke out of (or below) their first-15-minute range |
| pick ONE | `idt news --tickers SBIN` | anything new on it? |
| | `idt entry check SBIN --write` | waiting / triggered, with the exact price and time |
| | `idt exit plan --write` | stop and target before you enter |
| | `idt timemachine run` | 10,000 replays + the real history: honest odds |
| | `idt size --write` | how many shares, in rupees, charges included |
| | `idt risk` | PASS or BLOCK against your rules |
| | `idt slip show` | exactly what to tap in Zerodha/Groww/Upstox |
| after you place it | `idt slip took --price 1140.6` | records it in your journal |
| | `idt alerts add --from-plan` | stop, target and 15:10 alerts |
| every few minutes | `idt alerts check` | rings when the stop, target or 15:10 hits |
| when it exits | `idt slip exit --symbol SBIN --price 1153.8 --reason target` | |
| end of day | `idt slip log` | your trades in R and rupees, risk used |

Other handy ones: `idt costs --qty 50 --buy 1160 --sell 1172` (all charges),
`idt results TCS` (quarterly results), `idt deals insider --read` (who exactly
bought), `idt help` (everything), and `--help` after any command.

**Using it with Claude from anywhere:** copy what a tool printed (for example the
`idt scan orb` list or the Time Machine result) and paste it into Claude on your
phone with "Use the india-day-trader skill: here is my scan, analyse the best one."

**Claude Code users** (paid): copy the folder `india-day-trader` into
`~/.claude/skills/` (or your project's `.claude/skills/`), and Claude runs the tools
itself, live.

---

## C. Paste prompt (works in any chat)

Open `PASTE-ME.md`, fill in your capital, copy everything below the line, paste it as
the first message of a new chat, then ask about a stock. Needs web search switched on.

---

## Troubleshooting

| problem | fix |
| --- | --- |
| `'python' is not recognized` (Windows) | reinstall Python and tick "Add python.exe to PATH", or use `py` instead of `python`; `idt.bat` tries both |
| `Could not fetch data` | check your internet; Yahoo/NSE sometimes rate-limit: wait a minute; office networks may block them |
| `Your capital is not set` | run `idt setup` |
| Strange symbols instead of text | use Windows Terminal (from the Microsoft Store) instead of the old cmd window |
| A stock is not found | use the NSE symbol exactly (e.g. `M&M`, `BAJAJ-AUTO`, `TMPV` and `TMCV` for the two Tata Motors companies after the demerger) |
| Claude ignores the skill | say "Use the india-day-trader skill" and check it is switched on under Customize > Skills |
| 2027 | when NSE publishes its 2027 holidays (usually December), add them to `extra_holidays` in `trader\config.json` as `"2027-01-26 Republic Day"` |

## Important

This is education and tooling, not financial advice. Most people who trade intraday
lose money. Nothing here places an order: you place every order yourself, in your
own broker app, only if you decide to. Prices from free sources are delayed and
unofficial; the broker's price is the one that fills. A stop-loss is a plan, not a
guarantee. Charges are estimates: your contract note is the final word.
