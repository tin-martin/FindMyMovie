import httpx
from datetime import datetime, timezone, timedelta
from pathlib import Path

import gzip
import json

import os
from dotenv import load_dotenv

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

export_date = datetime.now(timezone.utc).date() - timedelta(days=1)
filename = f"movie_ids_{export_date:%m_%d_%Y}.json.gz"
url = f"https://files.tmdb.org/p/exports/{filename}"

raw_folder = Path("data/raw")
raw_folder.mkdir(parents=True, exist_ok=True)
file_path = raw_folder / filename

if file_path.exists():
    print(f"{file_path} already exists!")
else:
    response = httpx.get(url, timeout=60)
    
    response.raise_for_status()
    file_path.write_bytes(response.content)
    print(f"Downloaded {file_path} !")


load_dotenv()
BASE_URL = "https://api.themoviedb.org/3"
headers = {
    "Authorization": f"Bearer {os.environ['TMDB_ACCESS_TOKEN']}"
}

params = {
    "append_to_response": ",".join([
        "alternative_titles",
        "credits",
        "external_ids",
        "keywords",
        "lists",
        "recommendations",
        "release_dates",
        "reviews",
        "translations",
        "watch/providers"
    ])
}

tmdb_folder = raw_folder / "tmdb" 
tmdb_folder.mkdir(parents=True, exist_ok=True)

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(min=1, max=10),
    retry=retry_if_exception_type(httpx.HTTPError),
    reraise=True
)
def fetch_movie(client, movie_id):
    response = client.get(f"/movie/{movie_id}")
    if response.status_code != 404:
        response.raise_for_status()
    return response
    
with httpx.Client(
    base_url=BASE_URL,
    headers=headers,
    params=params,
    timeout=30
) as client, gzip.open(file_path, "rt", encoding="utf-8") as file:
    
    for line in file:
        movie = json.loads(line)
        movie_id = movie["id"]

        output_path = tmdb_folder / f"{movie_id}.json"

        if not output_path.is_file():
            response = fetch_movie(client, movie_id)
            if response.status_code == 404:
                with (raw_folder / "tmdb_missing_movies.txt").open("a") as f:
                    f.write(f"{movie_id}\n")
                continue

            movie_details = response.json()

            temp_path = output_path.with_suffix(".tmp")
            with temp_path.open("w", encoding="utf-8") as output_file:
                json.dump(movie_details, output_file, ensure_ascii=False)

            temp_path.replace(output_path)

            print(f"Saved {movie_id}")