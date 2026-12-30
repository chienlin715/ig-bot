import os
import re
import time
import html
import requests

# ====== 網站網址 ======
WP_URL = "https://xsjstore.com"
# =====================

IG_USER_ID = os.environ["IG_USER_ID"]
ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
POSTED_FILE = "posted.txt"

# 讀取已發布過的商品 ID
posted = set()
if os.path.exists(POSTED_FILE):
    with open(POSTED_FILE, "r", encoding="utf-8") as f:
        posted = set(line.strip() for line in f if line.strip())

# 呼叫 WooCommerce Store API（免金鑰）抓取最新 20 個商品
api_url = f"{WP_URL}/wp-json/wc/store/v1/products?per_page=20"
headers = {"User-Agent": "Mozilla/5.0"}
products = requests.get(api_url, headers=headers, timeout=15).json()

if not isinstance(products, list):
    raise Exception(f"無法讀取 WooCommerce 商品，請確認 Store API 是否開啟: {products}")

# 挑出一個還沒發過的商品（由舊到新發）
target = None
for p in reversed(products):
    if str(p["id"]) not in posted:
        target = p
        break

if not target:
    print("WooCommerce 上的商品都已經發過了！")
    exit(0)

product_id = str(target["id"])
name = html.unescape(target.get("name", ""))
link = target.get("permalink", "")

# 取得價格
prices = target.get("prices", {})
raw_price = prices.get("price", "")
minor_unit = prices.get("currency_minor_unit", 0)
prefix = prices.get("currency_prefix", "NT$")
if raw_price and str(raw_price).isdigit():
    price_val = int(raw_price) / (10 ** minor_unit)
    price_str = f"{prefix}{int(price_val):,}" if minor_unit == 0 else f"{prefix}{price_val:,.2f}"
else:
    price_str = ""

# 清理商品描述
raw_desc = target.get("description") or target.get("short_description") or ""
clean_desc = re.sub(r"<br\s*/?>", "\n", raw_desc)
clean_desc = re.sub(r"</p>", "\n\n", clean_desc)
clean_desc = re.sub(r"<[^>]+>", "", clean_desc)
clean_desc = html.unescape(clean_desc).strip()

# 組合 IG 文案
caption_parts = [name]
if price_str:
    caption_parts.append(f"價格：{price_str}")
if clean_desc:
    caption_parts.append(clean_desc)
if link:
    caption_parts.append(f"商品連結：{link}")

caption = "\n\n".join(caption_parts)[:2200]

# 抓取商品所有圖片（主圖 + 相簿），IG 輪播上限 10 張
img_urls = []
for img in target.get("images", []):
    src = img.get("src", "")
    if src and src not in img_urls:
        if src.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png")):
            img_urls.append(src)

img_urls = img_urls[:10]

if not img_urls:
    raise Exception(f"商品 ID {product_id}（{name}）找不到可用的 JPG/PNG 圖片！")

media_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media"
publish_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish"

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

print(f"成功發布商品 ID {product_id}：{name}（共 {len(img_urls)} 張），貼文 ID: {pub_res['id']}")

# 記錄已發布的商品 ID
with open(POSTED_FILE, "a", encoding="utf-8") as f:
    f.write(product_id + "\n")
