from rest_framework.permissions import BasePermission, SAFE_METHODS

from .authentication import NguoiDungCoSo


class BaseQLCHPermission(BasePermission):
    """Lớp quyền cơ sở khai thác tính đa hình trên NguoiDungCoSo."""

    def _da_xac_thuc(self, request) -> bool:
        return bool(request.user and getattr(request.user, 'is_authenticated', False))

    def _la_admin(self, request) -> bool:
        if isinstance(request.user, NguoiDungCoSo):
            return request.user.la_admin()
        return getattr(request.user, 'vaitro', None) == 'ADMIN'

    def _co_quyen_ghi(self, request) -> bool:
        if isinstance(request.user, NguoiDungCoSo):
            return request.user.co_quyen_ghi()
        return self._la_admin(request)


class IsAdmin(BaseQLCHPermission):
    message = 'Chỉ quản trị viên (ADMIN) mới có quyền thực hiện thao tác này'

    def has_permission(self, request, view) -> bool:
        return self._da_xac_thuc(request) and self._la_admin(request)


class IsAdminOrReadOnly(BaseQLCHPermission):
    message = 'Chỉ quản trị viên (ADMIN) mới có quyền thêm, sửa hoặc xóa dữ liệu'

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return self._da_xac_thuc(request) and self._co_quyen_ghi(request)


class IsAdminOrOwnerHoaDon(BaseQLCHPermission):
    """Phân quyền mức đối tượng cho hóa đơn bằng lời gọi đa hình trên NguoiDungCoSo."""

    message: str = 'Bạn không có quyền thao tác trên hóa đơn này'

    def has_permission(self, request, view) -> bool:
        return self._da_xac_thuc(request)

    def has_object_permission(self, request, view, obj) -> bool:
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
