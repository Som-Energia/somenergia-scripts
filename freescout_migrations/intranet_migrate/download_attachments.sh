#!/bin/bash

mkdir -p attachments

grep -rhoP 'https://s3\.amazonaws\.com/[^"]+' articles/ | while read -r url; do
    echo "Downloading $url..."
    filename=$(basename "$url")
    # check if file already exists
    if [ -f "attachments/$filename" ]; then
        if cmp -s "attachments/$filename" <(wget -qO- "$url"); then
            echo "--> file already exists and is the same, skipping..."
            continue
        else
            echo "--> file already exists but its different! Saving a copy :O"
            filename=$(date +%s)_$filename
        fi
    fi
    wget -q "$url" -O "attachments/$filename"
done

echo "Download completed"
