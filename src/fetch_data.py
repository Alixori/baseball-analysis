from pybaseball import statcast
import pandas as pd 

print("Fetching data...")
data = statcast(start_dt='2024-03-20', end_dt='2024-11-01')

data.to_csv('data/data.csv', index=False)
print("Done, rows saved: ", len(data))