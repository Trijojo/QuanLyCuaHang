"""
Tầng 5 (Routing Layer) - Định tuyến các tuyến RESTful API của ứng dụng QLCH (tiền tố /api/).
Toàn bộ endpoint đều sử dụng 100% Class-Based Views thông qua .as_view().
"""

from django.urls import path

from .views import (
    ChiTietCthdAPIView,
    ChiTietHoaDonAPIView,
    ChiTietKhachHangAPIView,
    ChiTietNhanVienAPIView,
    ChiTietSanPhamAPIView,
    ChiTietTaiKhoanAPIView,
    DangKyAPIView,
    DangNhapAPIView,
    DanhSachCthdAPIView,
    DanhSachHoaDonAPIView,
    DanhSachKhachHangAPIView,
    DanhSachNhanVienAPIView,
    DanhSachSanPhamAPIView,
    DanhSachTaiKhoanAPIView,
    HoSoKhachHangAPIView,
    ThongTinTaiKhoanAPIView,
)

urlpatterns = [
    # 1-2. Sản phẩm (GET công khai; POST/PUT/PATCH/DELETE chỉ ADMIN)
    path('sanpham/', DanhSachSanPhamAPIView.as_view(), name='sanpham-list'),
    path('sanpham/<str:MASP>/', ChiTietSanPhamAPIView.as_view(), name='sanpham-detail'),

    # 3-5. Khách hàng (Danh sách chỉ ADMIN; /me/ cho USER tạo 1 lần & tự sửa; /<MAKH>/ đa hình ADMIN/chủ sở hữu)
    path('khachhang/', DanhSachKhachHangAPIView.as_view(), name='khachhang-list'),
    path('khachhang/me/', HoSoKhachHangAPIView.as_view(), name='khachhang-me'),
    path('khachhang/<str:MAKH>/', ChiTietKhachHangAPIView.as_view(), name='khachhang-detail'),

    # 5-6. Nhân viên (toàn bộ CRUD chỉ ADMIN)
    path('nhanvien/', DanhSachNhanVienAPIView.as_view(), name='nhanvien-list'),
    path('nhanvien/<str:MANV>/', ChiTietNhanVienAPIView.as_view(), name='nhanvien-detail'),

    # 7-8. Hóa đơn (lập HĐ 1 request; phân quyền đa hình theo ADMIN / chủ MAKH)
    path('hoadon/', DanhSachHoaDonAPIView.as_view(), name='hoadon-list'),
    path('hoadon/<str:SOHD>/', ChiTietHoaDonAPIView.as_view(), name='hoadon-detail'),

    # 9-10. Chi tiết hóa đơn - khóa kép (SOHD, MASP), tự đồng bộ TRIGIA (chỉ ADMIN)
    path('cthd/', DanhSachCthdAPIView.as_view(), name='cthd-list'),
    path('cthd/<str:SOHD>/<str:MASP>/', ChiTietCthdAPIView.as_view(), name='cthd-detail'),

    # 11-12. Tài khoản (quản trị tài khoản & khóa/mở khóa, chỉ ADMIN)
    path('taikhoan/', DanhSachTaiKhoanAPIView.as_view(), name='taikhoan-list'),
    path('taikhoan/<int:MATK>/', ChiTietTaiKhoanAPIView.as_view(), name='taikhoan-detail'),

    # 13-15. Xác thực Bearer Token (đăng ký, đăng nhập, xem phiên hiện tại)
    path('auth/register/', DangKyAPIView.as_view(), name='auth-register'),
    path('auth/login/', DangNhapAPIView.as_view(), name='auth-login'),
    path('auth/me/', ThongTinTaiKhoanAPIView.as_view(), name='auth-me'),
]
