import uvicorn
import shutil
import os
import uuid
from datetime import datetime
from fastapi import FastAPI, Request, Form, Depends, HTTPException, status, File, UploadFile
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy import create_engine, Column, Integer, String, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import sessionmaker, Session, relationship, declarative_base 
from starlette.middleware.sessions import SessionMiddleware

# --- KONFIGURASI DATABASE ---
SQLALCHEMY_DATABASE_URL = "sqlite:///./app.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- MODELS ---
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String)
    password = Column(String)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now) 
    posts = relationship("Post", back_populates="owner")

class Post(Base):
    __tablename__ = "posts"
    id = Column(Integer, primary_key=True, index=True)
    content = Column(String)
    image_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    user_id = Column(Integer, ForeignKey("users.id"))
    owner = relationship("User", back_populates="posts")

# Create Tables
Base.metadata.create_all(bind=engine)

# --- UPDATE: FUNGSI AUTO ADMIN ---
def create_default_admin():
    """Membuat user admin otomatis dan menampilkan info login di terminal"""
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.username == "admin").first()
        
        print("\n" + "="*40)
        if not admin:
            new_admin = User(
                username="admin", 
                email="admin@kampus.id", 
                password="admin", 
                is_admin=True,
                created_at=datetime.now() # Pastikan tanggal terisi
            )
            db.add(new_admin)
            db.commit()
            print(" [INFO] ADMIN DEFAULT BERHASIL DIBUAT")
        else:
            print(" [INFO] ADMIN SUDAH TERSEDIA")
        
        # Menampilkan Info Login (Permintaan Kamu)
        print("-" * 40)
        print(" Username : admin")
        print(" Password : admin")
        print("=" * 40 + "\n")
        
    except Exception as e:
        print(f"Error creating admin: {e}")
    finally:
        db.close()

# Jalankan fungsi ini sekali saat script di-load
create_default_admin()

# --- SETUP APP & STATIC FILES ---
app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="rahasia_super_aman")

os.makedirs("static/images", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

# --- DEPENDENCIES ---
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def get_current_user(request: Request, db: Session):
    user_id = request.session.get("user_id")
    if not user_id: return None
    return db.query(User).filter(User.id == user_id).first()

# --- ROUTES ---

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    members = [
        "M. Evan Maulana Y (221080200069)",
        "Faris Dwi Prasetya (221080200071)",
        "M Tengku Azha B (221080200141)",
        "Andre Dwi Cahyo S (221080200052)",
        "Maulana Indra H (221080200146)",
        "Masdanar Alif H (221080200017)"
    ]
    return templates.TemplateResponse("index.html", {
        "request": request,
        "team_members": members
    })

@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})

@app.post("/register")
async def register_action(request: Request, username: str = Form(...), email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == username).first():
        return templates.TemplateResponse("register.html", {"request": request, "error": "Username sudah ada!"})
    
    new_user = User(
        username=username, 
        email=email, 
        password=password, 
        is_admin=False,
        created_at=datetime.now() # <--- TAMBAHKAN INI (Eksplisit)
    )
    db.add(new_user)
    db.commit()
    return RedirectResponse(url="/login", status_code=303)

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login_action(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()
    if not user or user.password != password:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Login Gagal"})
    
    request.session["user_id"] = user.id
    
    # Logic redirect: Admin ke /admin, User biasa ke /dashboard
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    else:
        return RedirectResponse(url="/dashboard", status_code=303)

@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user: return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse("dashboard.html", {"request": request, "user": user})

@app.post("/post")
async def create_post(request: Request, content: str = Form(...), image: UploadFile = File(None), db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user: return RedirectResponse(url="/login", status_code=303)
    
    image_path = None
    if image and image.filename:
        file_extension = image.filename.split(".")[-1]
        unique_filename = f"{uuid.uuid4()}.{file_extension}"
        save_path = f"static/images/{unique_filename}"
        with open(save_path, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
        image_path = f"/static/images/{unique_filename}"

    new_post = Post(content=content, image_url=image_path, user_id=user.id)
    db.add(new_post)
    db.commit()
    return RedirectResponse(url=f"/profile/{user.username}", status_code=303)

@app.get("/profile/{username}", response_class=HTMLResponse)
async def user_profile(request: Request, username: str, db: Session = Depends(get_db)):
    profile_user = db.query(User).filter(User.username == username).first()
    if not profile_user: return HTMLResponse("User tidak ditemukan", status_code=404)
    
    posts = db.query(Post).filter(Post.user_id == profile_user.id).order_by(Post.created_at.desc()).all()
    return templates.TemplateResponse("profile.html", {
        "request": request, "profile_user": profile_user, "posts": posts, "current_user": get_current_user(request, db)
    })

#Dashboard Utama (Data Pengguna)
@app.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or not user.is_admin:
        return HTMLResponse("<h1>403 Forbidden</h1>", status_code=403)
    
    # Ambil data users saja
    all_users = db.query(User).all()
    
    return templates.TemplateResponse("admin_users.html", {
        "request": request,
        "users": all_users,
        "user": user,
        "active_menu": "users" # Penanda menu aktif
    })

#Dashboard Postingan (Data Postingan)
@app.get("/admin/posts", response_class=HTMLResponse)
async def admin_posts(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or not user.is_admin:
        return HTMLResponse("<h1>403 Forbidden</h1>", status_code=403)
    
    # Ambil data posts saja
    all_posts = db.query(Post).order_by(Post.created_at.desc()).all()
    
    return templates.TemplateResponse("admin_posts.html", {
        "request": request,
        "posts": all_posts,
        "user": user,
        "active_menu": "posts" # Penanda menu aktif
    })

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)