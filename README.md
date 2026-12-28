# Wind-Informed Water-Quality Drone Research

## Use of Predicted Onshore Winds to Increase Autonomous Water Quality Drone Battery Efficiency in Barnegat Bay

A research project by Krupam Patel. I am working on predicting onshore winds and using those predictions to help a future water-quality drone make operating decisions.

I am not at the battery-testing part yet. The current release connects historical weather data, next-hour wind forecasts, and an experimental ranking of travel headings.
Use of Predicted Onshore Winds to Increase Autonomous Water Quality Drone Battery Efficiency in Barnegat Bay

## What are I yapping about?
There are three main parts:

- `MBB`: the buoy and shore receiver.
- `ML`: Machine Learning Models to predict wind speeds using mathematical approaches, probabilistic (check this one our), and a model ensemble to be the most accurate 
- `website`: the FastAPI backend and website.

## Idea?
- MBB gets water data.
- Gets sent to website backend
- Backend uses ML to predict winds
- Displayed
- Uses this to predict which direction is most energy efficient

# ML:
You can run these models by running the python files in the `ml` folder and their subfolder or by running the exe in the latest release. Currently probabilistic and the model suite is available. They currently predict the temperature (F), wind speed (ms), and atmospheric pressure. This will expand in the future. There is a requrements.txt in the the probabilistic directory that works for both programs.

I used Sk-learn and Tensorflow mainly in Python for this part.

## Probabilistic:
Uses a Quantile LSTM with 24 hour windows with a pinball loss (i still dont know how it works but it does) to predict a range of values for each hour. Ex. 5% chance temperature is below X and 95% its below 95%.
## Model Suite:
Uses a bunch of different models on all the variables. Right now, it just uses/trains all of the models, but I am going to have a txt saved with the most accurate models and use those later. Uses both Sklearn and rnn models:
### Sklearn:
- Linear Regression
- Ridge
- Random Forest
- Hist Random Boosting
### RNN:
- LSTM (Long Short-term Memory)
- GRU (Gated Recurrent Unit)
<img width="318" height="351" alt="Screenshot from 2026-12-26 19-49-16" src="https://github.com/user-attachments/assets/c3617399-c0f3-4e6d-99b1-24facfa30820" />
<img width="547" height="321" alt="Screenshot from 2026-12-27 13-31-50" src="https://github.com/user-attachments/assets/13f054fb-fb18-41e2-a6ad-12577a4ea41c" />
<img width="758" height="457" alt="Screenshot from 2026-12-27 13-32-18" src="https://github.com/user-attachments/assets/acec178b-428e-45f4-bd7b-e4f854d2d0bc" />
<img width="441" height="361" alt="Screenshot from 2026-12-27 13-32-36" src="https://github.com/user-attachments/assets/02770eeb-0d27-4a80-8525-ec8c7c9c4cc2" />
<img width="415" height="322" alt="Screenshot from 2026-12-27 13-32-48" src="https://github.com/user-attachments/assets/8e2175c7-9b81-4ec9-9926-43b0e3da2c27" />
<img width="593" height="95" alt="Screenshot from 2026-12-27 17-33-30" src="https://github.com/user-attachments/assets/36948abd-ec3a-4293-8ad5-18d7d191a486" />


---

### Data:
- Collected Weather data from three different Weather underground Station (KNJOCEAN178, KNJSEASI44, KNJTOMSR270) from 12/20/26 to as far back as 2022 using my [scraper](https://github.com/Krupamc/weather_underground_datascraper)
- Converted to UTC and sampled to hourly means.
- Wind Speed and directing were combined into east-west (u) and north-south componetns (v) like in other research paper.
- NWS data from the Iowa Environmental Mesonet archive (https://mesonet.agron.iastate.edu/mos/fe.phtml) was used for comparsion for accuracy.
  - Used data from GFS (Global Forecasting System) and NBS (National Blend of Models short) t o compare

### Model:
- Two layer LSTM with 24 hrs of 11 features (temperature, dewpoint, humidity, pressure, wind speed, wind components, and hour-of-day and day-of-year cycles). It predicted seven quantiles (5th to 95th percentile) of temperature, wind speed, and pressure for the next hour. 70% Train, 15 validate, and 15 test.
<img width="1015" height="785" alt="Screenshot 2026-12-20 232726" src="https://github.com/user-attachments/assets/dd00a2ef-e24a-46ee-85f0-8f55b9017d5f" />
<img width="800" height="242" alt="Screenshot 2026-12-20 232736" src="https://github.com/user-attachments/assets/62245713-d509-4a26-8ad0-4c7d0a0c02e9" />

### Evaluation:
- Used MAE for all models and scored with a CRPS

### How to run
- Clone repo
- Create a python virtual enviroment 
- Install from the requirement.txt in `ml/percent` (`pip install -r requirements.txt`)
- Run the file from root (`Research-2027`) for it to work.

## Curent Status?
this is a protoype website that i have shunned off the face of the earth. I do not even remember what it does.


## Installation:
- Download/Clone the repository (if in Linux "git clone https://github.com/Krupamc/Research-2027-onshore-pred") 

### Docker (linux)
- Make sure docker is installed (this is not a docker guide. Check out their [https://docs.docker.com/engine/install/](docs)). - Open folder
  - Edit the .env file for what port you want the website run on. Edit the "FASTAPI_PORT" value (default is 8001)
<img width="1105" height="135" alt="image" src="https://github.com/user-attachments/assets/c9f94908-0da2-4b80-ad19-374937d18eaa" />

-Run docker compose up -d (-d flag is for detached mode or running in background. To watch for any errors, run without flag) 
  - If it does not work, try running it with "sudo in front of it.
  - To turn off, run docker compose down (-v flag will delete all of the containers fully. Does not delete the repo folder) 
<img width="1458" height="240" alt="image" src="https://github.com/user-attachments/assets/31c2365b-c8d9-421e-b2ab-635f9f4e94f9" />
- Navigate to your browser and then to http://127.0.0.1:8001 (or change the port or the numbers after the colon)
- TADA you are now running the website. (I would question why you would want to run a website of me, but you do you ig).

### Python (Windows/Mac):
- Make sure python is installed (this is not a python guide. Check out their [https://www.python.org/downloads/](docs)). - Open folder
- Unzip the folder.
- Open `CMD` on windows (type CMD) or open terminal in Mac.
- Do the command `cd` (change directory also known as a folder`) and move to where the unzipped folder is.
- Make a virtual environment `python -m venv env`
  - You can replace python with `python3` if it doesn't work. You can also change the name of the environment by replacing `env`
- Now we must activate the virtual environment. Run: `<env_name>\Scripts\activate.bat` (Make sure you use \'s and not /)
  - `source .venv/bin/activate` for mac
- Run: pip install -r requirements.txt to install from the list in requirements.txt.
- cd into the `app` folder
- Run  `uvicorn main:app --reload --port 8001` (can also change the port)
- Navigate to your browser and then to http://127.0.0.1:8001 (or change the port or the numbers after the colon)
- TADA you are now running the website. (I would question why you would want to run a website of me, but you do you ig).

# pyinstaller command so i dont forget
pyinstaller---clean --noconfirm --onefile --add-data "merged-hour.parquet;." --distpath . --workpath exe\build suite.py
