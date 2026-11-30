import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, inspect, text
from sqlalchemy.orm import Session

from app.auth import (
    authenticate_local_user,
    create_access_token,
    get_current_user,
    hash_password,
    provision_or_link_firebase_user,
    register_local_user,
    require_admin,
    require_operator,
    verify_firebase_id_token,
    verify_password,
)
from app.config import BIN_FULL_THRESHOLD_PCT, CORS_ORIGINS, DEFAULT_ADMIN_PASS, DEFAULT_ADMIN_USER, UPLOAD_DIR
from app.database import Base, SessionLocal, engine, get_db
from app.models import BinStatus, User, WasteEvent
from app.schemas import (
    AdminUserUpdate,
    BinSensorUpdate,
    BinStatusResponse,
    DetectionCreate,
    DetectionResponse,
    FirebaseAuthRequest,
    ReviewCorrection,
    TokenResponse,
    UserLoginRequest,
    UserProfileUpdate,
    UserResponse,
    UserSignupRequest,
)
from app.ws_manager import ws_manager

DEFAULT_BINS = [
    (1, "Biodegradable"), (2, "Paper"), (3, "Plastic"),
    (4, "Metal"), (5, "Glass"), (6, "E-waste"),
    (7, "Hazardous"), (8, "Sanitary"), (9, "Other/Unknown"),
]


def seed_initial_data():
    db = SessionLocal()
    try:
        for bin_id, category in DEFAULT_BINS:
            if not db.get(BinStatus, bin_id):
                db.add(BinStatus(bin_id=bin_id, category_name=category))

        existing_usernames = {
            str(row[0]).strip().lower()
            for row in db.query(User.username).all()
            if row[0]
        }

        # Preserve any legacy admin accounts created before multi-user migration.
        if inspect(engine).has_table("admin_users"):
            legacy_rows = db.execute(
                text("SELECT username, hashed_password, is_active FROM admin_users")
            ).fetchall()
            for legacy_user, legacy_hash, legacy_active in legacy_rows:
                norm_name = str(legacy_user).strip().lower()
                if norm_name and norm_name not in existing_usernames:
                    existing_usernames.add(norm_name)
                    db.add(
                        User(
                            username=norm_name,
                            full_name="Administrator",
                            hashed_password=legacy_hash,
                            auth_provider="local",
                            role="admin",
                            is_active=bool(legacy_active),
                        )
                    )

        default_admin = DEFAULT_ADMIN_USER.strip().lower()
        if default_admin and default_admin not in existing_usernames:
            existing_usernames.add(default_admin)
            db.add(
                User(
                    username=default_admin,
                    full_name="System Admin",
                    hashed_password=hash_password(DEFAULT_ADMIN_PASS),
                    auth_provider="local",
                    role="admin",
                    is_active=True,
                )
            )
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_initial_data()
    yield


app = FastAPI(
    title="AI WasteSense Backend API",
    description="REST & WebSocket backend for intelligent waste identification, segregation, and analytics.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR.parent)), name="uploads")


@app.get("/", tags=["Health"])
def root_info():
    return {
        "service": "AI WasteSense Backend API",
        "status": "ok",
        "docs": "/docs",
        "health": "/api/health",
        "dashboard": "https://wastesense-ai-web26.web.app",
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok"}


# ---------------- AUTHENTICATION & USERS ----------------

def _build_auth_response(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user),
        user=UserResponse.model_validate(user),
    )


@app.post("/api/auth/signup", response_model=TokenResponse, status_code=201, tags=["Authentication"])
def signup_user(payload: UserSignupRequest, db: Session = Depends(get_db)):
    user = register_local_user(
        db,
        username=payload.username,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )
    return _build_auth_response(user)


@app.post("/api/auth/login", response_model=TokenResponse, tags=["Authentication"])
def login_json(payload: UserLoginRequest, db: Session = Depends(get_db)):
    user = authenticate_local_user(db, payload.identifier, payload.password)
    return _build_auth_response(user)


@app.post("/api/auth/firebase", response_model=TokenResponse, tags=["Authentication"])
def login_firebase(payload: FirebaseAuthRequest, db: Session = Depends(get_db)):
    claims = verify_firebase_id_token(payload.id_token)
    user = provision_or_link_firebase_user(
        db,
        claims,
        preferred_username=payload.username,
        preferred_full_name=payload.full_name,
    )
    return _build_auth_response(user)


@app.post("/api/auth/token", response_model=TokenResponse, tags=["Authentication"])
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = authenticate_local_user(db, form_data.username, form_data.password)
    return _build_auth_response(user)


@app.get("/api/auth/me", response_model=UserResponse, tags=["Authentication"])
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@app.patch("/api/auth/me", response_model=UserResponse, tags=["Authentication"])
def update_me(
    payload: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()

    if payload.new_password is not None:
        if current_user.hashed_password:
            if not payload.current_password or not verify_password(payload.current_password, current_user.hashed_password):
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")
        current_user.hashed_password = hash_password(payload.new_password)
        if current_user.auth_provider.startswith("firebase"):
            current_user.auth_provider = "hybrid"

    db.commit()
    db.refresh(current_user)
    return current_user


@app.get("/api/auth/users", response_model=list[UserResponse], tags=["Admin"])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return db.query(User).order_by(User.id.asc()).all()


@app.patch("/api/auth/users/{user_id}", response_model=UserResponse, tags=["Admin"])
def admin_update_user(
    user_id: int,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.is_active is False and target.id == current_admin.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")

    will_be_active = target.is_active if payload.is_active is None else payload.is_active
    new_role = target.role if payload.role is None else payload.role
    if target.role == "admin" and (new_role != "admin" or not will_be_active):
        active_admins = (
            db.query(func.count(User.id))
            .filter(User.role == "admin", User.is_active == True, User.id != target.id)
            .scalar()
            or 0
        )
        if active_admins == 0:
            raise HTTPException(status_code=400, detail="At least one active admin account must remain")

    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active

    db.commit()
    db.refresh(target)
    return target


# ---------------- DETECTION INGESTION & REVIEW ----------------

@app.post("/api/detections", response_model=DetectionResponse, status_code=201, tags=["Detections"])
async def create_detection(payload: DetectionCreate, db: Session = Depends(get_db)):
    bin_obj = db.get(BinStatus, payload.destination_bin_id)
    if not bin_obj:
        raise HTTPException(status_code=404, detail=f"Bin {payload.destination_bin_id} not found")

    event = WasteEvent(**payload.model_dump())
    db.add(event)

    if payload.sorting_success:
        bin_obj.item_count += 1
        bin_obj.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(event)

    await ws_manager.broadcast({
        "type": "NEW_DETECTION",
        "data": DetectionResponse.model_validate(event).model_dump(mode="json"),
    })
    return event


@app.post("/api/detections/{event_id}/image", response_model=DetectionResponse, tags=["Detections"])
async def upload_review_image(event_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    event = db.get(WasteEvent, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Detection event not found")

    ext = Path(file.filename or "image.jpg").suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(status_code=400, detail="Unsupported image format")

    filename = f"event_{event_id}_{int(datetime.now(timezone.utc).timestamp())}{ext}"
    dest_path = UPLOAD_DIR / filename
    with dest_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    event.image_path = f"/uploads/review_images/{filename}"
    event.is_uncertain = True
    db.commit()
    db.refresh(event)

    await ws_manager.broadcast({
        "type": "DETECTION_UPDATED",
        "data": DetectionResponse.model_validate(event).model_dump(mode="json"),
    })
    return event


def _resolve_existing_upload(image_path: str | None) -> Path | None:
    """Return the local Path if an upload exists inside UPLOAD_DIR, else None."""
    if not image_path:
        return None
    filename = Path(image_path).name
    if not filename or filename == ".gitkeep":
        return None
    candidate = (UPLOAD_DIR / filename).resolve()
    if candidate.parent == UPLOAD_DIR.resolve() and candidate.is_file():
        return candidate
    return None


def _serialize_detection(event: WasteEvent) -> DetectionResponse:
    """Serialize WasteEvent while stripping broken ephemeral image_path links."""
    dto = DetectionResponse.model_validate(event)
    if dto.image_path and _resolve_existing_upload(dto.image_path) is None:
        dto.image_path = None
    return dto


@app.get("/api/detections/recent", response_model=list[DetectionResponse], tags=["Detections"])
def get_recent_detections(limit: int = Query(25, ge=1, le=200), db: Session = Depends(get_db)):
    rows = db.query(WasteEvent).order_by(WasteEvent.timestamp.desc()).limit(limit).all()
    return [_serialize_detection(ev) for ev in rows]


@app.get("/api/detections/failures", response_model=list[DetectionResponse], tags=["Detections"])
def get_sorting_failures(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    rows = (
        db.query(WasteEvent)
        .filter(WasteEvent.sorting_success == False)
        .order_by(WasteEvent.timestamp.desc())
        .limit(limit)
        .all()
    )
    return [_serialize_detection(ev) for ev in rows]


@app.get("/api/detections/uncertain", response_model=list[DetectionResponse], tags=["Detections"])
def get_uncertain_items(unreviewed_only: bool = True, db: Session = Depends(get_db)):
    query = db.query(WasteEvent).filter(WasteEvent.is_uncertain == True)
    if unreviewed_only:
        query = query.filter(WasteEvent.reviewed == False)
    rows = query.order_by(WasteEvent.timestamp.desc()).limit(100).all()
    return [_serialize_detection(ev) for ev in rows]


@app.patch("/api/detections/{event_id}/review", response_model=DetectionResponse, tags=["Admin"])
async def review_uncertain_item(
    event_id: int,
    payload: ReviewCorrection,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator),
):
    event = db.get(WasteEvent, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Detection event not found")
    event.corrected_category = payload.corrected_category
    event.reviewed = True
    db.commit()
    db.refresh(event)

    await ws_manager.broadcast({
        "type": "DETECTION_REVIEWED",
        "data": DetectionResponse.model_validate(event).model_dump(mode="json"),
    })
    return event


def _remove_event_image(image_path: str | None) -> None:
    """Safely remove an uploaded review image residing inside UPLOAD_DIR."""
    candidate = _resolve_existing_upload(image_path)
    if candidate is not None:
        candidate.unlink(missing_ok=True)


def _sync_bin_item_counts(db: Session) -> None:
    """Recompute each bin's item_count from remaining successful waste events."""
    db.flush()
    counts = dict(
        db.query(WasteEvent.destination_bin_id, func.count(WasteEvent.id))
        .filter(WasteEvent.sorting_success == True)
        .group_by(WasteEvent.destination_bin_id)
        .all()
    )
    now = datetime.now(timezone.utc)
    for bin_obj in db.query(BinStatus).all():
        bin_obj.item_count = int(counts.get(bin_obj.bin_id, 0))
        bin_obj.updated_at = now


@app.delete("/api/detections/uncertain", tags=["Admin"])
async def clear_uncertain_items(
    unreviewed_only: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator),
):
    query = db.query(WasteEvent).filter(WasteEvent.is_uncertain == True)
    if unreviewed_only:
        query = query.filter(WasteEvent.reviewed == False)
    events = query.all()
    deleted_count = len(events)
    for ev in events:
        _remove_event_image(ev.image_path)
        db.delete(ev)

    if not unreviewed_only:
        for file_path in UPLOAD_DIR.iterdir():
            if file_path.is_file() and file_path.name != ".gitkeep":
                file_path.unlink(missing_ok=True)

    _sync_bin_item_counts(db)
    db.commit()

    await ws_manager.broadcast({"type": "DETECTIONS_CLEARED", "deleted": deleted_count})
    return {"deleted": deleted_count}


@app.delete("/api/detections", tags=["Admin"])
async def clear_all_detections(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    events = db.query(WasteEvent).all()
    deleted_count = len(events)
    for ev in events:
        _remove_event_image(ev.image_path)
        db.delete(ev)
    for file_path in UPLOAD_DIR.iterdir():
        if file_path.is_file() and file_path.name != ".gitkeep":
            file_path.unlink(missing_ok=True)
    _sync_bin_item_counts(db)
    db.commit()

    await ws_manager.broadcast({"type": "DETECTIONS_CLEARED", "deleted": deleted_count})
    return {"deleted": deleted_count}


@app.delete("/api/detections/{event_id}", tags=["Admin"])
async def delete_detection(
    event_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator),
):
    event = db.get(WasteEvent, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Detection event not found")
    _remove_event_image(event.image_path)
    db.delete(event)
    _sync_bin_item_counts(db)
    db.commit()

    await ws_manager.broadcast({"type": "DETECTIONS_CLEARED", "deleted": 1})
    return {"deleted": 1}


# ---------------- BIN CAPACITY & SENSOR ALERTS ----------------

@app.get("/api/bins", response_model=list[BinStatusResponse], tags=["Bins"])
def get_all_bins(db: Session = Depends(get_db)):
    return db.query(BinStatus).order_by(BinStatus.bin_id.asc()).all()


@app.post("/api/bins/{bin_id}/sensor", response_model=BinStatusResponse, tags=["Bins"])
async def update_bin_sensor(bin_id: int, payload: BinSensorUpdate, db: Session = Depends(get_db)):
    bin_obj = db.get(BinStatus, bin_id)
    if not bin_obj:
        raise HTTPException(status_code=404, detail=f"Bin {bin_id} not found")

    new_fill = round(payload.fill_level_pct, 1)
    new_is_full = new_fill >= BIN_FULL_THRESHOLD_PCT
    changed = round(bin_obj.fill_level_pct, 1) != new_fill or bin_obj.is_full != new_is_full
    if not changed:
        return bin_obj

    bin_obj.fill_level_pct = new_fill
    bin_obj.is_full = new_is_full
    bin_obj.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(bin_obj)

    await ws_manager.broadcast({
        "type": "BIN_ALERT" if bin_obj.is_full else "BIN_UPDATE",
        "data": BinStatusResponse.model_validate(bin_obj).model_dump(mode="json"),
    })
    return bin_obj


@app.post("/api/bins/{bin_id}/empty", response_model=BinStatusResponse, tags=["Admin"])
async def reset_bin_capacity(
    bin_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator),
):
    bin_obj = db.get(BinStatus, bin_id)
    if not bin_obj:
        raise HTTPException(status_code=404, detail=f"Bin {bin_id} not found")
    bin_obj.fill_level_pct = 0.0
    bin_obj.is_full = False
    bin_obj.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(bin_obj)

    if bin_id not in control_state["emptied_bins"]:
        control_state["emptied_bins"].append(bin_id)

    await ws_manager.broadcast({
        "type": "BIN_UPDATE",
        "data": BinStatusResponse.model_validate(bin_obj).model_dump(mode="json"),
    })
    return bin_obj


# ---------------- ANALYTICS & REPORTS ----------------

@app.get("/api/analytics/summary", tags=["Analytics"])
def get_analytics_summary(db: Session = Depends(get_db)):
    total = db.query(func.count(WasteEvent.id)).scalar() or 0
    failures = db.query(func.count(WasteEvent.id)).filter(WasteEvent.sorting_success == False).scalar() or 0

    cat_rows = (
        db.query(WasteEvent.category, func.count(WasteEvent.id))
        .group_by(WasteEvent.category)
        .all()
    )
    category_counts = {cat: count for cat, count in cat_rows}

    conf_stats = db.query(
        func.avg(WasteEvent.confidence_score),
        func.min(WasteEvent.confidence_score),
        func.max(WasteEvent.confidence_score),
    ).first()

    return {
        "total_waste_processed": total,
        "sorting_failures": failures,
        "sorting_success_rate_pct": round(((total - failures) / total) * 100, 2) if total else 100.0,
        "category_wise_statistics": category_counts,
        "confidence_statistics": {
            "average": round(float(conf_stats[0] or 0.0), 4),
            "min": round(float(conf_stats[1] or 0.0), 4),
            "max": round(float(conf_stats[2] or 0.0), 4),
        },
    }


@app.get("/api/analytics/reports", tags=["Analytics"])
def get_segregation_reports(period: str = Query("daily", pattern="^(daily|weekly)$"), db: Session = Depends(get_db)):
    days = 1 if period == "daily" else 7
    since = datetime.now(timezone.utc) - timedelta(days=days)

    events = db.query(WasteEvent).filter(WasteEvent.timestamp >= since).all()
    by_category: dict[str, int] = {}
    succeeded = 0
    failed = 0

    for ev in events:
        by_category[ev.category] = by_category.get(ev.category, 0) + 1
        if ev.sorting_success:
            succeeded += 1
        else:
            failed += 1

    return {
        "period": period,
        "since_utc": since.isoformat(),
        "total_items": len(events),
        "succeeded": succeeded,
        "failed": failed,
        "category_breakdown": by_category,
    }


# ---------------- WEBSOCKET ----------------

@app.websocket("/ws/live")
async def websocket_live_updates(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()  # Keep connection alive
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        ws_manager.disconnect(websocket)


# ---------------- LIVE MJPEG STREAM & SYSTEM CONTROL ----------------

latest_jpeg_frame: bytes | None = None
latest_frame_seq: int = 0
latest_frame_at: datetime | None = None

control_state = {
    "estop": False,
    "hardware_connected": False,
    "hardware_mode": "unknown",
    "manual_sort_bin": None,
    "emptied_bins": [],
}


@app.post("/api/stream/frame", tags=["Stream"])
async def push_frame(request: Request):
    global latest_jpeg_frame, latest_frame_seq, latest_frame_at
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty frame payload")
    latest_jpeg_frame = data
    latest_frame_seq += 1
    latest_frame_at = datetime.now(timezone.utc)
    return {"ok": True}


@app.get("/api/stream/status", tags=["Stream"])
def get_stream_status():
    is_recent = (
        latest_frame_at is not None
        and (datetime.now(timezone.utc) - latest_frame_at).total_seconds() < 5.0
    )
    return {
        "streaming": latest_jpeg_frame is not None and is_recent,
        "has_frame": latest_jpeg_frame is not None,
        "frame_count": latest_frame_seq,
        "last_frame_at": latest_frame_at.isoformat() if latest_frame_at else None,
    }


@app.get("/video_feed", tags=["Stream"])
async def video_feed(request: Request):
    async def frame_generator():
        last_sent_seq = -1
        while not await request.is_disconnected():
            if latest_jpeg_frame is not None and latest_frame_seq != last_sent_seq:
                last_sent_seq = latest_frame_seq
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + latest_jpeg_frame + b"\r\n"
                )
            await asyncio.sleep(0.05)  # ~20 FPS stream to browser

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/control/state", tags=["Control"])
def get_control_state():
    return control_state


@app.post("/api/control/heartbeat", tags=["Control"])
async def update_hardware_heartbeat(connected: bool, mode: str = "simulated"):
    changed = (
        control_state["hardware_connected"] != connected
        or control_state["hardware_mode"] != mode
    )
    control_state["hardware_connected"] = connected
    control_state["hardware_mode"] = mode
    if changed:
        await ws_manager.broadcast({"type": "CONTROL_UPDATE", "data": control_state})
    return control_state


@app.post("/api/control/estop", tags=["Control"])
async def trigger_estop(_: User = Depends(require_operator)):
    control_state["estop"] = True
    await ws_manager.broadcast({"type": "SYSTEM_ESTOP", "data": control_state})
    return control_state


@app.post("/api/control/resume", tags=["Control"])
async def resume_system(_: User = Depends(require_operator)):
    control_state["estop"] = False
    await ws_manager.broadcast({"type": "SYSTEM_RESUME", "data": control_state})
    return control_state


@app.post("/api/control/manual-sort/clear", tags=["Control"])
def clear_manual_sort():
    control_state["manual_sort_bin"] = None
    return {"ok": True}


@app.post("/api/control/manual-sort/{bin_id}", tags=["Control"])
def request_manual_sort(bin_id: int, _: User = Depends(require_operator)):
    if control_state["estop"]:
        raise HTTPException(status_code=409, detail="Cannot trigger manual sort while Emergency Stop is active")
    if not 1 <= bin_id <= 9:
        raise HTTPException(status_code=400, detail="bin_id must be 1-9")
    control_state["manual_sort_bin"] = bin_id
    return {"queued_bin_id": bin_id}


@app.post("/api/control/emptied-bins/clear", tags=["Control"])
def clear_emptied_bins():
    control_state["emptied_bins"] = []
    return {"ok": True}
