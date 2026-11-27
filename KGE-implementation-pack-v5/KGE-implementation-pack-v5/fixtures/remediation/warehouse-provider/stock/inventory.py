from fastapi import FastAPI

api = FastAPI()

@api.get("/stock")
def stock():
    return {"units": 2}
