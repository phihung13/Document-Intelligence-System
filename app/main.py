from fastapi import FastAPI

from app.routes.process import router as process_router


app = FastAPI(
    title="Document Intelligence System",
    version="1.0.0",
    description="Classify, extract, validate, and summarize up to 3 documents.",
)

app.include_router(process_router, prefix="/api")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
