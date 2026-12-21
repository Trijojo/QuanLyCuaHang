"""
Tầng 2 (Authentication Layer) - Xác thực Bearer Token và mô hình người dùng đa hình:
- Đóng gói & Trừu tượng: NguoiDungCoSo(ABC) giữ thuộc tính protected + 7 phương thức trừu tượng.
- Kế thừa & Đa hình: TaiKhoanAdmin và TaiKhoanThuong triển khai hành vi quyền khác nhau.
- Factory Pattern: TaiKhoanFactory tạo đúng đối tượng người dùng theo vai trò ADMIN / USER.
- DRF Authentication: TaikhoanAuthentication xác thực Bearer Token (salt='qlbh-auth', hạn 3600s).
"""

from abc import ABC, abstractmethod
from django.core import signing
from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed

from .models import Taikhoan


# ==================== LỚP TRỪU TƯỢNG NGƯỜI DÙNG (ABSTRACTION & ENCAPSULATION) ====================
class NguoiDungCoSo(ABC):
    """Lớp trừu tượng đóng gói thông tin phiên đăng nhập (request.user) và giao diện phân quyền đa hình."""

    def __init__(self, tai_khoan: Taikhoan):
        # Đóng gói dữ liệu tài khoản dưới dạng thuộc tính protected, chỉ đọc qua @property
        self._tai_khoan = tai_khoan
        self._matk = tai_khoan.matk
        self._makh = tai_khoan.makh_id
        self._tendn = tai_khoan.tendn
        self._vaitro = (tai_khoan.vaitro or Taikhoan.VAI_TRO_USER).strip().upper()
        self._trangthai = bool(tai_khoan.trangthai)

    @property
    def matk(self) -> int:
        return self._matk

    @property
    def makh(self) -> str | None:
        return self._makh

    @property
    def tendn(self) -> str:
        return self._tendn

    @property
    def vaitro(self) -> str:
        return self._vaitro

    @property
    def trangthai(self) -> bool:
        return self._trangthai

    @property
    def tai_khoan(self) -> Taikhoan:
        return self._tai_khoan

    @property
    def is_authenticated(self) -> bool:
        """Thuộc tính chuẩn DRF xác nhận đối tượng request.user đã đăng nhập hợp lệ."""
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    @abstractmethod
    def la_admin(self) -> bool:
        """Trả về True nếu người dùng mang quyền quản trị viên."""

    @abstractmethod
    def co_quyen_ghi(self) -> bool:
        """Trả về True nếu người dùng có quyền thêm/sửa/xóa tài nguyên quản trị."""

    @abstractmethod
    def co_quyen_xem_hoa_don(self, hoa_don) -> bool:
        """Kiểm tra quyền xem chi tiết một hóa đơn cụ thể."""

    @abstractmethod
    def co_quyen_sua_xoa_hoa_don(self) -> bool:
        """Kiểm tra quyền cập nhật hoặc xóa hóa đơn."""

    @abstractmethod
    def co_quyen_lap_hoa_don_cho(self, ma_khach_hang: str | None) -> bool:
        """Kiểm tra người dùng có được phép lập hóa đơn cho mã khách hàng mục tiêu không."""

    @abstractmethod
    def xac_dinh_makh_lap_hoa_don(self, ma_khach_hang_nhap: str | None) -> str | None:
        """Xác định mã khách hàng cuối cùng gắn với hóa đơn mới."""

    @abstractmethod
    def loc_danh_sach_hoa_don(self, queryset):
        """Giới hạn tập hóa đơn mà người dùng được phép xem."""

    @abstractmethod
    def co_quyen_xem_khach_hang(self, khach_hang) -> bool:
        """Kiểm tra quyền xem chi tiết một bản ghi khách hàng."""

    @abstractmethod
    def co_quyen_sua_khach_hang(self, khach_hang) -> bool:
        """Kiểm tra quyền chỉnh sửa một bản ghi khách hàng."""

    @abstractmethod
    def co_quyen_xoa_khach_hang(self) -> bool:
        """Kiểm tra quyền xóa bản ghi khách hàng."""

    def da_co_ho_so_khach_hang(self) -> bool:
        """Trả về True nếu phiên người dùng đã gắn với 1 mã khách hàng."""
        return bool(self._makh)

    def to_dict(self) -> dict:
        """Chuyển thông tin phiên người dùng sang dict phục vụ endpoint GET /api/auth/me/."""
        return {
            'matk': self.matk,
            'makh': self.makh,
            'tendn': self.tendn,
            'vaitro': self.vaitro,
            'is_authenticated': self.is_authenticated,
        }

    def __str__(self) -> str:
        return f'{self.__class__.__name__}({self.tendn})'


# ==================== CÁC LỚP CON ĐA HÌNH (INHERITANCE & POLYMORPHISM) ====================
class TaiKhoanAdmin(NguoiDungCoSo):
    """Người dùng quản trị (ADMIN): toàn quyền CRUD danh mục, hóa đơn, CTHD và tài khoản."""

    def la_admin(self) -> bool:
        return True

    def co_quyen_ghi(self) -> bool:
        return True

    def co_quyen_xem_hoa_don(self, hoa_don) -> bool:
        return True

    def co_quyen_sua_xoa_hoa_don(self) -> bool:
        return True

    def co_quyen_lap_hoa_don_cho(self, ma_khach_hang: str | None) -> bool:
        return True

    def xac_dinh_makh_lap_hoa_don(self, ma_khach_hang_nhap: str | None) -> str | None:
        return ma_khach_hang_nhap or self.makh

    def loc_danh_sach_hoa_don(self, queryset):
        return queryset

    def co_quyen_xem_khach_hang(self, khach_hang) -> bool:
        return True

    def co_quyen_sua_khach_hang(self, khach_hang) -> bool:
        return True

    def co_quyen_xoa_khach_hang(self) -> bool:
        return True


class TaiKhoanThuong(NguoiDungCoSo):
    """Người dùng thường (USER): xem sản phẩm công khai, lập hóa đơn và chỉ xem hóa đơn thuộc MAKH của mình."""

    def la_admin(self) -> bool:
        return False

    def co_quyen_ghi(self) -> bool:
        return False

    def co_quyen_xem_hoa_don(self, hoa_don) -> bool:
        return hoa_don.thuoc_ve_khach_hang(self.makh)

    def co_quyen_sua_xoa_hoa_don(self) -> bool:
        return False

    def co_quyen_lap_hoa_don_cho(self, ma_khach_hang: str | None) -> bool:
        # Nếu USER đã gắn với 1 mã khách hàng thì không được phép lập hóa đơn hộ khách hàng khác
        if self.makh and ma_khach_hang and ma_khach_hang != self.makh:
            return False
        return True

    def xac_dinh_makh_lap_hoa_don(self, ma_khach_hang_nhap: str | None) -> str | None:
        if self.makh:
            return self.makh
        return ma_khach_hang_nhap

    def loc_danh_sach_hoa_don(self, queryset):
        # USER chưa gắn MAKH không xem được hóa đơn của ai; đã gắn thì chỉ lọc đúng hóa đơn của mình
        if not self.makh:
            return queryset.none()
        return queryset.filter(makh=self.makh)

    def co_quyen_xem_khach_hang(self, khach_hang) -> bool:
        return khach_hang.la_cua_nguoi_dung(self.makh)

    def co_quyen_sua_khach_hang(self, khach_hang) -> bool:
        return khach_hang.la_cua_nguoi_dung(self.makh)

    def co_quyen_xoa_khach_hang(self) -> bool:
        return False


# ==================== FACTORY PATTERN ====================
class TaiKhoanFactory:
    """Factory khởi tạo đúng lớp người dùng (TaiKhoanAdmin / TaiKhoanThuong) theo vai trò trong CSDL."""

    _BANG_LOP_NGUOI_DUNG: dict[str, type[NguoiDungCoSo]] = {
        Taikhoan.VAI_TRO_ADMIN: TaiKhoanAdmin,
        Taikhoan.VAI_TRO_USER: TaiKhoanThuong,
    }

    @classmethod
    def tao_nguoi_dung(cls, tai_khoan: Taikhoan) -> NguoiDungCoSo:
        """Trả về thực thể NguoiDungCoSo tương ứng với cột VAITRO của bản ghi Taikhoan."""
        vai_tro = (tai_khoan.vaitro or Taikhoan.VAI_TRO_USER).strip().upper()
        lop_nguoi_dung = cls._BANG_LOP_NGUOI_DUNG.get(vai_tro)
        if lop_nguoi_dung is None:
            raise ValueError(f'Vai trò không được hỗ trợ: {vai_tro}')
        return lop_nguoi_dung(tai_khoan)

    @classmethod
    def dang_ky_loai_nguoi_dung(cls, vai_tro: str, lop_nguoi_dung: type[NguoiDungCoSo]) -> None:
        """Cho phép mở rộng thêm vai trò mới (nguyên lý Open/Closed) mà không sửa code cốt lõi."""
        if not issubclass(lop_nguoi_dung, NguoiDungCoSo):
            raise TypeError('Lớp đăng ký phải kế thừa NguoiDungCoSo')
        cls._BANG_LOP_NGUOI_DUNG[vai_tro.strip().upper()] = lop_nguoi_dung


# ==================== DRF AUTHENTICATION (BEARER TOKEN) ====================
class TaikhoanAuthentication(authentication.BaseAuthentication):
    """
    Bộ xác thực mặc định của DRF (khai báo trong Source/settings.py):
    đọc header 'Authorization: Bearer <token>', giải mã bằng django.core.signing (salt='qlbh-auth', 3600s).
    """

    TOKEN_SALT = 'qlbh-auth'
    TOKEN_MAX_AGE = 3600
    KEYWORD = 'bearer'

    def _trich_xuat_token(self, request) -> str | None:
        """Tách chuỗi token từ header Authorization; trả None nếu client không gửi header."""
        header = request.headers.get('Authorization', '')
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != self.KEYWORD:
            raise AuthenticationFailed('Token không hợp lệ')
        return parts[1]

    def _giai_ma_token(self, token: str) -> dict:
        """Xác minh chữ ký và thời hạn token (3600s), trả payload {'matk': ...}."""
        try:
            data = signing.loads(token, salt=self.TOKEN_SALT, max_age=self.TOKEN_MAX_AGE)
        except (signing.SignatureExpired, signing.BadSignature, TypeError, ValueError):
            raise AuthenticationFailed('Token không hợp lệ hoặc đã hết hạn')
        if not isinstance(data, dict) or 'matk' not in data:
            raise AuthenticationFailed('Token không hợp lệ hoặc đã hết hạn')
        return data

    def authenticate(self, request):
        """
        Luồng xác thực cho mỗi request:
        1. Lấy Bearer token từ header -> 2. Giải mã lấy matk -> 3. Kiểm tra tài khoản còn hoạt động
        -> 4. Dùng TaiKhoanFactory tạo TaiKhoanAdmin/TaiKhoanThuong gắn vào request.user.
        """
        token = self._trich_xuat_token(request)
        if token is None:
            return None

        data = self._giai_ma_token(token)
        try:
            tai_khoan = Taikhoan.objects.get(matk=data['matk'])
        except (Taikhoan.DoesNotExist, TypeError, ValueError):
            raise AuthenticationFailed('Token không hợp lệ hoặc đã hết hạn')

        if not tai_khoan.dang_hoat_dong():
            raise AuthenticationFailed('Tài khoản đã bị khóa')

        try:
            nguoi_dung = TaiKhoanFactory.tao_nguoi_dung(tai_khoan)
        except ValueError as loi:
            raise AuthenticationFailed(str(loi))

        return (nguoi_dung, token)

    def authenticate_header(self, request) -> str:
        """Trả scheme 'Bearer' để DRF trả đúng mã 401 Unauthorized khi thiếu/sai token."""
        return 'Bearer'
