from fastapi import FastAPI

from app.routers import internal, public, web


app = FastAPI(
    title="Leads Service",
    description="API for managing prospect leads and resume submissions",
    version="1.0.0",
)

app.include_router(web.router)
app.include_router(public.router)
app.include_router(internal.router)


@app.get("/healthz", tags=["health"])
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
