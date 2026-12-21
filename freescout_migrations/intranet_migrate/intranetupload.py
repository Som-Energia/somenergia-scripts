from typing import Dict
import codecs
import json
import mysql.connector
import os
import re
from datetime import datetime


MAILBOX_MAP: Dict[str, int] = {
    "intranet-gestio-de-contractes": 42,
    "intranet-reclamacions": 43,
    "intranet-de-tot-let": 21,
}

DB_CONF = {
    "host": "<freescout_host>",
    "port": 3307,
    "database": "freescout",
    "username": "freescout",
    "password": "<freescout_db_password>",
}

articles_to_review = []


def upload():
    cnx = mysql.connector.connect(
        host=DB_CONF["host"],
        port=DB_CONF["port"],
        database=DB_CONF["database"],
        user=DB_CONF["username"],
        password=DB_CONF["password"],
    )
    cursor = cnx.cursor()

    with codecs.open("articles/collections.json", "r", "utf-8") as f:
        all_collections = json.load(f)
    with codecs.open("articles/categories.json", "r", "utf-8") as f:
        all_categories = json.load(f)

    for slug, mailbox_id in MAILBOX_MAP.items():
        collection = [col for col in all_collections.values() if col["slug"] == slug][0]
        collection["fs_mailbox_id"] = mailbox_id
        categories = {
            cat["slug"]: cat
            for cat in all_categories.values()
            if cat["collectionId"] == collection["id"]
        }
        create_categories(cursor, collection, categories)
        create_articles(cursor, collection, categories)

    cnx.commit()
    cursor.close()
    cnx.close()


def create_categories(cursor, collection: Dict[str, Dict], categories: Dict[str, Dict]):
    # Clear old data:
    cursor.execute(
        "DELETE FROM kb_article_kb_category where kb_category_id in "
        "(SELECT id FROM kb_categories where mailbox_id = %s)",
        (collection["fs_mailbox_id"],),
    )
    cursor.execute(
        "DELETE FROM kb_categories where mailbox_id = %s",
        (collection["fs_mailbox_id"],),
    )

    for slug, category in categories.items():
        if slug == "uncategorized":
            continue

        cursor.execute(
            "INSERT INTO kb_categories (mailbox_id, name, description) VALUES (%s, %s, %s)",
            (
                collection["fs_mailbox_id"],
                '{"v":"' + category["name"] + '","l":""}',
                '{"v":null,"l":""}',
            ),
        )
        categories[slug]["fs_category_id"] = cursor.lastrowid


def create_articles(cursor, collection: Dict[str, Dict], categories: Dict[str, Dict]):
    # Clear old data:
    cursor.execute(
        "DELETE FROM kb_articles where mailbox_id = %s",
        (collection["fs_mailbox_id"],),
    )

    articles_path = f"articles/{collection['slug']}"
    for root, _, files in os.walk(articles_path):
        for file in files:
            with codecs.open(os.path.join(root, file), "r", "utf-8") as f:
                article = json.load(f)

            title = article["metadata"]["name"]
            title = title.replace('"', '\\"')

            body = article["body"]
            body = (
                body.replace("<p>", "<div>")
                .replace("<p ", "<div ")
                .replace("</p>", "</div>")
                .replace("</", "<\\/")
                .replace("\t", "")
                .replace("\n", "\\r\\n")
                .replace('"', '\\"')
            )

            body = re.sub(
                r"https:\/\/s3\.amazonaws\.com\/helpscout\.net\/docs\/assets\/[\w-]+\/[\w-]+\/[\w-]+\/([^\\]+\.(png|pdf|DOC|gif|xls|xlsx|jpg))",
                r"https://freescout.somenergia.coop/storage/migratedhs/\1",
                body,
                count=0,
                flags=re.MULTILINE,
            )

            if "helpscout" in body:
                articles_to_review.append(article)

            cursor.execute(
                "INSERT INTO kb_articles "
                "(mailbox_id, title, text, slug, created_at, updated_at, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, 2)",
                (
                    collection["fs_mailbox_id"],
                    '{"v":"' + title + '","l":""}',
                    '{"v":"' + body + '","l":""}',
                    '{"v":"' + article["metadata"]["slug"] + '","l":""}',
                    datetime.now(),
                    datetime.now(),
                ),
            )
            article_id = cursor.lastrowid

            for category in article["metadata"]["categories"]:
                if category == "uncategorized":
                    continue
                cursor.execute(
                    "INSERT INTO kb_article_kb_category (kb_article_id, kb_category_id) "
                    "VALUES (%s, %s)",
                    (
                        article_id,
                        categories[category]["fs_category_id"],
                    ),
                )


if __name__ == "__main__":
    upload()
    for article in articles_to_review:
        print(f"{article['metadata']['collection']} - {article['metadata']['name']}")
