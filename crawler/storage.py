# storage.py
import json
import hashlib
from datetime import datetime, timedelta
import pandas as pd

def load_data(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = []
    return data

def save_data(file_path, data):
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def deduplicate(data):
    seen = set()
    unique_data = []
    for item in data:
        job_id = hashlib.md5((item['company_name'] + item['job_name'] + item['work_city']).encode()).hexdigest()
        if job_id not in seen:
            seen.add(job_id)
            unique_data.append(item)
    return unique_data

def calculate_weights(data):
    now = datetime.now()
    for item in data:
        created_at = datetime.fromisoformat(item['created_at'])
        days_diff = (now - created_at).days
        weight = 1.0 if days_diff < 180 else 1.0 * (1 - days_diff / 180)
        item['weight'] = weight
    return data

def clean_expired_data(data):
    one_year_ago = datetime.now() - timedelta(days=365)
    return [item for item in data if datetime.fromisoformat(item['created_at']) >= one_year_ago]

def process_data(new_data, file_path):
    existing_data = load_data(file_path)
    all_data = existing_data + new_data
    unique_data = deduplicate(all_data)
    weighted_data = calculate_weights(unique_data)
    cleaned_data = clean_expired_data(weighted_data)
    save_data(file_path, cleaned_data)
