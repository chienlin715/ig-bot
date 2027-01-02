import os
import re
import time
import html
import requests

# ====== 設定區 ======
HASHTAGS = "#傳說對決 #傳說對決帳號 #傳說帳號 #傳說交易 #遊戲帳號 #帳號買賣 #AOV"
WP_URLS = [
    "https://xsjstore.com",
    # "https://你的第二個網站.com",
]
MAX_POSTS_PER_RUN = 5   # 每次執行最多連發幾篇（建議 5～10，避免觸及 IG 頻率限制）
DELAY_BETWEEN_POSTS =60 # 每發完一篇休息幾秒再發下一篇
# ====================

IG_USER_ID = os.environ["IG_USER_ID"]
ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
POSTED_FILE = "posted.txt"

posted = set()
if os.path.exists(POSTED_FILE):
    with open(POSTED_FILE, "r", encoding="utf-8") as f:
        posted = set(line.strip() for line in f if line.strip())

headers = {"User-Agent": "Mozilla/5.0"}
media_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media"
publish_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish"

# 收集所有網站尚未發布的商品
queue = []
for site_url in WP_URLS:
    site_url = site_url.rstrip("/")
    page = 1
    while True:
        api_url = f"{site_url}/wp-json/wc/store/v1/products?per_page=100&page={page}"
        try:
            products = requests.get(api_url, headers=headers, timeout=15).json()
        except Exception as e:
            print(f"讀取網站 {site_url} 第 {page} 頁失敗，跳過。錯誤: {e}")
            break

        if not isinstance(products, list) or not products:
            break

        for p in products:
            key = f"{site_url}|{p['id']}"
            if key not in posted and str(p["id"]) not in posted:
                queue.append((site_url, key, p))

        if len(products) < 100:
            break
        page += 1

# 反轉成由舊到新發
queue.reverse()

if not queue:
    print("所有網站的商品都已經發過了！")
    exit(0)

print(f"目前共有 {len(queue)} 篇尚未發布，本次預計發布最多 {MAX_POSTS_PER_RUN} 篇。")

published_count = 0
for site_url, target_key, target in queue:
    if published_count >= MAX_POSTS_PER_RUN:
        break

    name = html.unescape(target.get("name", ""))
    link = target.get("permalink", "")

    prices = target.get("prices", {})
    raw_price = prices.get("price", "")
    minor_unit = prices.get("currency_minor_unit", 0)
    prefix = prices.get("currency_prefix", "NT$")
    if raw_price and str(raw_price).isdigit():
        price_val = int(raw_price) / (10 ** minor_unit)
        price_str = f"{prefix}{int(price_val):,}" if minor_unit == 0 else f"{prefix}{price_val:,.2f}"
    else:
        price_str = ""

    raw_desc = target.get("description") or target.get("short_description") or ""
    clean_desc = re.sub(r"<br\s*/?>", "\n", raw_desc)
    clean_desc = re.sub(r"</p>", "\n\n", clean_desc)
    clean_desc = re.sub(r"<[^>]+>", "", clean_desc)
    clean_desc = html.unescape(clean_desc).strip()

    caption_parts = [name]
    if price_str:
        caption_parts.append(f"價格：{price_str}")
    if clean_desc:
        caption_parts.append(clean_desc)

    # 把 Hashtag 接在最下面，並確保總字數不超過 IG 上限 2200 字
    if HASHTAGS:
        max_body_len = 2200 - len(HASHTAGS) - 2
        body = "\n\n".join(caption_parts)[:max_body_len]
        caption = f"{body}\n\n{HASHTAGS}"
    else:
        caption = "\n\n".join(caption_parts)[:2200]

    img_urls = []
    for img in target.get("images", []):
        src = img.get("src", "")
        if src and src not in img_urls:
            if src.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png")):
                img_urls.append(src)
    img_urls = img_urls[:10]

    if not img_urls:
        print(f"跳過 {target_key}（{name}）：找不到可用的 JPG/PNG 圖片")
        continue

    try:
        if len(img_urls) == 1:
            res = requests.post(media_url, data={
                "image_url": img_urls[0],
                "caption": caption,
                "access_token": ACCESS_TOKEN
            }).json()
            if "id" not in res:
                raise Exception(f"建立單圖容器失敗: {res}")
            creation_id = res["id"]
            time.sleep(5)
        else:
            child_ids = []
            for img_url in img_urls:
                c_res = requests.post(media_url, data={
                    "image_url": img_url,
                    "is_carousel_item": "true",
                    "access_token": ACCESS_TOKEN
                }).json()
                if "id" not in c_res:
                    raise Exception(f"建立輪播子圖失敗 ({img_url}): {c_res}")
                child_ids.append(c_res["id"])
                time.sleep(2)

            carousel_res = requests.post(media_url, data={
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": caption,
                "access_token": ACCESS_TOKEN
            }).json()
            if "id" not in carousel_res:
                raise Exception(f"建立輪播主容器失敗: {carousel_res}")
            creation_id = carousel_res["id"]
            time.sleep(5)

        pub_res = requests.post(publish_url, data={
            "creation_id": creation_id,
            "access_token": ACCESS_TOKEN
        }).json()
        if "id" not in pub_res:
            raise Exception(f"發布失敗: {pub_res}")

        published_count += 1
        print(f"[{published_count}/{MAX_POSTS_PER_RUN}] 成功發布 {site_url}：{name}（{len(img_urls)} 張），貼文 ID: {pub_res['id']}")

        # 每成功一篇就立刻寫入 posted.txt，就算中途某篇失敗也不會重複發
        with open(POSTED_FILE, "a", encoding="utf-8") as f:
            f.write(target_key + "\n")
        posted.add(target_key)

        if published_count < MAX_POSTS_PER_RUN:
            time.sleep(DELAY_BETWEEN_POSTS)

    except Exception as e:
        print(f"發布 {target_key}（{name}）失敗。錯誤: {e}")
        # 只要遇到 Meta API 封鎖或 5258005，立刻中斷整個迴圈不再硬撞
        if "API access blocked" in str(e) or "5258005" in str(e):
            print("偵測到 Meta API 封鎖，提前終止本次執行。")
            break

print(f"本次執行完畢，共成功發布 {published_count} 篇。")
