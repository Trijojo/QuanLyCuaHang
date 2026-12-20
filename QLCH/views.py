from django.core.exceptions import ObjectDoesNotExist
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from .models import BaseQLCHModel, Cthd, Hoadon, Khachhang, Nhanvien, Sanpham, Taikhoan
from .permission import IsAdmin, IsAdminOrOwnerHoaDon, IsAdminOrReadOnly
from .serializers import (
    CapNhatHoaDonSerializer,
    CthdSerializer,
    HoadonSerializer,
    KhachHangSerializer,
    LapHoaDonSerializer,
    NhanvienSerializer,
    SanPhamSerializer,
    TaikhoanSerializer,
)
from .services import (
    HoaDonService,
    LoiKhongCoQuyen,
    LoiKhongTimThay,
    LoiNghiepVu,
    XacThucService,
)


# ==================== LỚP CHA VIEW (TEMPLATE METHOD PATTERN) ====================
class BaseQLCHAPIView(APIView):
    """Lớp cơ sở cho toàn bộ APIView của QLCH, cung cấp các hook chung và xử lý ngoại lệ."""

    model: type[BaseQLCHModel] | None = None
    serializer_class: type[BaseSerializer] | None = None
    ten_doi_tuong: str = 'Đối tượng'

    def lay_model(self) -> type[BaseQLCHModel]:
        if self.model is None:
            raise NotImplementedError(f'{self.__class__.__name__} phải khai báo thuộc tính model')
        return self.model

    def lay_serializer_class(self) -> type[BaseSerializer]:
        if self.serializer_class is None:
            raise NotImplementedError(f'{self.__class__.__name__} phải khai báo thuộc tính serializer_class')
        return self.serializer_class

    def lay_queryset(self):
        return self.lay_model().objects.all()

    def lay_serializer(self, *args, **kwargs) -> BaseSerializer:
        lop_serializer = self.lay_serializer_class()
        return lop_serializer(*args, **kwargs)

    @staticmethod
    def xu_ly_loi_nghiep_vu(loi: LoiNghiepVu) -> Response:
        return Response(loi.to_dict(), status=loi.ma_trang_thai)


class BaseDanhSachAPIView(BaseQLCHAPIView):
    """
    Template Method cho nhóm endpoint danh sách (GET lấy danh sách, POST tạo mới).
    Các view con chỉ cần khai báo thuộc tính hoặc ghi đè đúng hook cần tùy biến.
    """

    def lay_danh_sach(self, request):
        return self.lay_queryset()

    def du_lieu_danh_sach(self, queryset, request):
        return self.lay_serializer(queryset, many=True).data

    def chuan_bi_du_lieu_tao(self, request):
        return request.data

    def lay_serializer_tao(self, data):
        return self.lay_serializer(data=data)

    def thuc_hien_tao(self, serializer, request):
        serializer.save()
        return serializer.data

    def get(self, request, *args, **kwargs):
        try:
            queryset = self.lay_danh_sach(request)
            return Response(self.du_lieu_danh_sach(queryset, request))
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def post(self, request, *args, **kwargs):
        try:
            du_lieu = self.chuan_bi_du_lieu_tao(request)
            serializer = self.lay_serializer_tao(data=du_lieu)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            ket_qua = self.thuc_hien_tao(serializer, request)
            return Response(ket_qua, status=status.HTTP_201_CREATED)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


class BaseChiTietAPIView(BaseQLCHAPIView):
    """
    Template Method cho nhóm endpoint chi tiết (GET, PUT, PATCH, DELETE).
    """

    lookup_url_kwarg: str = 'pk'

    def lay_doi_tuong(self, request, **kwargs):
        ma = kwargs[self.lookup_url_kwarg]
        try:
            return self.lay_queryset().get(pk=ma)
        except ObjectDoesNotExist:
            raise LoiKhongTimThay(f'{self.ten_doi_tuong} không tồn tại')

    def kiem_tra_quyen_doi_tuong(self, request, doi_tuong) -> None:
        self.check_object_permissions(request, doi_tuong)

    def du_lieu_chi_tiet(self, doi_tuong, request):
        return self.lay_serializer(doi_tuong).data

    def chuan_bi_du_lieu_cap_nhat(self, request, doi_tuong, partial: bool):
        return request.data

    def lay_serializer_cap_nhat(self, doi_tuong, data, partial: bool):
        return self.lay_serializer(doi_tuong, data=data, partial=partial)

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        serializer.save()
        return serializer.data

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        doi_tuong.delete()

    def _xu_ly_cap_nhat(self, request, partial: bool, **kwargs):
        try:
            doi_tuong = self.lay_doi_tuong(request, **kwargs)
            self.kiem_tra_quyen_doi_tuong(request, doi_tuong)
            du_lieu = self.chuan_bi_du_lieu_cap_nhat(request, doi_tuong, partial)
            serializer = self.lay_serializer_cap_nhat(doi_tuong, data=du_lieu, partial=partial)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            ket_qua = self.thuc_hien_cap_nhat(doi_tuong, serializer, request, partial)
            return Response(ket_qua)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def get(self, request, *args, **kwargs):
        try:
            doi_tuong = self.lay_doi_tuong(request, **kwargs)
            self.kiem_tra_quyen_doi_tuong(request, doi_tuong)
            return Response(self.du_lieu_chi_tiet(doi_tuong, request))
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def put(self, request, *args, **kwargs):
        return self._xu_ly_cap_nhat(request, partial=False, **kwargs)

    def patch(self, request, *args, **kwargs):
        return self._xu_ly_cap_nhat(request, partial=True, **kwargs)

    def delete(self, request, *args, **kwargs):
        try:
            doi_tuong = self.lay_doi_tuong(request, **kwargs)
            self.kiem_tra_quyen_doi_tuong(request, doi_tuong)
            self.thuc_hien_xoa(doi_tuong, request)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


# ==================== SẢN PHẨM ====================
class DanhSachSanPhamAPIView(BaseDanhSachAPIView):
    permission_classes = [IsAdminOrReadOnly]
    model = Sanpham
    serializer_class = SanPhamSerializer
    ten_doi_tuong = 'Sản phẩm'


class ChiTietSanPhamAPIView(BaseChiTietAPIView):
    permission_classes = [IsAdminOrReadOnly]
    model = Sanpham
    serializer_class = SanPhamSerializer
    ten_doi_tuong = 'Sản phẩm'
    lookup_url_kwarg = 'MASP'


# ==================== KHÁCH HÀNG ====================
class DanhSachKhachHangAPIView(BaseDanhSachAPIView):
    permission_classes = [IsAdmin]
    model = Khachhang
    serializer_class = KhachHangSerializer
    ten_doi_tuong = 'Khách hàng'


class ChiTietKhachHangAPIView(BaseChiTietAPIView):
    permission_classes = [IsAdmin]
    model = Khachhang
    serializer_class = KhachHangSerializer
    ten_doi_tuong = 'Khách hàng'
    lookup_url_kwarg = 'MAKH'


# ==================== NHÂN VIÊN ====================
class DanhSachNhanVienAPIView(BaseDanhSachAPIView):
    permission_classes = [IsAdmin]
    model = Nhanvien
    serializer_class = NhanvienSerializer
    ten_doi_tuong = 'Nhân viên'


class ChiTietNhanVienAPIView(BaseChiTietAPIView):
    permission_classes = [IsAdmin]
    model = Nhanvien
    serializer_class = NhanvienSerializer
    ten_doi_tuong = 'Nhân viên'
    lookup_url_kwarg = 'MANV'


# ==================== HÓA ĐƠN ====================
class DanhSachHoaDonAPIView(BaseDanhSachAPIView):
    permission_classes = [IsAuthenticated]
    model = Hoadon
    serializer_class = HoadonSerializer
    ten_doi_tuong = 'Hóa đơn'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def lay_danh_sach(self, request):
        return self.tao_service().lay_danh_sach_hoa_don(request.user)

    def lay_serializer_tao(self, data):
        return LapHoaDonSerializer(data=data)

    def thuc_hien_tao(self, serializer, request):
        return self.tao_service().lap_hoa_don(serializer.validated_data, request.user)


class ChiTietHoaDonAPIView(BaseChiTietAPIView):
    permission_classes = [IsAuthenticated]
    object_permission_class = IsAdminOrOwnerHoaDon
    model = Hoadon
    serializer_class = HoadonSerializer
    ten_doi_tuong = 'Hóa đơn'
    lookup_url_kwarg = 'SOHD'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def kiem_tra_quyen_doi_tuong(self, request, doi_tuong) -> None:
        quyen = self.object_permission_class()
        if not quyen.has_object_permission(request, self, doi_tuong):
            raise LoiKhongCoQuyen(quyen.message)

    def du_lieu_chi_tiet(self, doi_tuong, request):
        return self.tao_service().tao_du_lieu_hoa_don(doi_tuong)

    def lay_serializer_cap_nhat(self, doi_tuong, data, partial: bool):
        return CapNhatHoaDonSerializer(data=data)

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        return self.tao_service().cap_nhat_hoa_don(doi_tuong, serializer.validated_data, request.user)

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        self.tao_service().xoa_hoa_don(doi_tuong, request.user)


# ==================== CHI TIẾT HÓA ĐƠN (CTHD) ====================
class DanhSachCthdAPIView(BaseDanhSachAPIView):
    permission_classes = [IsAdmin]
    model = Cthd
    serializer_class = CthdSerializer
    ten_doi_tuong = 'Chi tiết hóa đơn'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def thuc_hien_tao(self, serializer, request):
        return self.tao_service().them_cthd(serializer)


class ChiTietCthdAPIView(BaseChiTietAPIView):
    permission_classes = [IsAdmin]
    model = Cthd
    serializer_class = CthdSerializer
    ten_doi_tuong = 'Chi tiết hóa đơn'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def lay_doi_tuong(self, request, **kwargs):
        cthd = Cthd.tim_theo_khoa_kep(kwargs['SOHD'], kwargs['MASP'])
        if not cthd:
            raise LoiKhongTimThay('Chi tiết hóa đơn không tồn tại')
        return cthd

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        so_luong_moi = serializer.validated_data.get('sl', doi_tuong.sl)
        return self.tao_service().cap_nhat_cthd(doi_tuong, so_luong_moi)

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        self.tao_service().xoa_cthd(doi_tuong)


# ==================== TÀI KHOẢN ====================
class DanhSachTaiKhoanAPIView(BaseDanhSachAPIView):
    permission_classes = [IsAdmin]
    model = Taikhoan
    serializer_class = TaikhoanSerializer
    ten_doi_tuong = 'Tài khoản'


class ChiTietTaiKhoanAPIView(BaseChiTietAPIView):
    permission_classes = [IsAdmin]
    model = Taikhoan
    serializer_class = TaikhoanSerializer
    ten_doi_tuong = 'Tài khoản'
    lookup_url_kwarg = 'MATK'


# ==================== XÁC THỰC (AUTH) ====================
class BaseAuthAPIView(BaseQLCHAPIView):
    service_class = XacThucService

    def tao_service(self) -> XacThucService:
        return self.service_class()


class DangKyAPIView(BaseAuthAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            ket_qua = self.tao_service().dang_ky(
                request.data.get('tendn', ''),
                request.data.get('matkhau', ''),
            )
            return Response(ket_qua, status=status.HTTP_201_CREATED)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


class DangNhapAPIView(BaseAuthAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            ket_qua = self.tao_service().dang_nhap(
                request.data.get('tendn', ''),
                request.data.get('matkhau', ''),
            )
            return Response(ket_qua, status=status.HTTP_200_OK)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


class ThongTinTaiKhoanAPIView(BaseAuthAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        ket_qua = self.tao_service().lay_thong_tin_tai_khoan(request.user)
        return Response(ket_qua, status=status.HTTP_200_OK)
