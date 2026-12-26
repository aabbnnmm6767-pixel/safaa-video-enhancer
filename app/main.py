"""FastAPI backend for Safaa (صفاء) video enhancer web app."""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.processor import (
    EnhanceOptions,
    enhance_video,
    extract_preview_frame,
    probe_video,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"
STATIC_DIR = Path(__file__).resolve().parent / "static"

for d in (UPLOADS_DIR, OUTPUTS_DIR, STATIC_DIR):
    d.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}

app = FastAPI(title="صفاء — محسن جودة الفيديو", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def _update_job(job_id: str, **updates: Any) -> None:
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(updates)
            JOBS[job_id]["updated_at"] = time.time()


def _run_enhancement_job(job_id: str, opts: EnhanceOptions) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        input_path = Path(job["input_path"])
        output_path = Path(job["output_path"])
        before_img = Path(job["before_img"])
        after_img = Path(job["after_img"])
        orig_info = job["original_info"]

    try:
        _update_job(job_id, status="processing", progress=4.0, message="جاري تجهيز الفيديو...")

        sample_ts = min(1.0, max(0.0, float(orig_info.get("duration", 1.0)) * 0.25))
        if not before_img.exists():
            extract_preview_frame(input_path, before_img, timestamp=sample_ts)

        def on_progress(pct: float, msg: str) -> None:
            _update_job(job_id, progress=pct, message=msg)

        enhanced_info = enhance_video(input_path, output_path, opts, on_progress=on_progress)

        extract_preview_frame(output_path, after_img, timestamp=sample_ts)

        _update_job(
            job_id,
            status="completed",
            progress=100.0,
            message="تم تحسين الفيديو بنجاح!",
            enhanced_info=enhanced_info.to_dict(),
            output_url=f"/api/jobs/{job_id}/download?inline=1",
            download_url=f"/api/jobs/{job_id}/download",
            before_url=f"/api/jobs/{job_id}/frame/before" if before_img.exists() else None,
            after_url=f"/api/jobs/{job_id}/frame/after" if after_img.exists() else None,
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=0.0,
            message=f"حدث خطأ أثناء التحسين: {exc}",
            error=str(exc),
        )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.json")
def manifest() -> FileResponse:
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "ffmpeg": shutil.which("ffmpeg") is not None, "version": "2.1-fast"}


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)) -> JSONResponse:
    filename = file.filename or "video.mp4"
    ext = Path(filename).suffix.lower() or ".mp4"
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"صيغة الملف غير مدعومة ({ext}). استخدم MP4 أو MOV أو MKV أو WebM.",
        )

    job_id = uuid.uuid4().hex[:12]
    input_path = UPLOADS_DIR / f"{job_id}{ext}"
    output_path = OUTPUTS_DIR / f"{job_id}_enhanced.mp4"
    before_img = OUTPUTS_DIR / f"{job_id}_before.jpg"
    after_img = OUTPUTS_DIR / f"{job_id}_after.jpg"

    try:
        with input_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    finally:
        await file.close()

    try:
        info = probe_video(input_path)
    except Exception as exc:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"تعذر قراءة الفيديو: {exc}") from exc

    sample_ts = min(1.0, max(0.0, info.duration * 0.25))
    extract_preview_frame(input_path, before_img, timestamp=sample_ts)

    stem = Path(filename).stem
    safe_download_name = f"{stem}_safaa.mp4"

    with JOBS_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "filename": filename,
            "download_name": safe_download_name,
            "input_path": str(input_path),
            "output_path": str(output_path),
            "before_img": str(before_img),
            "after_img": str(after_img),
            "status": "uploaded",
            "progress": 0.0,
            "message": "جاهز للتحسين",
            "original_info": info.to_dict(),
            "enhanced_info": None,
            "input_url": f"/api/jobs/{job_id}/source",
            "before_url": f"/api/jobs/{job_id}/frame/before" if before_img.exists() else None,
            "created_at": time.time(),
            "updated_at": time.time(),
        }

    return JSONResponse(
        {
            "job_id": job_id,
            "filename": filename,
            "original_info": info.to_dict(),
            "input_url": f"/api/jobs/{job_id}/source",
            "before_url": f"/api/jobs/{job_id}/frame/before" if before_img.exists() else None,
        }
    )


@app.post("/api/jobs/{job_id}/enhance")
async def start_enhance(
    job_id: str,
    resolution: str = Form("1080p"),
    fps: str = Form("60"),
    interpolation: str = Form("fast"),
    sharpen: int = Form(45),
    denoise: int = Form(25),
    color_boost: int = Form(20),
    codec: str = Form("h264"),
    quality_crf: int = Form(18),
) -> JSONResponse:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="المهمة غير موجودة.")
        if job["status"] == "processing":
            raise HTTPException(status_code=409, detail="الفيديو قيد المعالجة حاليًا.")

    opts = EnhanceOptions(
        resolution=resolution,
        fps=fps,
        interpolation="smooth" if interpolation == "smooth" else "fast",
        sharpen=max(0, min(100, sharpen)),
        denoise=max(0, min(100, denoise)),
        color_boost=max(0, min(100, color_boost)),
        codec="hevc" if codec == "hevc" else "h264",
        quality_crf=max(14, min(28, quality_crf)),
    )

    _update_job(
        job_id,
        status="processing",
        progress=1.0,
        message="تم استلام الطلب، جاري بدء التحسين...",
        options=opts.__dict__,
    )

    thread = threading.Thread(target=_run_enhancement_job, args=(job_id, opts), daemon=True)
    thread.start()

    return JSONResponse({"job_id": job_id, "status": "processing"})


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> JSONResponse:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="المهمة غير موجودة.")
        public = {
            k: v
            for k, v in job.items()
            if k not in ("input_path", "output_path", "before_img", "after_img")
        }
    return JSONResponse(public)


@app.get("/api/jobs/{job_id}/source")
def get_source_video(job_id: str) -> FileResponse:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="المهمة غير موجودة.")
        path = Path(job["input_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="الملف الأصلي غير موجود.")
    return FileResponse(path, media_type="video/mp4")


@app.get("/api/jobs/{job_id}/download")
def download_enhanced(job_id: str, inline: int = 0) -> FileResponse:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="المهمة غير موجودة.")
        path = Path(job["output_path"])
        dl_name = job.get("download_name", "enhanced_safaa.mp4")
    if not path.exists():
        raise HTTPException(status_code=404, detail="الفيديو المحسن غير متاح بعد.")
    headers = {}
    if inline:
        headers["Content-Disposition"] = f'inline; filename="{dl_name}"'
    else:
        headers["Content-Disposition"] = f'attachment; filename="{dl_name}"'
    return FileResponse(path, media_type="video/mp4", headers=headers)


@app.get("/api/jobs/{job_id}/frame/{kind}")
def get_frame(job_id: str, kind: str) -> FileResponse:
    if kind not in ("before", "after"):
        raise HTTPException(status_code=400, detail="نوع الصورة غير صالح.")
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="المهمة غير موجودة.")
        path = Path(job["before_img"] if kind == "before" else job["after_img"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="صورة المعاينة غير متوفرة.")
    return FileResponse(path, media_type="image/jpeg")
