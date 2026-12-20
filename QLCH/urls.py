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
    ThongTinTaiKhoanAPIView,
)

urlpatterns = [
    path('sanpham/', DanhSachSanPhamAPIView.as_view(), name='sanpham-list'),
    path('sanpham/<str:MASP>/', ChiTietSanPhamAPIView.as_view(), name='sanpham-detail'),
    path('khachhang/', DanhSachKhachHangAPIView.as_view(), name='khachhang-list'),
    path('khachhang/<str:MAKH>/', ChiTietKhachHangAPIView.as_view(), name='khachhang-detail'),
    path('nhanvien/', DanhSachNhanVienAPIView.as_view(), name='nhanvien-list'),
    path('nhanvien/<str:MANV>/', ChiTietNhanVienAPIView.as_view(), name='nhanvien-detail'),
    path('hoadon/', DanhSachHoaDonAPIView.as_view(), name='hoadon-list'),
    path('hoadon/<str:SOHD>/', ChiTietHoaDonAPIView.as_view(), name='hoadon-detail'),
    path('cthd/', DanhSachCthdAPIView.as_view(), name='cthd-list'),
    path('cthd/<str:SOHD>/<str:MASP>/', ChiTietCthdAPIView.as_view(), name='cthd-detail'),
    path('taikhoan/', DanhSachTaiKhoanAPIView.as_view(), name='taikhoan-list'),
    path('taikhoan/<int:MATK>/', ChiTietTaiKhoanAPIView.as_view(), name='taikhoan-detail'),
    path('auth/register/', DangKyAPIView.as_view(), name='auth-register'),
    path('auth/login/', DangNhapAPIView.as_view(), name='auth-login'),
    path('auth/me/', ThongTinTaiKhoanAPIView.as_view(), name='auth-me'),
]
