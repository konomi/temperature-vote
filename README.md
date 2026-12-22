# Classroom Temperature

A Streamlit app where students can submit an anonymous five-point classroom temperature rating and their seat in a 4×4 grid. It shows the 5-minute average and standard deviation over the last 90 minutes, plus a seat-by-seat average heatmap for the last 30 minutes.

## Run the app

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

To access the app from devices in the classroom, connect them to the same network as the computer running Streamlit. If needed, enable LAN access with `streamlit run app.py --server.address 0.0.0.0`.

Responses are stored in SQLite in `classroom_temperature.db` alongside the app. Ratings range from Very cold (-2) to Very warm (2). Older responses are retained, but responses without a recorded seat are excluded from the seat heatmap. Charts update when the page is reloaded.
