import os
import time
import requests

GITHUB_USER = "chienlin715"
REPO_NAME = "ig-bot"
BRANCH = "main"

IG_USER_ID = os.environ["IG_USER_ID"]
ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]

IMAGE_DIR = "images"
POSTED_FILE = "posted.txt"
CAPTION_FILE = "caption.txt"

posted = set()
if os.path.exists(POSTED_FILE):
    with open(POSTED_FILE, "r", encoding="utf-8") as f:
        posted = set(line.strip() for line in f if line.strip())

all_images = sorted([
    f for f in os.listdir(IMAGE_DIR)
    if f.lower().endswith((".jpg", ".jpeg", ".png"))
])
pending = [f for f in all_images if f not in posted]

if not pending:
    print("所有圖片都已發布完畢！")
    exit(0)

target_img = pending[0]
image_url = f"https://raw.githubusercontent.com/{GITHUB_USER}/{REPO_NAME}/{BRANCH}/{IMAGE_DIR}/{target_img}"

with open(CAPTION_FILE, "r", encoding="utf-8") as f:
    caption = f.read().strip()

create_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media"
res = requests.post(create_url, data={
    "image_url": image_url,
    "caption": caption,
    "access_token": ACCESS_TOKEN
}).json()

if "id" not in res:
    raise Exception(f"建立媒體失敗: {res}")

creation_id = res["id"]
time.sleep(5)

publish_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish"
pub_res = requests.post(publish_url, data={
    "creation_id": creation_id,
    "access_token": ACCESS_TOKEN
}).json()

if "id" not in pub_res:
    raise Exception(f"發布失敗: {pub_res}")

print(f"成功發布 {target_img}，貼文 ID: {pub_res['id']}")

with open(POSTED_FILE, "a", encoding="utf-8") as f:
    f.write(target_img + "\n")
