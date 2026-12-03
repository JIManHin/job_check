# spiders/job51.py
import json
import hashlib
from datetime import datetime
from ..base_spider import BaseSpider
from ..config import KEYWORDS, CITIES

class Job51Spider(BaseSpider):
    def __init__(self):
        super().__init__()
        self.data = []

    def parse_json(self, response):
        try:
            data = response.json()
            for item in data.get("engine_jds", []):
                job_name = item.get("jobName")
                company_name = item.get("companyName")
                provide_salary = item.get("provideSalaryItem")
                work_city = item.get("workCity")
                job_desc = item.get("jobDesc")
                job_require = item.get("jobRequire")
                created_at = datetime.now().isoformat()

                job_id = hashlib.md5((company_name + job_name + work_city).encode()).hexdigest()
                self.data.append({
                    "job_id": job_id,
                    "job_name": job_name,
                    "company_name": company_name,
                    "provide_salary": provide_salary,
                    "work_city": work_city,
                    "job_desc": job_desc,
                    "job_require": job_require,
                    "created_at": created_at
                })
        except Exception as e:
            print(f"Error parsing JSON: {e}")

    def run(self):
        for keyword in KEYWORDS:
            for city in CITIES:
                url = f"https://we.51job.com/pc/search?keyword={keyword}&city={city}"
                self.page.goto(url)
                self.random_sleep(3, 8)

                # 监听包含 api/job/search-pc 的请求
                self.page.on("response", lambda response: self.parse_json(response) if "api/job/search-pc" in response.url else None)

                # 循环点击“下一页”按钮，最多爬取 5 页
                for _ in range(5):
                    self.page.click('a[data-action="next"]')
                    self.random_sleep(3, 8)

if __name__ == "__main__":
    spider = Job51Spider()
    spider.run()
    spider.close()
