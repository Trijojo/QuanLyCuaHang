# Quản Lý Cửa Hàng (QLCH) - Django RESTful Web API (100% OOP)

Đồ án RESTful Web API **Quản lý bán hàng / cửa hàng** xây dựng bằng **Django + Django REST Framework**, áp dụng đầy đủ **4 tính chất Lập trình hướng đối tượng (OOP)** (*Đóng gói, Trừu tượng, Kế thừa, Đa hình*) cùng **3 Design Pattern** (*Factory, Service, Template Method*) qua 5 tầng kiến trúc rõ ràng.

Hệ thống kết nối trực tiếp vào cơ sở dữ liệu có sẵn **`db.sqlite3`** gồm **6 bảng QLBH tiếng Việt (VNĐ)** (`managed = False`), cung cấp đủ **16 tuyến API** với các thao tác `GET / POST / PUT / PATCH / DELETE`, xác thực **Bearer Token** (`salt='qlbh-auth'`, hạn `3600s`), phân quyền đa hình theo vai trò (`ADMIN` / `USER`), tự phục vụ hồ sơ cá nhân (`/api/khachhang/me/`, tự sinh `MAKH` 1 lần duy nhất), và nghiệp vụ **lập hóa đơn 1 request** (tự sinh `SOHD`, tự gộp sản phẩm trùng, tự tính `TRIGIA`, `bulk_create` bảng `CTHD` trong `transaction.atomic()`).

> **Phiên bản:** Django 6.1.4 + Django REST Framework 3.18.3 (chạy trên Python 3.14).
> Django 6.1 yêu cầu **Python 3.12 trở lên**.
> Toàn bộ 6 model đều khai báo `managed = False`, giữ nguyên cấu trúc bảng và dữ liệu gốc trong `db.sqlite3`.

---

## 1. Cây thư mục dự án

```text
QuanLyCuaHang/                  <- Thư mục gốc, nơi chứa manage.py và db.sqlite3
├── manage.py                   <- Công cụ dòng lệnh Django
├── db.sqlite3                  <- CSDL SQLite có sẵn 6 bảng QLBH (VNĐ)
├── requirements.txt            <- Danh sách thư viện cần cài
├── README.md                   <- File hướng dẫn này
├── .gitignore
├── Source/                     <- Gói cấu hình dự án
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py             <- Cấu hình SQLite, DRF, TaikhoanAuthentication mặc định
│   ├── urls.py                 <- URL gốc (/admin/, /api/)
│   └── wsgi.py
├── QLCH/                       <- Ứng dụng chính (100% OOP / Class-Based)
│   ├── __init__.py
│   ├── admin.py                <- Đăng ký model vào trang quản trị Django
│   ├── apps.py
│   ├── models.py               <- Tầng 1: BaseQLCHModel, Nguoi -> 6 model + method nghiệp vụ
│   ├── authentication.py       <- Tầng 2: NguoiDungCoSo(ABC) -> TaiKhoanAdmin/Thuong + Factory
│   ├── permission.py           <- Tầng 2: IsAdmin, IsAdminOrReadOnly, IsAdminOrOwnerHoaDon, IsAdminOrOwnerKhachHang
│   ├── serializers.py          <- Tầng 3: KhoaChinhReadOnlySerializer + các serializer con
│   ├── services.py             <- Tầng 4: LoiNghiepVu, KhachHangService, HoaDonService, XacThucService
│   ├── views.py                <- Tầng 5: BaseDanhSachAPIView, BaseChiTietAPIView + 16 CBV
│   ├── urls.py                 <- Tầng 5: Định tuyến đủ 16 tuyến API bằng .as_view()
│   ├── tests.py
│   └── migrations/
│       └── __init__.py
├── templates/                  <- Thư mục template (nếu mở rộng)
└── postman/                    <- Bộ Collection & Environment để Import vào Postman
    ├── QLCH.postman_collection.json
    └── QLCH.postman_environment.json
```

---

## 2. Cài đặt và chạy (4 bước trong Terminal của PyCharm)

> **Mẹo:** Trong PyCharm, mở **View > Tool Windows > Terminal** (hoặc `Alt + F12`).
> Nếu đã tạo sẵn môi trường ảo `.venv`, PyCharm thường tự kích hoạt (thấy `(.venv)` ở đầu dòng lệnh).

### Bước 1 - Kích hoạt môi trường ảo (nếu chưa tự bật)

```powershell
.\.venv\Scripts\Activate.ps1
```

### Bước 2 - Cài thư viện (nếu tạo mới môi trường)

```bash
pip install -r requirements.txt
```

Nếu máy có nhiều phiên bản Python, dùng:

```bash
python -m pip install -r requirements.txt
```

### Bước 3 - Kiểm tra cấu hình hệ thống

```bash
python manage.py check
```

Kết quả mong đợi: `System check identified no issues (0 silenced).`

> **Lưu ý:** File `db.sqlite3` đã có sẵn đầy đủ 6 bảng QLBH và toàn bộ model khai báo `managed = False`, nên **không cần chạy `makemigrations` / `migrate`** cho ứng dụng `QLCH` (và không xóa `db.sqlite3`).

### Bước 4 - Khởi chạy server

```bash
python manage.py runserver
```

Mở Postman (hoặc trình duyệt) để kiểm thử API:

| Địa chỉ | Mô tả |
| --- | --- |
| `http://127.0.0.1:8000/api/sanpham/` | Danh sách sản phẩm (công khai, không cần token) |
| `http://127.0.0.1:8000/api/auth/register/` | Đăng ký tài khoản `USER` mới |
| `http://127.0.0.1:8000/api/auth/login/` | Đăng nhập lấy Bearer Token (`3600s`) |
| `http://127.0.0.1:8000/api/auth/me/` | Xem thông tin tài khoản hiện tại (cần Bearer Token) |
| `http://127.0.0.1:8000/admin/` | Trang quản trị Django Admin |

---

## 3. Cơ sở dữ liệu (6 bảng) & Kiến trúc 5 tầng OOP

### 3.1. 6 bảng dữ liệu trong `db.sqlite3`

| # | Model | Bảng SQLite | Bản ghi gốc | Điểm đáng chú ý & Method nghiệp vụ |
| --- | --- | --- | --- | --- |
| 1 | `Khachhang` | `KHACHHANG` | 10 | Kế thừa `Nguoi(abstract)`; `tinh_tuoi()`, `la_khach_hang_vip()`, `cong_doanh_so()`, `tinh_tong_chi_tieu()` |
| 2 | `Nhanvien` | `NHANVIEN` | 5 | Kế thừa `Nguoi(abstract)`; `tinh_tham_nien_nam()`, `dem_so_hoa_don_da_lap()` |
| 3 | `Sanpham` | `SANPHAM` | 25 | Kế thừa `BaseQLCHModel`; đơn giá VNĐ (`gia > 0`); `tinh_thanh_tien()`, `dinh_dang_gia_vnd()`, `co_gia_hop_le()` |
| 4 | `Hoadon` | `HOADON` | 23 | Kế thừa `BaseQLCHModel`; `tinh_lai_trigia()`, `thuoc_ve_khach_hang()`, `lay_danh_sach_cthd()`, `dinh_dang_trigia_vnd()` |
| 5 | `Cthd` | `CTHD` | 96 | Kế thừa `BaseQLCHModel`; xử lý khóa kép `(SOHD, MASP)` an toàn qua `tim_theo_khoa_kep()`, `cap_nhat_so_luong()`, `xoa_dong()` |
| 6 | `Taikhoan` | `TAIKHOAN` | 3 | Kế thừa `BaseQLCHModel`; FK `MAKH -> KHACHHANG`, băm PBKDF2 qua `dat_mat_khau()`, `kiem_tra_mat_khau()`, `khoa_tai_khoan()` |

### 3.2. Áp dụng 4 tính chất OOP & 3 Design Patterns

| Tính chất / Pattern | Vị trí triển khai | Cách áp dụng trong dự án |
| --- | --- | --- |
| **Đóng gói** *(Encapsulation)* | `models.py`, `authentication.py`, `services.py` | Thuộc tính protected (`_matk`, `_vaitro`, `_token_salt`...) truy xuất qua `@property`; đóng gói băm/kiểm tra mật khẩu trên `Taikhoan` |
| **Trừu tượng** *(Abstraction)* | `models.py`, `authentication.py` | `BaseQLCHModel(abstract=True)`, `Nguoi(abstract=True)`, `NguoiDungCoSo(ABC)` với 10 `@abstractmethod` phân quyền |
| **Kế thừa** *(Inheritance)* | Cả 5 tầng | `BaseQLCHModel -> Nguoi -> Khachhang/Nhanvien`; `KhoaChinhReadOnlySerializer -> 7 serializer`; `BaseDanhSachAPIView`/`BaseChiTietAPIView -> 16 CBV` |
| **Đa hình** *(Polymorphism)* | `authentication.py`, `permission.py`, `services.py` | `TaiKhoanAdmin` và `TaiKhoanThuong` cài đặt khác nhau cho quyền hóa đơn & quyền hồ sơ khách hàng (`co_quyen_xem/sua/xoa_khach_hang`, `co_quyen_xem_hoa_don`, ...) |
| **Factory Pattern** | `QLCH/authentication.py` | `TaiKhoanFactory.tao_nguoi_dung(tk)` khởi tạo đúng `TaiKhoanAdmin` hoặc `TaiKhoanThuong` theo `vaitro` |
| **Service Pattern** | `QLCH/services.py` | Tách toàn bộ logic nghiệp vụ & transaction vào `KhachHangService`, `HoaDonService` và `XacThucService` kèm hệ ngoại lệ `LoiNghiepVu` |
| **Template Method Pattern** | `QLCH/views.py` | `BaseDanhSachAPIView` và `BaseChiTietAPIView` định nghĩa khung chuẩn CRUD, view con chỉ ghi đè hook cần tùy biến |

---

## 4. Danh sách 16 endpoint API & Phân quyền

Tất cả endpoint (trừ nhóm công khai) xác thực bằng header:

```text
Authorization: Bearer <token>
```

| # | Endpoint | HTTP Methods | Quyền truy cập | Ghi chú |
| --- | --- | --- | --- | --- |
| 1 | `/api/sanpham/` | `GET`, `POST` | `GET`: Công khai · `POST`: `ADMIN` | Validate `gia > 0` |
| 2 | `/api/sanpham/<MASP>/` | `GET`, `PUT`, `PATCH`, `DELETE` | `GET`: Công khai · Ghi/Xóa: `ADMIN` | Khóa chính `MASP` read-only khi sửa |
| 3 | `/api/khachhang/` | `GET`, `POST` | Chỉ `ADMIN` | Quản lý danh sách khách hàng (`doanhso >= 0`) |
| 4 | `/api/khachhang/me/` | `GET`, `POST`, `PUT`, `PATCH` | `IsAuthenticated` (tự phục vụ) | `POST` tạo hồ sơ 1 lần (tự sinh `MAKH`, chặn lần 2 bằng `409`); `GET/PUT/PATCH` xem & sửa thông tin cá nhân (`makh`, `ngdk`, `doanhso` read-only) |
| 5 | `/api/khachhang/<MAKH>/` | `GET`, `PUT`, `PATCH`, `DELETE` | `IsAdminOrOwnerKhachHang` | `ADMIN`: toàn quyền · `USER`: chỉ xem & sửa đúng `MAKH` của mình (`DELETE` bị chặn `403`) |
| 6 | `/api/nhanvien/` | `GET`, `POST` | Chỉ `ADMIN` | Quản lý danh sách nhân viên |
| 7 | `/api/nhanvien/<MANV>/` | `GET`, `PUT`, `PATCH`, `DELETE` | Chỉ `ADMIN` | Khóa chính `MANV` read-only khi sửa |
| 8 | `/api/hoadon/` | `GET`, `POST` | `IsAuthenticated` (đa hình) | `GET`: `ADMIN` xem hết, `USER` chỉ xem HĐ của `makh` mình · `POST`: lập HĐ 1 request |
| 9 | `/api/hoadon/<SOHD>/` | `GET`, `PUT`, `PATCH`, `DELETE` | `IsAdminOrOwnerHoaDon` | `GET`: `ADMIN` hoặc đúng chủ `makh` · `PUT/PATCH/DELETE`: chỉ `ADMIN` |
| 10 | `/api/cthd/` | `GET`, `POST` | Chỉ `ADMIN` | Thêm dòng `CTHD` tự đồng bộ `HOADON.TRIGIA` |
| 11 | `/api/cthd/<SOHD>/<MASP>/` | `GET`, `PUT`, `PATCH`, `DELETE` | Chỉ `ADMIN` | Khóa kép `(SOHD, MASP)` read-only; tự đồng bộ `HOADON.TRIGIA` |
| 12 | `/api/taikhoan/` | `GET`, `POST` | Chỉ `ADMIN` | Ẩn `matkhau`, tự băm PBKDF2 |
| 13 | `/api/taikhoan/<MATK>/` | `GET`, `PUT`, `PATCH`, `DELETE` | Chỉ `ADMIN` | Khóa tài khoản (`trangthai=false`) lập tức vô hiệu token |
| 14 | `/api/auth/register/` | `POST` | `AllowAny` | Tạo tài khoản `USER` (mật khẩu >= 8 ký tự) |
| 15 | `/api/auth/login/` | `POST` | `AllowAny` | Trả `token` Bearer (`salt='qlbh-auth'`, hạn `3600s`) |
| 16 | `/api/auth/me/` | `GET`, `PATCH` | `IsAuthenticated` | `GET`: xem thông tin phiên · `PATCH`: tự đổi mật khẩu (`matkhau_cu`, `matkhau_moi`) |

---

## 5. Ví dụ gọi API

> **Lưu ý trên Windows:** Dùng `http://` (không phải `https://`) và luôn có dấu `/` ở cuối đường dẫn. Trong PowerShell nên gọi `curl.exe` hoặc test trực tiếp bằng **Postman**.

### Đăng ký tài khoản USER

```bash
curl.exe -X POST http://127.0.0.1:8000/api/auth/register/ ^
  -H "Content-Type: application/json" ^
  -d "{\"tendn\":\"khach01\",\"matkhau\":\"Password123!\"}"
```

### Đăng nhập lấy Bearer Token

```bash
curl.exe -X POST http://127.0.0.1:8000/api/auth/login/ ^
  -H "Content-Type: application/json" ^
  -d "{\"tendn\":\"admin\",\"matkhau\":\"<MAT_KHAU_ADMIN>\"}"
```

Phản hồi mẫu:

```json
{
  "message": "Đăng nhập thành công",
  "token": "eyJtYXRrIjo1fQ:...",
  "expires_in": 3600,
  "matk": 5,
  "tendn": "admin",
  "vaitro": "ADMIN"
}
```

### Kiểm tra thông tin phiên (`/api/auth/me/`)

```bash
curl.exe -X GET http://127.0.0.1:8000/api/auth/me/ ^
  -H "Authorization: Bearer <TOKEN>"
```

### Xem danh sách sản phẩm (công khai, không cần token)

```bash
curl.exe -X GET http://127.0.0.1:8000/api/sanpham/
```

### Thêm sản phẩm mới (cần Bearer Token `ADMIN`)

```bash
curl.exe -X POST http://127.0.0.1:8000/api/sanpham/ ^
  -H "Authorization: Bearer <ADMIN_TOKEN>" ^
  -H "Content-Type: application/json" ^
  -d "{\"masp\":\"SP99\",\"tensp\":\"Bút bi cao cấp\",\"dvt\":\"Cây\",\"nuocsx\":\"Việt Nam\",\"gia\":15000}"
```

### Lập hóa đơn 1 request (tự đếm `SOHD`, gộp `MASP`, tự tính `TRIGIA`, `bulk_create` `CTHD`)

```bash
curl.exe -X POST http://127.0.0.1:8000/api/hoadon/ ^
  -H "Authorization: Bearer <ADMIN_TOKEN>" ^
  -H "Content-Type: application/json" ^
  -d "{\"makh\":\"KH01\",\"manv\":\"NV01\",\"nghd\":\"2026-12-20\",\"cthd\":[{\"masp\":\"BC01\",\"sl\":2},{\"masp\":\"BC01\",\"sl\":3},{\"masp\":\"BC02\",\"sl\":4}]}"
```

Phản hồi mẫu (`201 Created`):

```json
{
  "sohd": "1024",
  "nghd": "2026-12-20",
  "manv": "NV01",
  "makh": "KH01",
  "trigia": 35000,
  "cthd": [
    {"sohd": "1024", "masp": "BC01", "tensp": "Bút chì", "gia": 3000, "sl": 5, "thanh_tien": 15000},
    {"sohd": "1024", "masp": "BC02", "tensp": "Bút chì", "gia": 5000, "sl": 4, "thanh_tien": 20000}
  ]
}
```

### Thêm 1 dòng CTHD (tự động cập nhật lại `HOADON.TRIGIA`)

```bash
curl.exe -X POST http://127.0.0.1:8000/api/cthd/ ^
  -H "Authorization: Bearer <ADMIN_TOKEN>" ^
  -H "Content-Type: application/json" ^
  -d "{\"sohd\":\"1024\",\"masp\":\"BC03\",\"sl\":4}"
```

> **Gợi ý test nhanh bằng Postman:** Import sẵn [QLCH.postman_collection.json](postman/QLCH.postman_collection.json)
> và [QLCH.postman_environment.json](postman/QLCH.postman_environment.json) trong thư mục `postman/`
> (gồm 8 nhóm / 60 request phủ đủ 16 tuyến API, tự lưu Bearer Token `admin_token`/`user_token` và tự dọn dữ liệu test).

---

## 6. Ghi chú kỹ thuật

- **Phiên bản:** Django 6.1.4 yêu cầu Python 3.12+. Nếu chạy trên Python thấp hơn cần tạo lại `.venv` với Python 3.12+.
- **CSDL SQLite có sẵn (`managed = False`):** Toàn bộ 6 bảng (`KHACHHANG`, `NHANVIEN`, `SANPHAM`, `HOADON`, `CTHD`, `TAIKHOAN`) giữ nguyên cấu trúc gốc trong `db.sqlite3`. Không chỉnh sửa schema và không chạy `migrate` đè lên các bảng này.
- **Khóa kép bảng `CTHD`:** Bảng `CTHD` không có cột `id`; toàn bộ thao tác thêm (`bulk_create`), sửa (`cap_nhat_so_luong`), xóa (`xoa_dong`) đều lọc chính xác theo cặp `(sohd, masp)` để tránh ảnh hưởng các dòng khác cùng hóa đơn.
- **Bảo vệ khóa chính khi cập nhật:** `KhoaChinhReadOnlySerializer` tự động khóa read-only cho khóa chính (đơn hoặc kép) khi `PUT`/`PATCH`, đồng thời vẫn cho phép nhập khóa chính khi `POST` tạo mới.
- **Bảo mật Bearer Token:** Ký bằng `django.core.signing` với `salt='qlbh-auth'` và thời hạn `max_age=3600` (1 giờ). Khi tài khoản bị khóa (`trangthai=False`), mọi request dùng token cũ sẽ bị từ chối ngay (`401`).
- **Toàn vẹn giao dịch (`transaction.atomic()`):** Các thao tác lập/sửa/xóa hóa đơn và thêm/sửa/xóa `CTHD` đồng bộ `TRIGIA` đều bọc trong `transaction.atomic()`, đảm bảo rollback toàn bộ nếu phát sinh lỗi giữa chừng.

---

## 7. Lỗi thường gặp

| Thông báo lỗi | Nguyên nhân & Cách khắc phục |
| --- | --- |
| `SSL routines: WRONG_VERSION_NUMBER` | Gọi nhầm `https://127.0.0.1:8000/...` trên Postman → đổi lại thành **`http://127.0.0.1:8000/...`** |
| `404 Not Found` khi gọi `/api/register` | Sai đường dẫn hoặc thiếu dấu `/` cuối → đường dẫn đúng là **`/api/auth/register/`** |
| `401 Unauthorized` | Thiếu header `Authorization: Bearer <token>`, sai định dạng, token hết hạn (`>3600s`) hoặc tài khoản bị khóa |
| `403 Forbidden` | Dùng tài khoản `USER` gọi API chỉ dành cho `ADMIN`, hoặc xem/lập hóa đơn của `MAKH` khác |
| `No module named 'django'` / `'rest_framework'` | Chưa kích hoạt `.venv` hoặc chưa chạy `pip install -r requirements.txt` |
| `that port is already in use` | Cổng 8000 đang bận → đổi cổng: `python manage.py runserver 8001` |
| `400 Bad Request` khi `POST` thiếu `/` | Django yêu cầu dấu `/` cuối đường dẫn cho các request `POST/PUT/PATCH/DELETE` |
| Quên mật khẩu tài khoản `admin` trong `TAIKHOAN` | Đặt lại nhanh trong `python manage.py shell`: `tk = Taikhoan.objects.get(tendn='admin'); tk.dat_mat_khau('MatKhauMoi123!'); tk.save()` |

---

## 8. Các lệnh Django hữu ích khác

```bash
python manage.py check            # Kiểm tra lỗi cấu hình dự án
python manage.py runserver        # Khởi chạy API server ở http://127.0.0.1:8000
python manage.py runserver 8001   # Chạy server ở cổng khác nếu 8000 đang bận
python manage.py shell            # Mở Python shell để tương tác trực tiếp với ORM & Service
```
