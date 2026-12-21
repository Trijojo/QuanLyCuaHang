"""
Tầng 2 (Permission Layer) - Các lớp phân quyền DRF khai thác tính đa hình của NguoiDungCoSo:
- IsAdmin: chỉ cho phép ADMIN thực hiện toàn bộ CRUD (GET/POST/PUT/PATCH/DELETE).
- IsAdminOrReadOnly: mở GET/HEAD/OPTIONS công khai; chỉ ADMIN được POST/PUT/PATCH/DELETE.
- IsAdminOrOwnerHoaDon: phân quyền mức bản ghi cho chi tiết hóa đơn (xem theo chủ sở hữu, sửa/xóa chỉ ADMIN).
- IsAdminOrOwnerKhachHang: phân quyền mức bản ghi cho chi tiết khách hàng (USER xem & sửa đúng bản thân, xóa chỉ ADMIN).
"""

from rest_framework.permissions import BasePermission, SAFE_METHODS

from .authentication import NguoiDungCoSo


class BaseQLCHPermission(BasePermission):
    """Lớp quyền cơ sở tái sử dụng các hàm kiểm tra xác thực và gọi đa hình trên NguoiDungCoSo."""

    def _da_xac_thuc(self, request) -> bool:
        """Kiểm tra request đã vượt qua bước xác thực Bearer Token hay chưa."""
        return bool(request.user and getattr(request.user, 'is_authenticated', False))

    def _la_admin(self, request) -> bool:
        """Gọi đa hình request.user.la_admin() nếu là NguoiDungCoSo."""
        if isinstance(request.user, NguoiDungCoSo):
            return request.user.la_admin()
        return getattr(request.user, 'vaitro', None) == 'ADMIN'

    def _co_quyen_ghi(self, request) -> bool:
        """Gọi đa hình request.user.co_quyen_ghi() cho các thao tác tạo/sửa/xóa."""
        if isinstance(request.user, NguoiDungCoSo):
            return request.user.co_quyen_ghi()
        return self._la_admin(request)


class IsAdmin(BaseQLCHPermission):
    """Chỉ tài khoản ADMIN đã đăng nhập mới có quyền truy cập (dùng cho Khách hàng, Nhân viên, CTHD, Tài khoản)."""

    message = 'Chỉ quản trị viên (ADMIN) mới có quyền thực hiện thao tác này'

    def has_permission(self, request, view) -> bool:
        return self._da_xac_thuc(request) and self._la_admin(request)


class IsAdminOrReadOnly(BaseQLCHPermission):
    """Mở quyền đọc (GET/HEAD/OPTIONS) công khai; chỉ ADMIN được thêm/sửa/xóa (dùng cho Sản phẩm)."""

    message = 'Chỉ quản trị viên (ADMIN) mới có quyền thêm, sửa hoặc xóa dữ liệu'

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return self._da_xac_thuc(request) and self._co_quyen_ghi(request)


class IsAdminOrOwnerHoaDon(BaseQLCHPermission):
    """Phân quyền mức đối tượng cho chi tiết Hóa đơn bằng lời gọi đa hình trên NguoiDungCoSo."""

    message: str = 'Bạn không có quyền thao tác trên hóa đơn này'

    def has_permission(self, request, view) -> bool:
        return self._da_xac_thuc(request)

    def has_object_permission(self, request, view, obj) -> bool:
        """
        - GET (SAFE_METHODS): ADMIN xem tất cả; USER chỉ xem hóa đơn trùng MAKH của mình.
        - PUT/PATCH/DELETE: chỉ ADMIN được sửa hoặc xóa hóa đơn.
        """
        if not self._da_xac_thuc(request):
            return False

        if request.method in SAFE_METHODS:
            self.message = 'Bạn không có quyền xem hóa đơn này'
            if isinstance(request.user, NguoiDungCoSo):
                return request.user.co_quyen_xem_hoa_don(obj)
            return self._la_admin(request)

        self.message = 'Chỉ ADMIN mới có quyền sửa hoặc xóa hóa đơn'
        if isinstance(request.user, NguoiDungCoSo):
            return request.user.co_quyen_sua_xoa_hoa_don()
        return self._la_admin(request)


class IsAdminOrOwnerKhachHang(BaseQLCHPermission):
    """Phân quyền mức đối tượng cho hồ sơ Khách hàng bằng lời gọi đa hình trên NguoiDungCoSo."""

    message: str = 'Bạn không có quyền thao tác trên thông tin khách hàng này'

    def has_permission(self, request, view) -> bool:
        return self._da_xac_thuc(request)

    def has_object_permission(self, request, view, obj) -> bool:
        """
        - GET (SAFE_METHODS): ADMIN xem tất cả; USER chỉ xem hồ sơ trùng MAKH của mình.
        - PUT/PATCH: ADMIN sửa tất cả; USER chỉ được sửa thông tin cá nhân của chính mình.
        - DELETE: chỉ ADMIN được xóa khách hàng.
        """
        if not self._da_xac_thuc(request):
            return False

        if request.method in SAFE_METHODS:
            self.message = 'Bạn không có quyền xem thông tin khách hàng này'
            if isinstance(request.user, NguoiDungCoSo):
                return request.user.co_quyen_xem_khach_hang(obj)
            return self._la_admin(request)

        if request.method in ('PUT', 'PATCH'):
            self.message = 'Bạn chỉ có quyền chỉnh sửa thông tin khách hàng của chính mình'
            if isinstance(request.user, NguoiDungCoSo):
                return request.user.co_quyen_sua_khach_hang(obj)
            return self._la_admin(request)

        self.message = 'Chỉ ADMIN mới có quyền xóa khách hàng'
        if isinstance(request.user, NguoiDungCoSo):
            return request.user.co_quyen_xoa_khach_hang()
        return self._la_admin(request)
