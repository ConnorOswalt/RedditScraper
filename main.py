import requests
from bs4 import BeautifulSoup
import json
import os
import time
import random
from datetime import datetime

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
}

def download_image(img_url, filepath):
    try:
        r = requests.get(img_url, headers=headers, timeout=12)
        if r.status_code == 200:
            with open(filepath, 'wb') as f:
                f.write(r.content)
            return True
    except:
        pass
    return False

def parse_comment_tree(children):
    """Recursively extract ALL comments and replies"""
    comments = []
    for child in children:
        if child.get('kind') == 't1':
            d = child['data']
            comment = {
                'author': d.get('author'),
                'body': d.get('body'),
                'score': d.get('score'),          # likes on this comment
                'created_utc': d.get('created_utc'),
                'replies': parse_comment_tree(d.get('replies', {}).get('children', [])) 
                           if isinstance(d.get('replies'), dict) else []
            }
            comments.append(comment)
    return comments

def scrape_post(permalink):
    """Fetch full post + all comments via old.reddit .json"""
    json_url = f"https://old.reddit.com{permalink}.json" if permalink.startswith('/') else permalink.rstrip('/') + ".json"
    try:
        resp = requests.get(json_url, headers=headers, timeout=15)
        if resp.status_code != 200:
            print(f"   → Post .json blocked ({resp.status_code})")
            return None
        post_json, comments_json = resp.json()

        post = post_json['data']['children'][0]['data']

        # === IMAGES (single + galleries) ===
        images = []
        if post.get('is_gallery') and 'media_metadata' in post:
            for item in post.get('gallery_data', {}).get('items', []):
                mid = item['media_id']
                if mid in post['media_metadata']:
                    url = post['media_metadata'][mid].get('s', {}).get('u', '')
                    if url:
                        images.append(url.replace('&amp;', '&'))
        elif post.get('url') and any(post['url'].lower().endswith(ext) for ext in ('.jpg','.jpeg','.png','.gif','.webp')):
            images.append(post['url'])

        post_data = {
            'id': post.get('id'),
            'title': post.get('title'),
            'score': post.get('score'),           # post likes/upvotes
            'flair': post.get('link_flair_text'),
            'author': post.get('author'),
            'created_utc': post.get('created_utc'),
            'url': post.get('url'),
            'images': images,
            'comments': parse_comment_tree(comments_json['data']['children'])
        }
        return post_data
    except Exception as e:
        print(f"   Error fetching post: {e}")
        return None

# ================== CONFIG ==================
subreddit = "NameMyDog"          # ← CHANGE THIS
sort_type = "top"           # new, hot, top, controversial, rising
max_pages = 5               # Start with 2–3, increase slowly!

base_url = f"https://old.reddit.com/r/{subreddit}/{sort_type}/"
output_base = f"old_reddit_scrape_{subreddit}_{sort_type}"

os.makedirs(output_base, exist_ok=True)

url = base_url
page = 1
total_posts = 0

print(f"🚀 Starting old.reddit scrape of r/{subreddit}/{sort_type}")

while url and page <= max_pages:
    print(f"\n📄 Scraping page {page} → {url}")
    resp = requests.get(url, headers=headers)
    if resp.status_code != 200:
        print(f"Blocked on listing page ({resp.status_code})")
        break

    soup = BeautifulSoup(resp.text, 'html.parser')

    for thing in soup.select('div.thing'):
        permalink = thing.get('data-permalink')
        if not permalink:
            continue

        title_tag = thing.select_one('p.title a')
        title = title_tag.get_text(strip=True) if title_tag else "Untitled"

        print(f"  → Processing: {title[:70]}...")

        post_data = scrape_post(permalink)
        if not post_data:
            continue
                
        # Create per-post folder
        post_folder = os.path.join(output_base, post_data['id'])
        os.makedirs(post_folder, exist_ok=True)

        # Download images
        for idx, img_url in enumerate(post_data['images'][:10]):   # max 10 per post
            ext = img_url.split('.')[-1].split('?')[0][:4] or 'jpg'
            filepath = os.path.join(post_folder, f"image_{idx+1}.{ext}")
            if download_image(img_url, filepath):
                print(f"     ✅ Saved image {idx+1}")

        # Save full data
        with open(os.path.join(post_folder, "data.json"), "w", encoding="utf-8") as f:
            json.dump(post_data, f, indent=2, ensure_ascii=False)

        total_posts += 1

        time.sleep(random.uniform(2.5, 5.5))   # polite delay

    # Next page
    next_btn = soup.select_one('span.next-button a')
    url = next_btn['href'] if next_btn else None
    page += 1

print(f"\n✅ Done! Scraped {total_posts} posts with images + full comments + scores + flairs.")
print(f"📁 Everything saved in: {output_base}")