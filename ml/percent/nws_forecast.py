# use nws forecasts data with reg data
import requests
import os, csv
from dotenv import load_dotenv, find_dotenv
from pathlib import Path

load_dotenv(find_dotenv(), override=False)

headers = {"User-Agent": "Research_Project (fixmytechnj@gmail.com)", "token": os.getenv("token", "")}
base_url_ncei = os.getenv("base_url_ncei", "")



def make_csv(model: str):
    data_dir = Path("ml/percent/nws_data")

    data_dir.mkdir(parents=True, exist_ok=True)

    return data_dir / f"{model.strip()}_scraped_data.csv"

def save(data, path: Path):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(data)

    
def scrape_ncei():
    r = requests.get(f"{base_url_ncei}data?dataset=NORMAL_HLY&locationid=ZIP:08740&startdate=2025-01-01&enddate=2026-12-20&limit=1000", headers=headers) #datasets/NORMAL_HLY
    r.raise_for_status()

    print(r.json())

def scrape_mos():
    r = requests.get("https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py?station=KMJX&model=NBS&year1=2020&month1=1&day1=1&hour1=0&year2=2026&month2=12&day2=20&hour2=0")
    r.raise_for_status()

    r2 = requests.get("https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py?station=KMJX&model=GFS&year1=2020&month1=1&day1=1&hour1=0&year2=2026&month2=12&day2=20&hour2=0")
    r2.raise_for_status

    # split lines for csv
    lines = r.text.splitlines()
    reader = csv.reader(lines)
    save(reader, make_csv("NBS"))

    lines = r2.text.splitlines()
    reader = csv.reader(lines)
    save(reader, make_csv("GFS"))


scrape_mos()