import datetime
import sqlite3
import feedparser
import requests
from groq import Groq
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# --- API KEYS ---
TELEGRAM_BOT_TOKEN = '8978258214:AAFyOWoIGYItuDKNc51P1gUDTNiGJ-jOO0k'
GROQ_API_KEY = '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'

# --- RSS FEEDS LIST ---
RSS_FEEDS = [
    'https://gamingbolt.com/feed',
    'https://www.gamespot.com/feeds/news/',
    'https://www.eurogamer.net/feed/news',
    'https://www.pushsquare.com/feeds/news',
    'https://www.videogameschronicle.com/feed/',
    'https://www.gematsu.com/feed',
    'https://egw.news/rss/news',
    'https://kotaku.com/rss',
    'https://tech4gamers.com/feed/',
    'https://www.polygon.com/rss/index.xml',
    'https://www.gamesradar.com/rss/',
    'https://www.thegamer.com/feed/category/game-news/',
    'https://www.vgchartz.com/gamedb/news_rss.php',
    'https://www.pcgamer.com/rss/',
    'https://insider-gaming.com/feed/',
    'https://www.windowscentral.com/rss.xml',
    'https://www.reddit.com/r/GamingLeaksAndRumours/new/.rss'
]

groq_client = Groq(api_key=GROQ_API_KEY)

# --- DATABASE MANAGEMENT ---
def init_db():
    conn = sqlite3.connect('sent_news.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sent_articles (
            link TEXT PRIMARY KEY
        )
    ''')
    conn.commit()
    conn.close()

def is_link_sent(link):
    conn = sqlite3.connect('sent_news.db')
    cursor = conn.cursor()
    cursor.execute('SELECT link FROM sent_articles WHERE link = ?', (link,))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def mark_link_as_sent(link):
    conn = sqlite3.connect('sent_news.db')
    cursor = conn.cursor()
    cursor.execute('INSERT OR IGNORE INTO sent_articles (link) VALUES (?)', (link,))
    conn.commit()
    conn.close()

# --- FETCH TODAY'S NEWS (SAFE & ROBUST) ---
def fetch_today_news():
    raw_news = []
    today = datetime.datetime.now(datetime.timezone.utc).date()
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}

    for feed_url in RSS_FEEDS:
        try:
            # دریافت اطلاعات سایت با تایم‌اوت ۱۰ ثانیه‌ای
            response = requests.get(feed_url, headers=headers, timeout=10)
            if response.status_code != 200:
                continue
                
            feed = feedparser.parse(response.content)
            for entry in feed.entries:
                link = getattr(entry, 'link', '')
                if not link or is_link_sent(link):
                    continue

                published = getattr(entry, 'published_parsed', None) or getattr(entry, 'updated_parsed', None)
                if published:
                    pub_date = datetime.datetime(*published[:6], tzinfo=datetime.timezone.utc).date()
                    if pub_date == today:
                        raw_news.append({
                            'title': getattr(entry, 'title', 'No Title'),
                            'summary': getattr(entry, 'summary', getattr(entry, 'title', '')),
                            'link': link
                        })
        except Exception as e:
            # اگر یک سایت کند بود یا قطع شد، اسکیپ می‌شود و ربات کرش نمیکند
            print(f"Skipping {feed_url} due to error: {e}")
            continue

    return raw_news

# --- AI PROCESSING WITH GROQ ---
def process_news_with_groq(news_list):
    if not news_list:
        return []

    prompt = "Review the following gaming news and rumors:\n"
    for idx, item in enumerate(news_list):
        prompt += f"\n[{idx+1}] Title: {item['title']}\nSummary: {item['summary']}\nLink: {item['link']}\n"

    prompt += """
    Instructions:
    1. Identify articles with identical topics/subjects. From duplicates, keep ONLY the one with the most complete information and remove the rest.
    2. Specify whether each entry is [Official News] or [Rumor/Leak].
    3. Write a precise 2-line Persian summary for each selected article.
    4. Provide the output strictly in the following format:
    
    📌 [Type: Official News / Rumor]
    Title: [Persian Translated Title]
    Link: [Original Link]
    Summary: [2-line Persian Summary]
    -----------------------------------
    """

    chat_completion = groq_client.chat.completions.create(
        messages=[
            {"role": "system", "content": "You are an expert gaming editor filtering duplicates and providing high-quality summaries."},
            {"role": "user", "content": prompt}
        ],
        model="llama-3.3-70b-versatile",
    )

    return chat_completion.choices[0].message.content

# --- TELEGRAM COMMAND HANDLER ---
async def get_news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔎 Fetching and analyzing news from over 17 sources...")

    today_news = fetch_today_news()

    if not today_news:
        await update.message.reply_text("Everything is up to date! No new gaming news or rumors found for today.")
        return

    processed_result = process_news_with_groq(today_news)

    for item in today_news:
        mark_link_as_sent(item['link'])

    if len(processed_result) > 4000:
        for i in range(0, len(processed_result), 4000):
            await update.message.reply_text(processed_result[i:i+4000], disable_web_page_preview=True)
    else:
        await update.message.reply_text(processed_result, disable_web_page_preview=True)

# --- BOT INITIALIZATION ---
if __name__ == '__main__':
    init_db()
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("news", get_news_command))
    
    print("Bot initialized successfully. Running...")
    app.run_polling()