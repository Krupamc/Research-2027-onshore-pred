# use nws forecasts data with reg data
import requests
import os
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv(), override=False)

headers = {"User-Agent": "Research_Project (fixmytechnj@gmail.com)", "token": os.getenv("token", "")}
base_url = os.getenv("base_url", "")
def scrape():
    r = requests.get(f"{base_url}locationcategories", headers=headers) #datasets/NORMAL_HLY
    r.raise_for_status()

    print(r.json())

scrape()