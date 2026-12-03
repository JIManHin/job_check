# main.py
from crawler.base_spider import BaseSpider
from crawler.spiders.job51 import Job51Spider
from crawler.spiders.boss import BossSpider
from crawler.spiders.zhaopin import ZhaopinSpider
from crawler.spiders.liepin import LiepinSpider
from crawler.storage import process_data
from crawler.config import OUTPUT_PATH, KEYWORDS, CITIES

def main():
    job51_spider = Job51Spider()
    job51_data = job51_spider.run()
    job51_spider.close()

    boss_spider = BossSpider()
    boss_data = boss_spider.run()

    zhaopin_spider = ZhaopinSpider()
    zhaopin_data = zhaopin_spider.run()

    liepin_spider = LiepinSpider()
    liepin_data = liepin_spider.run()

    all_data = job51_data + boss_data + zhaopin_data + liepin_data
    process_data(all_data, OUTPUT_PATH)

if __name__ == "__main__":
    main()
