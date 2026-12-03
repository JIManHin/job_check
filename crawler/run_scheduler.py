# run_scheduler.py
from apscheduler.schedulers.blocking import BlockingScheduler
from crawler.__main__ import main  # 更新导入路径

def scheduled_job():
    main()

if __name__ == "__main__":
    scheduler = BlockingScheduler()
    scheduler.add_job(scheduled_job, 'cron', day=1, hour=8, minute=0)
    scheduler.start()
