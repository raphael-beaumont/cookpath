"""A loopback-only, single-user guided cook with a read-only evaluation surface."""

from time import perf_counter
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import local_model
from agent import assist
from engine import Question
from retrieval import compare
from semantic import encoder
from store import ROOT, recipe

app = FastAPI(title="Cookpath", version="2.0")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipe: Literal["pasta", "oats"]
    query: str = Field(min_length=1, max_length=320, pattern=r"\S")


@app.get("/api/recipes")
def recipes(servings: int = Query(default=1, ge=1, le=6)):
    return dict(
        recipes=[recipe(k, servings) for k in ("pasta", "oats")],
        model=local_model.available(),
        dense=encoder() is not None,
    )


@app.post("/api/ask")
def ask(question: Question):
    t = perf_counter()
    response = assist(question)
    return dict(**response, elapsed=round(1000 * (perf_counter() - t), 1))


@app.post("/api/compare")
def compare_question(request: SearchQuery):
    if encoder() is None:
        raise HTTPException(
            503, detail="Enable the local encoder to compare all three methods."
        )
    return compare(request.recipe, request.query)


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8765)
