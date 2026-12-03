from schemas import Job
import json
from pathlib import Path
from datetime import datetime

def test_job_data():
    # 读取最近一次爬取的数据文件
    today = datetime.now().strftime('%Y%m%d')
    file_path = Path('data/jobs_raw') / f'jobs_{today}.json'
    
    if not file_path.exists():
        print("No recent data found. Please run the crawler first.")
        return
    
    with open(file_path, 'r', encoding='utf-8') as f:
        jobs = json.load(f)
    
    for job in jobs:
        try:
            job_model = Job(**job)
            print(f"Valid job: {job_model}")
        except Exception as e:
            print(f"Invalid job: {job}\nError: {e}")

def main():
    test_job_data()

if __name__ == "__main__":
    main()