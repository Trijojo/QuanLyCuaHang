from abc import ABC, abstractmethod
from django.core import signing
from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed

from .models import Taikhoan


# ==================== LỚP TRỪU TƯỢNG NGƯỜI DÙNG (ABSTRACTION & ENCAPSULATION) ====================
class NguoiDungCoSo(ABC):
    """Lớp trừu tượng đóng gói thông tin phiên đăng nhập và hành vi phân quyền đa hình."""

    def __init__(self, tai_khoan: Taikhoan):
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

    def to_dict(self) -> dict:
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
    """Người dùng quản trị: toàn quyền quản lý danh mục, hóa đơn và tài khoản."""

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


class TaiKhoanThuong(NguoiDungCoSo):
    """Người dùng thường: chỉ đọc sản phẩm, lập hóa đơn và xem hóa đơn của chính mình."""

    def la_admin(self) -> bool:
        return False

    def co_quyen_ghi(self) -> bool:
        return False

    def co_quyen_xem_hoa_don(self, hoa_don) -> bool:
        return hoa_don.thuoc_ve_khach_hang(self.makh)

    def co_quyen_sua_xoa_hoa_don(self) -> bool:
        return False

    def co_quyen_lap_hoa_don_cho(self, ma_khach_hang: str | None) -> bool:
        if self.makh and ma_khach_hang and ma_khach_hang != self.makh:
            return False
        return True

    def xac_dinh_makh_lap_hoa_don(self, ma_khach_hang_nhap: str | None) -> str | None:
        if self.makh:
            return self.makh
        return ma_khach_hang_nhap

    def loc_danh_sach_hoa_don(self, queryset):
        if not self.makh:
            return queryset.none()
        return queryset.filter(makh=self.makh)


# ==================== FACTORY PATTERN ====================
class TaiKhoanFactory:
    """Factory khởi tạo đúng lớp người dùng (TaiKhoanAdmin / TaiKhoanThuong) theo vai trò."""

    _BANG_LOP_NGUOI_DUNG: dict[str, type[NguoiDungCoSo]] = {
        Taikhoan.VAI_TRO_ADMIN: TaiKhoanAdmin,
        Taikhoan.VAI_TRO_USER: TaiKhoanThuong,
    }

    @classmethod
    def tao_nguoi_dung(cls, tai_khoan: Taikhoan) -> NguoiDungCoSo:
        vai_tro = (tai_khoan.vaitro or Taikhoan.VAI_TRO_USER).strip().upper()
        lop_nguoi_dung = cls._BANG_LOP_NGUOI_DUNG.get(vai_tro)
        if lop_nguoi_dung is None:
            raise ValueError(f'Vai trò không được hỗ trợ: {vai_tro}')
        return lop_nguoi_dung(tai_khoan)

    @classmethod
    def dang_ky_loai_nguoi_dung(cls, vai_tro: str, lop_nguoi_dung: type[NguoiDungCoSo]) -> None:
        if not issubclass(lop_nguoi_dung, NguoiDungCoSo):
            raise TypeError('Lớp đăng ký phải kế thừa NguoiDungCoSo')
        cls._BANG_LOP_NGUOI_DUNG[vai_tro.strip().upper()] = lop_nguoi_dung


# ==================== DRF AUTHENTICATION (BEARER TOKEN) ====================
class TaikhoanAuthentication(authentication.BaseAuthentication):
    """Xác thực Bearer Token ký bằng django.core.signing (salt='qlbh-auth', 3600s)."""

    TOKEN_SALT = 'qlbh-auth'
    TOKEN_MAX_AGE = 3600
    KEYWORD = 'bearer'

    def _trich_xuat_token(self, request) -> str | None:
        header = request.headers.get('Authorization', '')
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != self.KEYWORD:
            raise AuthenticationFailed('Token không hợp lệ')
        return parts[1]

    def _giai_ma_token(self, token: str) -> dict:
        try:
            data = signing.loads(token, salt=self.TOKEN_SALT, max_age=self.TOKEN_MAX_AGE)
        except (signing.SignatureExpired, signing.BadSignature, TypeError, ValueError):
            raise AuthenticationFailed('Token không hợp lệ hoặc đã hết hạn')
        if not isinstance(data, dict) or 'matk' not in data:
            raise AuthenticationFailed('Token không hợp lệ hoặc đã hết hạn')
        return data

    def authenticate(self, request):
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
        return 'Bearer'
