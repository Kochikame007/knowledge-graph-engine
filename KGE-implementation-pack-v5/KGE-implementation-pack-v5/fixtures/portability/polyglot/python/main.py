from fastapi import FastAPI
app = FastAPI()
@app.get("/accounts")
def accounts():
    return []
